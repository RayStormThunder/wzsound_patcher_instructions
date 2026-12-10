"""WAV-based project model.

* A project is a manifest (``_sound_manifest.json`` in its folder) naming the
  sounds its instructions select; ``select_sounds`` works it out from the
  sound tables.
* The original of a sound is played from the ``Indexes`` and ``Demo`` folders
  every sound was decoded to when the game files were uploaded
  (``original_wav_path``; ``extract_original_wav`` puts back one that is gone).
  Each sound is kept once: ``Indexes`` has the sounds of WZSound, ``Demo`` only
  the cutscene sounds WZSound does not have.
* The game keeps many sounds in several places, across WZSound and the
  cutscene files.  They are one sound to a project, and patching replaces
  every copy (``wd.resolve_key_copies``).
* A sound is replaced by a ``.wav`` named after it in ``ModifiedWavs/``.
* ``patch_project`` / ``patch_reduced_hd`` encode each replacement to DSP-ADPCM
  RWAV while patching and rebuild the files around the new data (SD or HD), so
  a replacement can be any size.

Project sounds are named ``Audio_0005_0001.wav`` or ``Demo03_02_00_0007.wav``.
"""

import filecmp
import hashlib
import json
import math
import os
import shutil

import rwav_converter
import wzsound_data as wd

MODIFIED_DIR = "ModifiedWavs"
# The replacements whose volume follows the default (see ``apply_default_level``),
# as they were made, for as long as that default makes them louder or quieter;
# with them, what each was made into (``_LEVELLED_NAME``).
NORMAL_LEVEL_DIR = "ModifiedWavsNormal"
_LEVELLED_NAME = "_made.json"
INDEX_DIR = "Indexes"
INDEX_HD_SUBDIR = "Index_HD"
DEMO_DIR = "Demo"
PROGRAMDATA_DIR = "ProgramData"
# A project's own collection of sounds to try out as replacements.
SOUND_BANK_DIR = "SoundBank"
# Which sound-bank sounds each project sound was replaced with.
SOUND_BANK_USES_NAME = "_sound_bank_uses.json"
# Where "Extract Instructions" puts the sounds of each instruction.
INSTRUCTION_SOUNDS_DIR = os.path.join("Instructions", "Sounds")


def wzsound_source_path(working_directory, version):
    """Path to an uploaded unmodified WZSound inside ProgramData.

    SD -> ``ProgramData/WZSoundSD/WZSound.brsar``
    HD -> ``ProgramData/WZSoundHD/WZSound.brsar``
    """
    folder = "WZSoundSD" if version == "SD" else "WZSoundHD"
    return os.path.join(working_directory, PROGRAMDATA_DIR, folder, "WZSound.brsar")


def demo_source_dir(working_directory, version):
    """Path to an uploaded cutscene/demo folder inside ProgramData.

    SD -> ``ProgramData/demoSD``   HD -> ``ProgramData/demoHD``
    """
    folder = "demoSD" if version == "SD" else "demoHD"
    return os.path.join(working_directory, PROGRAMDATA_DIR, folder)


def reduced_hd_wzsound_path(working_directory):
    """Size-reduced (PCM->ADPCM) copy of the HD WZSound."""
    return os.path.join(working_directory, PROGRAMDATA_DIR, "WZSoundHDsmall", "WZSound.brsar")


def reduced_hd_demo_dir(working_directory):
    """Size-reduced (PCM->ADPCM) copies of the HD demo/cutscene files."""
    return os.path.join(working_directory, PROGRAMDATA_DIR, "demoHDsmall")


def _clear_index_root(root, keep_hd_subdir=False):
    """Remove previously-extracted Index_* subfolders (and stray flat wavs)."""
    if not os.path.isdir(root):
        os.makedirs(root, exist_ok=True)
        return
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path):
            if keep_hd_subdir and name == INDEX_HD_SUBDIR:
                continue
            if name.startswith("Index_"):
                shutil.rmtree(path, ignore_errors=True)
        elif name.lower().endswith(".wav"):
            # Clean up leftovers from the old flat layout.
            try:
                os.remove(path)
            except OSError:
                pass


def build_index_wavs(version, wzsound_path, common_folder=None, hd_only_folder=None,
                     progress_cb=None, cancel=None):
    """Decode every unique sound in the WZSound table to a WAV.

    Output is grouped into one subfolder per ``wzprogram_index``:
    ``<root>/Index_{wz:04d}/Audio_{au:04d}.wav``.

    Files are named with the SD audio number, so HD extraction matches SD.  The
    four sounds that only exist in HD go to ``hd_only_folder``
    (``Indexes/Index_HD``) under their own HD audio number.

    * Pass ``common_folder=None`` to only (re)build the HD-only folder.

    Byte-perfect duplicates are written only once.  Returns the count written.
    """
    try:
        with open(wzsound_path, "rb") as handle:
            data = handle.read()
    except OSError:
        return 0

    table = wd.load_wzsound_table(version)

    if common_folder:
        _clear_index_root(common_folder, keep_hd_subdir=True)
    if hd_only_folder:
        _clear_index_root(hd_only_folder, keep_hd_subdir=False)

    seen_content = {}
    used_names = {}
    written = 0
    items = list(table.items())
    total = len(items) or 1

    for index, (sid, entry) in enumerate(items):
        if cancel and cancel.get("cancelled"):
            break

        wz = entry.get("wzprogram_index")
        out_audio = entry.get("rwav_audio_number")
        is_hd_only = out_audio is None     # no number in SD numbering
        if is_hd_only:
            out_audio = entry.get("version_audio_number")

        root = hd_only_folder if is_hd_only else common_folder
        if root is None:
            continue

        size = int(entry.get("rwav_size") or 0)
        offset = wd.offset_of(entry)
        if size <= 0 or offset < 0 or offset + size > len(data):
            continue
        payload = data[offset:offset + size]
        if payload[:4] != wd.RWAV_MAGIC:
            continue

        content = wd.rwav_data_hash(payload)
        seen = seen_content.setdefault(root, set())
        if content in seen:
            if progress_cb and index % 1000 == 0:
                progress_cb(index + 1, total, "")
            continue
        seen.add(content)

        if wz is None:
            subdir = os.path.join(root, "Index_Unknown")
            base = f"Sound_{sid:06d}"
        else:
            subdir = os.path.join(root, f"Index_{wz:04d}")
            base = f"Audio_{out_audio:04d}" if out_audio is not None else f"Sound_{sid:06d}"
        os.makedirs(subdir, exist_ok=True)

        names = used_names.setdefault(subdir, set())
        filename = base + ".wav"
        suffix = 1
        while filename in names:
            filename = f"{base}_{suffix}.wav"
            suffix += 1
        names.add(filename)

        try:
            with open(os.path.join(subdir, filename), "wb") as out:
                out.write(rwav_converter.rwav_to_wav_bytes(payload))
            written += 1
        except Exception:
            pass

        if progress_cb and index % 200 == 0:
            progress_cb(index + 1, total, filename)

    if progress_cb:
        progress_cb(total, total, "")
    return written


def _index_wav_path(index_root, entry):
    """Where ``Indexes`` keeps the WAV of a WZSound table entry, or ``None``
    for an entry without a position there."""
    if entry.get("wzprogram_index") is None or entry.get("rwav_audio_number") is None:
        return None
    return os.path.join(index_root, f"Index_{entry['wzprogram_index']:04d}",
                        f"Audio_{entry['rwav_audio_number']:04d}.wav")


def build_demo_wavs(version, demo_dir, out_demo_root, progress_cb=None, cancel=None, index_root=None):
    """Decode the sounds of the uploaded demo (cutscene) ``.brsar`` files.

    ``<out_demo_root>/DemoXX_YY/Audio_{id:04d}.wav`` is written for each sound,
    once: a sound several cutscene files share is kept under the first of
    them, and a sound that is a copy of a WZSound sound is not written at all
    when its WAV is already in ``index_root`` (the ``Indexes`` folder), which
    is the case for about half of them.  SD and HD demos share the same layout
    (only byte sizes differ), so this works for either version.  Returns the
    number of WAVs written.
    """
    if not os.path.isdir(demo_dir):
        return 0

    brsar_files = sorted(
        f for f in os.listdir(demo_dir) if f.lower().endswith(".brsar")
    )
    os.makedirs(out_demo_root, exist_ok=True)
    wzsound = wd.load_wzsound_table("HD")       # the HD view holds every sound

    def in_indexes(entry):
        if not index_root:
            return False
        for sid in entry["other_file_matches"].get(wd.WZSOUND_TABLE, ()):
            path = _index_wav_path(index_root, wzsound[sid]) if sid in wzsound else None
            if path and os.path.isfile(path):
                return True
        return False

    written = 0
    kept = set()        # the content of the sounds dealt with so far
    total = len(brsar_files) or 1
    for index, fname in enumerate(brsar_files):
        if cancel and cancel.get("cancelled"):
            break

        stem = os.path.splitext(fname)[0]
        if progress_cb:
            progress_cb(index, total, stem)

        try:
            table = wd.load_demo_table(version, stem)
        except Exception:
            table = {}
        if not table:
            continue

        try:
            with open(os.path.join(demo_dir, fname), "rb") as handle:
                data = handle.read()
        except OSError:
            continue

        out_folder = os.path.join(out_demo_root, stem)
        if os.path.isdir(out_folder):
            shutil.rmtree(out_folder, ignore_errors=True)

        for sid in sorted(table):
            entry = table[sid]
            size = int(entry.get("rwav_size") or 0)
            offset = wd.offset_of(entry)
            if size <= 0 or offset < 0 or offset + size > len(data):
                continue
            payload = data[offset:offset + size]
            if payload[:4] != wd.RWAV_MAGIC:
                continue
            content = wd.rwav_data_hash(payload)
            if content in kept:
                continue
            kept.add(content)
            if in_indexes(entry):
                continue
            try:
                wav_bytes = rwav_converter.rwav_to_wav_bytes(payload)
                os.makedirs(out_folder, exist_ok=True)
                with open(os.path.join(out_folder, f"Audio_{int(sid):04d}.wav"), "wb") as out:
                    out.write(wav_bytes)
                written += 1
            except Exception:
                pass

    if progress_cb:
        progress_cb(total, total, "")
    return written


def count_rwav_refs(path):
    """Number of RWAV sounds a BRSAR contains (across every group's RWAR)."""
    import brsar_edit as be
    try:
        r = be.BrsarReader(path)
    except Exception:
        return 0
    n = 0
    with open(path, "rb") as handle:
        for g in r.iter_groups():
            n += len(r.rwar_rwavs(g, handle))
    return n


def pending_reduced_hd(working_directory):
    """``(do_wzsound, demo_files)``: what has no reduced copy yet.

    ``demo_files`` lists the demo ``.brsar`` names lacking one.  WZSound is
    skipped when its reduced copy already exists, so adding cutscene files
    later only reduces the demos.
    """
    hd_wzsound = wzsound_source_path(working_directory, "HD")
    hd_demo = demo_source_dir(working_directory, "HD")
    out_demo = reduced_hd_demo_dir(working_directory)

    do_wz = os.path.isfile(hd_wzsound) and not os.path.isfile(reduced_hd_wzsound_path(working_directory))
    demo_files = []
    if os.path.isdir(hd_demo):
        demo_files = [name for name in sorted(os.listdir(hd_demo))
                      if name.lower().endswith(".brsar") and not os.path.isfile(os.path.join(out_demo, name))]
    return do_wz, demo_files


def plan_reduced_hd(working_directory):
    """``pending_reduced_hd`` plus ``total_sounds``, the RWAV count across
    everything that will be processed (for the progress bar)."""
    do_wz, demo_files = pending_reduced_hd(working_directory)
    hd_demo = demo_source_dir(working_directory, "HD")
    total = count_rwav_refs(wzsound_source_path(working_directory, "HD")) if do_wz else 0
    total += sum(count_rwav_refs(os.path.join(hd_demo, name)) for name in demo_files)
    return do_wz, demo_files, total


def build_reduced_brsar(src_path, out_path, progress_cb=None, cancel=None, cache=None):
    """Re-encode every RWAV in a BRSAR from PCM to ADPCM, shrinking the file.

    No sound content is changed beyond the lossy PCM->ADPCM re-encode; the result
    is a smaller but functionally identical archive.  Uses the variable-size
    rebuild so the smaller sounds stay correctly aligned.

    ``progress_cb(done_sounds, total_sounds, phase)`` reports per-sound progress
    during the encode pass (``phase="Encoding"``) and holds at the total during
    the rebuild (``phase="Rebuilding"``).  ``cache`` (a dict) lets several files
    share the encoded result of sounds they have in common.  Returns the number
    of sounds."""
    import hashlib
    import brsar_edit as be

    r = be.BrsarReader(src_path)
    refs = []
    with open(src_path, "rb") as handle:
        for g in r.iter_groups():
            refs.extend(r.rwar_rwavs(g, handle))

        if cache is None:
            cache = {}
        replacements = {}
        nrefs = len(refs) or 1
        for i, ref in enumerate(refs):
            if cancel and cancel.get("cancelled"):
                return 0
            handle.seek(ref.abs_offset)
            rwav = handle.read(ref.size)
            key = hashlib.blake2b(rwav, digest_size=16).digest()
            adpcm = cache.get(key, "miss")
            if adpcm == "miss":
                try:
                    enc = rwav_converter.reencode_rwav_adpcm(rwav)
                    adpcm = enc if len(enc) < len(rwav) else None
                except Exception:
                    adpcm = None
                cache[key] = adpcm
            if adpcm is not None:
                replacements[ref.abs_offset] = adpcm
            if progress_cb and i % 100 == 0:
                progress_cb(i, nrefs, "Encoding")

    if cancel and cancel.get("cancelled"):
        return 0

    def cb(done, tot):
        if progress_cb:
            progress_cb(nrefs, nrefs, "Rebuilding")

    be.rebuild_with_replacement(src_path, out_path, replacements,
                                progress_cb=cb, ignore_missing=True)
    if progress_cb:
        progress_cb(nrefs, nrefs, "Rebuilding")
    return len(refs)


def build_reduced_hd(working_directory, progress_cb=None, cancel=None):
    """One-time (or incremental) build of the reduced HD WZSound + demo files.

    Only processes what is missing: if the reduced WZSound already exists it is
    left alone and just the demo files are reduced.  ``progress_cb(done, total,
    phase)`` counts *sounds* across everything being processed.  Missing HD demo
    folder is fine.  Returns ``(did_wzsound, demo_count)``.
    """
    do_wz, demo_files, total = plan_reduced_hd(working_directory)
    total = total or 1
    base = [0]
    cache = {}  # the cutscene files repeat many sounds

    def file_cb(done, _file_total, phase):
        if progress_cb:
            progress_cb(min(base[0] + done, total), total, phase)

    if do_wz:
        hd_wzsound = wzsound_source_path(working_directory, "HD")
        out_wzsound = reduced_hd_wzsound_path(working_directory)
        os.makedirs(os.path.dirname(out_wzsound), exist_ok=True)
        n = build_reduced_brsar(hd_wzsound, out_wzsound, progress_cb=file_cb, cancel=cancel, cache=cache)
        base[0] += n
        if cancel and cancel.get("cancelled"):
            return (False, 0)

    done_demos = 0
    if demo_files:
        hd_demo = demo_source_dir(working_directory, "HD")
        out_demo = reduced_hd_demo_dir(working_directory)
        os.makedirs(out_demo, exist_ok=True)
        for name in demo_files:
            if cancel and cancel.get("cancelled"):
                break
            src = os.path.join(hd_demo, name)
            dst = os.path.join(out_demo, name)
            try:
                n = build_reduced_brsar(src, dst, progress_cb=file_cb, cancel=cancel, cache=cache)
            except Exception:
                # A demo whose structure we can't reduce is copied as-is.
                shutil.copyfile(src, dst)
                n = count_rwav_refs(src)
            base[0] += n
            done_demos += 1

    return (do_wz, done_demos)


def _wav_filename(key: dict) -> str:
    if key["kind"] == "wz":
        return "Audio_{:04d}_{:04d}.wav".format(key["wzprogram_index"], key["rwav_audio_number"])
    return "{}_{:02d}_{:04d}.wav".format(key["demo_name"], key["rank"], key["rwav_audio_number"])


def _wzsound_first(selections):
    """The selections with the WZSound positions before the cutscene ones (each
    in their own order), so that a sound both have is named after WZSound's."""
    return sorted(selections, key=lambda selection: selection[3] is not None)


def select_sounds(version, instructions, working_directory):
    """The manifest, ``{filename: [stable keys]}``, of the sounds ``instructions``
    select, worked out from the sound tables alone.

    Copies of one game sound share a file, whichever of WZSound and the
    cutscene files they are in.  The file is named after the first position
    that selects the sound, a WZSound position if there is one.  A cutscene
    position only counts when its cutscene file was uploaded.
    """
    demo_dirs = [demo_source_dir(working_directory, v) for v in ("SD", "HD")]
    uploaded = {}

    def has_demo(name):
        if name not in uploaded:
            uploaded[name] = any(os.path.isfile(os.path.join(folder, f"{name}.brsar")) for folder in demo_dirs)
        return uploaded[name]

    sound_file = {}
    manifest = {}
    seen_keys = set()
    for key, _sid, entry, demo_name in _wzsound_first(wd._iter_selections(instructions, version)):
        if demo_name and not has_demo(demo_name):
            continue
        sound = entry.get("rwav_data_hash")
        filename = sound_file.get(sound)
        if filename is None:
            filename = _wav_filename(key)
            base, ext = os.path.splitext(filename)
            suffix = 1
            while filename in manifest:
                filename = f"{base}_{suffix}{ext}"
                suffix += 1
            sound_file[sound] = filename
            manifest[filename] = []
        signature = (filename, wd._key_signature(key))
        if signature not in seen_keys:
            seen_keys.add(signature)
            manifest[filename].append(key)
    return manifest


def original_wav_path(working_directory, version, keys):
    """Where the ``Indexes`` or ``Demo`` folder holds the original of a project
    sound, given the sound's stable ``keys``.

    Returns ``(path, found)``.  When the WAV is not there, ``path`` is where it
    belongs, or ``None`` if the tables do not know the sound.
    """
    index_root = os.path.join(working_directory, INDEX_DIR)
    candidates = []
    for key in keys:
        # Each sound is kept once, under the first of its copies: WZSound's
        # (``Indexes``) before those of the cutscene files (``Demo``).
        copies = wd.resolve_key_copies(version, key)
        for file, sid, entry in sorted(copies, key=lambda copy: (copy[0] is not None, copy[0] or "", copy[1])):
            if file is None:
                path = _index_wav_path(index_root, entry)
            else:
                path = os.path.join(working_directory, DEMO_DIR, file, f"Audio_{int(sid):04d}.wav")
            if path and path not in candidates:
                candidates.append(path)
        if candidates:
            break
    for path in candidates:
        if os.path.isfile(path):
            return path, True
    return (candidates[0] if candidates else None), False


def extract_original_wav(working_directory, version, keys):
    """Decode the original of a project sound into the ``Indexes`` or ``Demo``
    folder again, for when its WAV has gone missing there.

    Returns the path of the WAV, or ``None`` when no uploaded game file holds
    the sound.
    """
    path, found = original_wav_path(working_directory, version, keys)
    if found or path is None:
        return path
    absent = set()
    for source_version in (version, "HD" if version == "SD" else "SD"):
        for key in keys:
            # Any copy will do: they are the same bytes.
            for file, _sid, entry in wd.resolve_key_copies(source_version, key):
                if file is None:
                    source = wzsound_source_path(working_directory, source_version)
                else:
                    source = os.path.join(demo_source_dir(working_directory, source_version), f"{file}.brsar")
                if source in absent:
                    continue
                if not os.path.isfile(source):
                    absent.add(source)
                    continue
                try:
                    with open(source, "rb") as handle:
                        handle.seek(wd.offset_of(entry))
                        payload = handle.read(int(entry.get("rwav_size") or 0))
                    wav_bytes = rwav_converter.rwav_to_wav_bytes(payload)
                except Exception:
                    continue
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as handle:
                    handle.write(wav_bytes)
                return path
    return None


def extract_instruction_sounds(working_directory, version, instructions, progress_cb=None, cancel=None):
    """Put the original WAV of every sound each instruction selects into
    ``Instructions/Sounds/<name>``.

    ``instructions`` is ``{folder name: merged instruction dict}``.  The WAVs
    are named as in a project (so one can be edited and used as a replacement)
    and copied from the ``Indexes`` and ``Demo`` folders; a folder ends up
    holding exactly its instruction's sounds, so WAVs of sounds it no longer
    selects are removed.

    Returns ``{"sounds": how many were written, "missing": [those that could
    not be]}``.
    """
    out_root = os.path.join(working_directory, INSTRUCTION_SOUNDS_DIR)
    selected = {name: select_sounds(version, merged, working_directory) for name, merged in instructions.items()}
    total = sum(map(len, selected.values())) or 1
    summary = {"sounds": 0, "missing": []}
    done = 0
    for name, manifest in selected.items():
        folder = os.path.join(out_root, name)
        if manifest:
            os.makedirs(folder, exist_ok=True)
        if os.path.isdir(folder):
            for old in os.listdir(folder):
                if old.lower().endswith(".wav") and old not in manifest:
                    os.remove(os.path.join(folder, old))
        for filename, keys in manifest.items():
            if cancel and cancel.get("cancelled"):
                return summary
            source = extract_original_wav(working_directory, version, keys)
            if source and os.path.isfile(source):
                shutil.copyfile(source, os.path.join(folder, filename))
                summary["sounds"] += 1
            else:
                summary["missing"].append(f"{name}/{filename}")
            done += 1
            if progress_cb:
                progress_cb(done, total, filename)
    return summary


def extract_sound_wavs(version, instructions, wzsound_path, demo_dir, output_folder,
                       progress_cb=None, cancel=None, wz_locations=None, demo_locations=None):
    """Decode every selected sound of a WZSound (and its cutscene files) to a
    WAV in ``output_folder``, which is emptied of WAVs first.  Returns the
    manifest dict (filename -> [stable keys]).

    This is how a modified WZSound becomes a project: the WAVs are its
    replacements.  Copies of one game sound share a file, across WZSound and
    the cutscene files, unless the files being read give them different audio
    (see ``wd.sound_group_key``); the file is named after a WZSound position
    if there is one.

    ``wz_locations`` (from ``wd.locate_sounds``) gives the real position of each
    WZSound sound when ``wzsound_path`` is a rebuilt file whose data has shifted.
    ``demo_locations(demo_name)`` returns the positions in a cutscene file, by
    table id (see ``wd.locate_demo_sounds``).
    """
    os.makedirs(output_folder, exist_ok=True)
    for name in os.listdir(output_folder):
        if name.lower().endswith(".wav") or name == wd.MANIFEST_NAME:
            try:
                os.remove(os.path.join(output_folder, name))
            except OSError:
                pass

    cache = wd._FileCache()
    wz_bytes = cache.read(wzsound_path) if wzsound_path else None

    content_to_file = {}
    manifest = {}
    seen_keys = set()

    selections = _wzsound_first(wd._iter_selections(instructions, version))
    total = len(selections) or 1
    located_demos = {}

    for index, (key, sid, entry, demo_name) in enumerate(selections):
        if cancel and cancel.get("cancelled"):
            break

        if demo_name:
            source = cache.read(os.path.join(demo_dir, f"{demo_name}.brsar")) if demo_dir else None
        else:
            source = wz_bytes
        if source is None:
            continue

        offset = wd.offset_of(entry)
        size = int(entry.get("rwav_size") or 0)
        if demo_name:
            if demo_locations is not None:
                if demo_name not in located_demos:
                    located_demos[demo_name] = demo_locations(demo_name) or {}
                offset, size = located_demos[demo_name].get(sid, (offset, size))
        elif wz_locations:
            offset, size = wz_locations.get(offset, (offset, size))
        if size <= 0 or offset < 0 or offset + size > len(source):
            continue

        payload = source[offset:offset + size]
        if payload[:4] != wd.RWAV_MAGIC:
            continue

        dedup_key = wd.sound_group_key(entry, payload)

        filename = content_to_file.get(dedup_key)
        if filename is None:
            filename = _wav_filename(key)
            base, ext = os.path.splitext(filename)
            suffix = 1
            while filename in manifest:
                filename = f"{base}_{suffix}{ext}"
                suffix += 1
            content_to_file[dedup_key] = filename
            manifest[filename] = []
            try:
                wav_bytes = rwav_converter.rwav_to_wav_bytes(payload)
            except Exception as exc:  # pragma: no cover - defensive
                print(f"[WARN] Could not decode {filename}: {exc}")
                del manifest[filename]
                continue
            with open(os.path.join(output_folder, filename), "wb") as handle:
                handle.write(wav_bytes)

        signature = (filename, wd._key_signature(key))
        if signature not in seen_keys:
            seen_keys.add(signature)
            manifest[filename].append(key)

        if progress_cb:
            progress_cb(index + 1, total, filename)

    return manifest


def _sound_bank_folder(project_dir, group=None):
    folder = os.path.join(project_dir, SOUND_BANK_DIR)
    return os.path.join(folder, group) if group else folder


def sound_bank_contents(project_dir):
    """A project's sound bank as ``(sounds, groups)``, everything by name.

    ``sounds`` are the files directly in its folder; ``groups`` is ``[(name,
    [files])]`` for its subfolders, which the list shows as dropdowns.
    """
    def listed(folder):
        """``(files, folders)`` in ``folder``, by name."""
        try:
            with os.scandir(folder) as found:
                entries = sorted(found, key=lambda entry: entry.name.lower())
        except OSError:
            return [], []
        return ([entry.path for entry in entries if entry.is_file()],
                [entry.path for entry in entries if entry.is_dir()])

    sounds, folders = listed(_sound_bank_folder(project_dir))
    return sounds, [(os.path.basename(folder), listed(folder)[0]) for folder in folders]


def _sound_bank_name(project_dir, path):
    """A sound-bank sound as the uses file names it: its path inside the sound
    bank, with ``/`` between a dropdown and the file."""
    return os.path.relpath(path, _sound_bank_folder(project_dir)).replace(os.sep, "/")


def load_sound_bank_recipes(project_dir):
    """``{project sound: recipe}``: how each replaced project sound (the name of
    its WAV) was made from the sound bank.  A project sound replaced with a
    sound from elsewhere is not in it.

    A recipe is ``{"clips": [...], "effects": {...} or None}``.  Its clips, in
    the order they play, are ``{"sound": name}`` for a sound-bank sound (with
    ``start``, ``length`` and ``total`` in samples when it is known which part
    of it was kept), ``{"silence": seconds}`` and ``{"fade": seconds}`` (no
    sound, but how its neighbours fade); its effects are how the effects
    were set.
    """
    try:
        with open(os.path.join(project_dir, SOUND_BANK_USES_NAME), "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(stored, dict):
        return {}
    recipes = {}
    for filename, recipe in stored.items():
        # A file written before recipes were kept only names the sounds: one, or a list of them.
        if isinstance(recipe, str):
            recipe = [recipe]
        if isinstance(recipe, list):
            recipe = {"clips": [{"sound": str(name)} for name in recipe]}
        if not isinstance(recipe, dict) or not isinstance(recipe.get("clips"), list):
            continue
        clips = [clip for clip in recipe["clips"] if isinstance(clip, dict)
                 and (isinstance(clip.get("sound"), str) or "silence" in clip or "fade" in clip)]
        if clips:
            effects = recipe.get("effects")
            recipes[filename] = {"clips": clips, "effects": effects if isinstance(effects, dict) else None}
    return recipes


def load_sound_bank_uses(project_dir):
    """``{project sound: [sound-bank sounds]}``: which sounds of the sound bank
    each replaced project sound was made from, each once, in the order they
    play (see ``load_sound_bank_recipes``)."""
    uses = {}
    for filename, recipe in load_sound_bank_recipes(project_dir).items():
        names = list(dict.fromkeys(clip["sound"] for clip in recipe["clips"] if "sound" in clip))
        if names:
            uses[filename] = names
    return uses


def _save_sound_bank_recipes(project_dir, recipes):
    with open(os.path.join(project_dir, SOUND_BANK_USES_NAME), "w", encoding="utf-8") as handle:
        json.dump(recipes, handle, indent=2, sort_keys=True)


def set_sound_bank_use(project_dir, filename, clips=(), effects=None):
    """Record how the project sound ``filename`` was just replaced.

    ``clips`` are what it was made of on the sound bank, as a recipe has them
    (see ``load_sound_bank_recipes``) but with the ``path`` of a sound-bank
    sound in place of its name, and ``effects`` how the effects were set.
    Without clips it was replaced with a sound from elsewhere, which ends the
    use of whichever sound-bank sounds it had before.
    """
    stored = []
    for clip in clips or ():
        clip = dict(clip)
        if "path" in clip:
            clip["sound"] = _sound_bank_name(project_dir, clip.pop("path"))
        stored.append(clip)
    recipe = {"clips": stored, "effects": effects} if stored else None

    recipes = load_sound_bank_recipes(project_dir)
    if recipes.get(filename) != recipe:
        if recipe:
            recipes[filename] = recipe
        else:
            del recipes[filename]
        _save_sound_bank_recipes(project_dir, recipes)


def sound_bank_recipe(project_dir, filename):
    """How the project sound ``filename`` was made on the sound bank, to make it
    again: ``(clips, effects)`` as ``set_sound_bank_use`` takes them.  There
    are no clips when it was not made there."""
    recipe = load_sound_bank_recipes(project_dir).get(filename)
    if not recipe:
        return [], None
    folder = _sound_bank_folder(project_dir)
    clips = []
    for clip in recipe["clips"]:
        clip = dict(clip)
        if "sound" in clip:
            clip["path"] = os.path.join(folder, *clip.pop("sound").split("/"))
        clips.append(clip)
    return clips, recipe["effects"]


def sound_bank_users(project_dir):
    """``{sound-bank file: [project sounds made from it]}``, counting only the
    project sounds that still have their replacement (see ``replaced_sounds``)."""
    replaced = replaced_sounds(project_dir)
    folder = _sound_bank_folder(project_dir)
    users = {}
    for filename, names in sorted(load_sound_bank_uses(project_dir).items()):
        if filename in replaced:
            for name in names:
                users.setdefault(os.path.normcase(os.path.join(folder, *name.split("/"))), []).append(filename)
    return users


def _follow_sound_bank_moves(project_dir, moved):
    """Keep the recipes pointing at sound-bank sounds that moved (``{where a
    sound was: where it is now}``)."""
    names = {_sound_bank_name(project_dir, old): _sound_bank_name(project_dir, new)
             for old, new in moved.items() if old != new}
    recipes = load_sound_bank_recipes(project_dir)
    followed = False
    for recipe in recipes.values():
        for clip in recipe["clips"]:
            if clip.get("sound") in names:
                clip["sound"] = names[clip["sound"]]
                followed = True
    if followed:
        _save_sound_bank_recipes(project_dir, recipes)


def create_sound_bank_group(project_dir, name):
    """Make the dropdown ``name`` in a project's sound bank; returns whether
    it is new."""
    folder = _sound_bank_folder(project_dir, name)
    if os.path.exists(folder):
        return False
    os.makedirs(folder)
    return True


def _free_name(folder, name):
    """``name``, or ``name`` with a number after it, that nothing in ``folder`` has."""
    base, extension = os.path.splitext(name)
    number = 1
    while os.path.exists(os.path.join(folder, name)):
        number += 1
        name = f"{base} ({number}){extension}"
    return name


def _move_into(source, folder):
    """Move ``source`` into ``folder``; returns where it is now.  A sound the
    folder has already (same name, same content) is not kept twice; one whose
    name is taken by another sound gets a number after its name."""
    target = os.path.join(folder, os.path.basename(source))
    if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(target)):
        return target
    if os.path.isfile(source) and os.path.isfile(target) and filecmp.cmp(source, target, shallow=False):
        os.remove(source)
    else:
        target = os.path.join(folder, _free_name(folder, os.path.basename(source)))
        # Renamed, not copied and deleted: a file something still has open then
        # stays where it is instead of ending up in both places.
        os.rename(source, target)
    return target


def move_sound_bank_sounds(project_dir, paths, group=None):
    """Move sounds of a project's sound bank into its dropdown ``group``, or out
    of the dropdowns (``None``).

    Returns ``({where a sound was: where it is now}, [what could not be moved])``.
    """
    folder = _sound_bank_folder(project_dir, group)
    moved, errors = {}, []
    for path in paths:
        try:
            moved[path] = _move_into(path, folder)
        except OSError as error:
            errors.append(f"{os.path.basename(path)}: {error}")
    _follow_sound_bank_moves(project_dir, moved)
    return moved, errors


def delete_sound_bank_group(project_dir, name):
    """Remove the dropdown ``name`` from a project's sound bank.  The sounds in
    it are kept: they move out into the sound bank's own folder.

    Returns ``{where a sound was: where it is now}``.
    """
    folder = _sound_bank_folder(project_dir, name)
    main = _sound_bank_folder(project_dir)
    moved = {}
    for entry in sorted(os.listdir(folder), key=str.lower):
        moved[os.path.join(folder, entry)] = _move_into(os.path.join(folder, entry), main)
    _follow_sound_bank_moves(project_dir, moved)
    os.rmdir(folder)
    return moved


def add_to_sound_bank(project_dir, paths):
    """Copy sound files into a project's sound bank, keeping their names.

    A file that is already there is not copied again; one that has the name of
    a different sound there gets a number after its name.  Returns ``([where
    each file is in the bank], [what could not be copied])``.
    """
    folder = _sound_bank_folder(project_dir)
    os.makedirs(folder, exist_ok=True)
    added, errors = [], []
    for path in paths:
        try:
            target = os.path.join(folder, os.path.basename(path))
            if not (os.path.isfile(target) and filecmp.cmp(path, target, shallow=False)):
                target = os.path.join(folder, _free_name(folder, os.path.basename(path)))
                shutil.copyfile(path, target)
            added.append(target)
        except OSError as error:
            errors.append(f"{os.path.basename(path)}: {error}")
    return added, errors


def sound_compact_name(version, keys) -> str:
    """Short label: ``Index 0: 0 - NAME`` (or demo variant)."""
    if not keys:
        return "Unknown"
    key = keys[0]
    name = None
    for _sid, entry in wd.resolve_key_ids(version, key):
        if entry.get("sound_name"):
            name = entry["sound_name"]
            break
    if key.get("kind") == "demo":
        prefix = f"{key.get('demo_name')}: {key.get('rwav_audio_number')}"
    else:
        prefix = f"Index {key.get('wzprogram_index')}: {key.get('rwav_audio_number')}"
    return f"{prefix} - {name}" if name else prefix


def rows(manifest, version):
    """Return sorted row metadata dicts for the UI."""
    result = []
    for filename in sorted(manifest.keys()):
        keys = manifest[filename]
        result.append({
            "filename": filename,
            "compact_name": sound_compact_name(version, keys),
        })
    return result


def _files_by_sound(version, manifest):
    """``{(file, sound id): filename}`` for every copy of each manifest file's
    sounds; ``file`` is ``None`` for WZSound, else a cutscene file's name."""
    found = {}
    for filename, keys in manifest.items():
        for key in keys:
            for file, sid, _entry in wd.resolve_key_copies(version, key):
                found.setdefault((file, sid), filename)
    return found


def filenames_for_instructions(version, instructions, manifest):
    """Ordered, de-duplicated list of manifest filenames selected by a single
    instruction set (used to group the UI list by instruction file).

    A file belongs to an instruction that names its sound or any identical
    copy of it, in WZSound or a cutscene file, whichever position the project
    was built from.
    """
    sound_to_file = _files_by_sound(version, manifest)
    result = []
    seen = set()
    for _key, sid, _entry, demo_name in wd._iter_selections(instructions, version):
        filename = sound_to_file.get((demo_name, sid))
        if filename and filename not in seen:
            seen.add(filename)
            result.append(filename)
    return result


# A re-encode of the same audio scores well above this against the original
# (lowest measured: 16 dB); a replaced sound scores around 0 dB or differs in length.
SAME_AUDIO_MIN_SNR_DB = 12.0


def make_same_audio_check(reference_version, reference_path):
    """Build the ``same_audio(entry, payload)`` test for ``wd.diff_changed_keys_by_hash``.

    True when ``payload`` decodes to the same audio as the unmodified sound in
    ``reference_path`` (an original WZSound of ``reference_version``, which may
    be a different version than the file being scanned).
    """
    np = rwav_converter._np
    reference_table = wd.load_wzsound_table(reference_version)

    def same_audio(entry, payload):
        ref = reference_table.get(entry["id"])
        if ref is None:
            return False
        with open(reference_path, "rb") as handle:
            handle.seek(wd.offset_of(ref))
            original = rwav_converter.read_rwav(handle.read(int(ref.get("rwav_size") or 0)))
        candidate = rwav_converter.read_rwav(payload)
        if (len(original.channels), original.sample_rate, original.num_samples) != \
                (len(candidate.channels), candidate.sample_rate, candidate.num_samples):
            return False
        signal = noise = 0.0
        for a, b in zip(original.channels, candidate.channels):
            if np is not None:
                xa = np.asarray(a.samples, dtype=np.float64)
                xb = np.asarray(b.samples, dtype=np.float64)
                signal += float(np.sum(xa * xa))
                noise += float(np.sum((xa - xb) ** 2))
            else:
                signal += sum(x * x for x in a.samples)
                noise += sum((x - y) * (x - y) for x, y in zip(a.samples, b.samples))
        if noise == 0:
            return True
        if signal == 0:
            return False
        return 10 * math.log10(signal / noise) >= SAME_AUDIO_MIN_SNR_DB

    return same_audio


# --------------------------------------------------------------------------- #
# Patching                                                                     #
# --------------------------------------------------------------------------- #

def _resolve_targets(version, keys):
    """Return ``[(target, offset, size)]`` for every copy of the keys' sounds.
    ``target`` is ``None`` for WZSound, else the demo file name."""
    seen = {}
    for key in keys:
        for target, _sid, entry in wd.resolve_key_copies(version, key):
            offset = wd.offset_of(entry)
            seen[(target, offset)] = (target, offset, int(entry.get("rwav_size") or 0))
    return [seen[k] for k in sorted(seen, key=lambda t: (t[0] or "", t[1]))]


def replaced_sounds(project_dir, manifest=None):
    """``{filename: keys}`` of the project sounds that have a replacement.

    A replacement is a WAV in ``ModifiedWavs`` with the project sound's name.
    WAVs left there by sounds that are no longer part of the project are ignored
    (and count again once the sound is added back).
    """
    if manifest is None:
        manifest = wd.load_manifest(project_dir)
    try:
        present = set(os.listdir(os.path.join(project_dir, MODIFIED_DIR)))
    except OSError:
        return {}
    return {filename: keys for filename, keys in manifest.items() if filename in present}


def follows_default_level(recipe):
    """Whether a replacement has no volume of its own, so that it is as loud as
    the default says: ``recipe`` is how it was made (see
    ``load_sound_bank_recipes``; ``None`` for one that was not made on the
    sound bank).  It has one once it is made where the volume can be chosen."""
    effects = (recipe or {}).get("effects")
    return not (isinstance(effects, dict) and effects.get("level") in rwav_converter.LEVELS)


def default_level_followers(project_dir):
    """``{filename: keys}`` of the replacements of a project that have no
    volume of their own (see ``follows_default_level``)."""
    recipes = load_sound_bank_recipes(project_dir)
    return {filename: keys for filename, keys in replaced_sounds(project_dir).items()
            if follows_default_level(recipes.get(filename))}


def _wav_digest(data):
    return hashlib.blake2b(data, digest_size=16).hexdigest()


def _load_levelled(project_dir):
    """``{filename: the digest of its WAV}`` for the replacements that were made
    louder or quieter by the default: what each was made into."""
    try:
        with open(os.path.join(project_dir, NORMAL_LEVEL_DIR, _LEVELLED_NAME), "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return {}
    return {name: digest for name, digest in stored.items() if isinstance(digest, str)} if isinstance(stored, dict) else {}


def _save_levelled(project_dir, made):
    folder = os.path.join(project_dir, NORMAL_LEVEL_DIR)
    path = os.path.join(folder, _LEVELLED_NAME)
    if made:
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(made, handle, indent=2, sort_keys=True)
        return
    # Nothing is kept any more: the note goes, and the folder if nothing else is in it.
    for remove, leftover in ((os.remove, path), (os.rmdir, folder)):
        try:
            remove(leftover)
        except OSError:
            pass


def apply_default_level(working_directory, version, project_dir, level, progress=None, cancel=None):
    """Make the replacements of a project that have no volume of their own as
    loud as ``level`` says (one of ``rwav_converter.LEVELS``): as they were
    made, or as loud as the sound each replaces, on average or at its peak.

    Such a replacement is made from what it was made as, however often the
    default changes: while it is louder or quieter than that, the WAV it was
    made as is kept in ``NORMAL_LEVEL_DIR``, and it is back as it was once the
    default leaves it as it is again.  A replacement that was changed since by
    something else (it is not what it was made into here) is what it is made
    from, from then on.  One whose original cannot be had stays as it is.

    ``progress(done, total)`` counts replacements; ``cancel`` is the flag
    ``{"cancelled": bool}``.  Returns ``{"followers": how many have no volume
    of their own, "own": how many have, "changed": how many were written,
    "no_original": [...], "failed": [...]}``.
    """
    replaced = replaced_sounds(project_dir)
    followers = default_level_followers(project_dir)
    modified_dir = os.path.join(project_dir, MODIFIED_DIR)
    normal_dir = os.path.join(project_dir, NORMAL_LEVEL_DIR)
    made = _load_levelled(project_dir)
    summary = {"followers": len(followers), "own": len(replaced) - len(followers), "changed": 0,
               "no_original": [], "failed": []}

    def read(path):
        with open(path, "rb") as handle:
            return handle.read()

    def write(path, data):
        with open(path, "wb") as handle:
            handle.write(data)

    def forget(filename):
        """Nothing is kept of ``filename`` any more."""
        if made.pop(filename, None) is not None:
            _save_levelled(project_dir, made)
        try:
            os.remove(os.path.join(normal_dir, filename))
        except OSError:
            pass

    for done, filename in enumerate(sorted(followers)):
        if cancel and cancel.get("cancelled"):
            break
        if progress:
            progress(done, len(followers))
        path, kept = os.path.join(modified_dir, filename), os.path.join(normal_dir, filename)
        try:
            current = read(path)
            # What it was made as: kept, as long as it still is what it was made into here.
            kept_is_its = made.get(filename) == _wav_digest(current) and os.path.isfile(kept)
            base = read(kept) if kept_is_its else current
            wanted = base
            if level != rwav_converter.LEVEL_NORMAL:
                original = extract_original_wav(working_directory, version, followers[filename])
                if original is None:
                    summary["no_original"].append(filename)
                    continue
                wanted = rwav_converter.match_level_wav_bytes(base, read(original), level)
            if wanted == base:
                if current != base:
                    write(path, base)
                forget(filename)
            else:
                # What it was made as is kept before it is made into something else, and
                # what that is is noted before it is written: whatever goes wrong in
                # between, it is never taken for what it was made as.
                if not kept_is_its:
                    os.makedirs(normal_dir, exist_ok=True)
                    write(kept, base)
                if made.get(filename) != _wav_digest(wanted):
                    made[filename] = _wav_digest(wanted)
                    _save_levelled(project_dir, made)
                if wanted != current:
                    write(path, wanted)
            summary["changed"] += wanted != current
        except Exception:
            summary["failed"].append(filename)

    # A replacement that has a volume of its own now, or is gone, has nothing kept.
    try:
        kept_files = set(os.listdir(normal_dir)) - {_LEVELLED_NAME}
    except OSError:
        kept_files = set()
    for filename in (set(made) | kept_files) - set(followers):
        forget(filename)
    _save_levelled(project_dir, made)
    if progress:
        progress(len(followers), len(followers))
    return summary


def carry_replacements(version, old_manifest, new_manifest, project_dir):
    """Keep replacements attached after the project's sounds were built again.

    A file is named after the position its sound was selected by, so the same
    sound can come back under another name (the instructions now name a
    different copy of it); its replacement is renamed to match.  Returns how
    many replacements were renamed.
    """
    modified_dir = os.path.join(project_dir, MODIFIED_DIR)
    try:
        present = set(os.listdir(modified_dir))
    except OSError:
        return 0

    new_names = _files_by_sound(version, new_manifest)
    renamed = {}
    for filename, keys in old_manifest.items():
        if filename not in present or filename in new_manifest:
            continue
        target = next((new_names[(file, sid)] for key in keys
                       for file, sid, _entry in wd.resolve_key_copies(version, key)
                       if (file, sid) in new_names), None)
        if target is None or target in present:
            continue
        os.replace(os.path.join(modified_dir, filename), os.path.join(modified_dir, target))
        present.add(target)
        renamed[filename] = target
    if renamed:
        # What is known about a replacement goes along with it.
        recipes = load_sound_bank_recipes(project_dir)
        if any(filename in recipes for filename in renamed):
            _save_sound_bank_recipes(project_dir, {renamed.get(filename, filename): recipe
                                                   for filename, recipe in recipes.items()})
        # So does what it was made as, when the default volume made it louder or quieter.
        made = _load_levelled(project_dir)
        if any(filename in made for filename in renamed):
            normal_dir = os.path.join(project_dir, NORMAL_LEVEL_DIR)
            for filename, target in renamed.items():
                if filename in made and os.path.isfile(os.path.join(normal_dir, filename)):
                    os.replace(os.path.join(normal_dir, filename), os.path.join(normal_dir, target))
            _save_levelled(project_dir, {renamed.get(filename, filename): digest for filename, digest in made.items()})
    return len(renamed)


# Encoded replacements of this run by WAV content, so patching SD and then HD
# (or patching again after changing one sound) encodes each WAV once.
_ENCODED = {}
_ENCODED_LIMIT = 256 * 1024 * 1024


def encode_replacements(wavs, progress=None):
    """Encode ``{name: WAV bytes}`` to ADPCM RWAVs.

    Returns ``({name: RWAV bytes}, [names that could not be encoded])``.
    ``progress(done, total)`` counts samples.
    """
    digests = {name: hashlib.blake2b(data, digest_size=16).digest() for name, data in wavs.items()}
    pending = {}
    for name, digest in digests.items():
        if digest not in _ENCODED:
            pending.setdefault(digest, wavs[name])

    failures = set()
    if pending:
        if sum(map(len, _ENCODED.values())) > _ENCODED_LIMIT:
            _ENCODED.clear()
        for digest, result in zip(pending, rwav_converter.wavs_to_rwavs(list(pending.values()), progress)):
            if isinstance(result, Exception):
                failures.add(digest)
            else:
                _ENCODED[digest] = result

    encoded = {name: _ENCODED[digest] for name, digest in digests.items() if digest in _ENCODED}
    return encoded, sorted(name for name, digest in digests.items() if digest in failures)


def _patch_by_rebuild(version, project_dir, wz_source, demo_source_dir, out_wzsound,
                      out_demo_dir=None, wz_offsets=None, demo_offsets=None,
                      progress_cb=None, cancel=None):
    """Encode every replacement and apply it by rebuilding the archives, so a
    sound may be any size.  Used for the WZSound and for the demo/cutscene files.

    ``wz_offsets`` / ``demo_offsets(name)`` translate table offsets to positions
    in a source whose data has shifted (the reduced HD files); ``None`` means
    the source is an unmodified file and the table offsets apply as they are.

    A replacement goes to every copy of its sound, in WZSound and in the
    cutscene files; the copies in cutscene files that are not in
    ``demo_source_dir`` (or all of them, without ``out_demo_dir``) are left out.

    Returns a summary; ``failed`` lists replacements that could not be encoded.
    Nothing is written when the patch is cancelled.
    """
    import brsar_edit as be

    demo_sources = {}

    def demo_source(name):
        """The cutscene file ``name`` to patch, or ``None`` when it is not there."""
        if name not in demo_sources:
            source = os.path.join(demo_source_dir, name + ".brsar") if out_demo_dir and demo_source_dir else None
            demo_sources[name] = source if source and os.path.isfile(source) else None
        return demo_sources[name]

    replaced = replaced_sounds(project_dir)
    modified_dir = os.path.join(project_dir, MODIFIED_DIR)
    summary = {"patched": 0, "locations": 0, "missing": 0, "failed": []}
    wz_replacements = {}
    demo_replacements = {}   # demo name -> {offset: rwav}

    wavs = {}
    for filename in sorted(replaced):
        try:
            with open(os.path.join(modified_dir, filename), "rb") as handle:
                wavs[filename] = handle.read()
        except OSError:
            summary["failed"].append(filename)

    # Encoding is the first half of the progress, rebuilding the second.
    def encoding_progress(done, total):
        if progress_cb:
            progress_cb(done, total * 2, "Encoding replacements")

    encoded, unreadable = encode_replacements(wavs, encoding_progress)
    summary["failed"] = sorted(summary["failed"] + unreadable)
    if cancel and cancel.get("cancelled"):
        return summary

    for filename in sorted(encoded):
        rwav = encoded[filename]
        wrote = False
        for target, offset, _size in _resolve_targets(version, replaced[filename]):
            if target is None:
                real = offset if wz_offsets is None else wz_offsets.get(offset)
                if real is None:
                    continue
                wz_replacements[real] = rwav
            else:
                if demo_source(target) is None:
                    continue
                real = offset if demo_offsets is None else demo_offsets(target).get(offset)
                if real is None:
                    continue
                demo_replacements.setdefault(target, {})[real] = rwav
            summary["locations"] += 1
            wrote = True
        if wrote:
            summary["patched"] += 1

    if wz_source and os.path.isfile(wz_source) and out_wzsound:
        os.makedirs(os.path.dirname(out_wzsound), exist_ok=True)
        if wz_replacements:
            def cb(done, total):
                if progress_cb:
                    progress_cb(total + done, total * 2, "Rebuilding WZSound")
            summary["missing"] += len(be.rebuild_with_replacement(
                wz_source, out_wzsound, wz_replacements, progress_cb=cb, ignore_missing=True))
        else:
            shutil.copyfile(wz_source, out_wzsound)

    for name, replacements in sorted(demo_replacements.items()):
        os.makedirs(out_demo_dir, exist_ok=True)
        summary["missing"] += len(be.rebuild_with_replacement(
            demo_source(name), os.path.join(out_demo_dir, name + ".brsar"), replacements, ignore_missing=True))

    summary["locations"] -= summary["missing"]
    return summary


def patch_project(version, project_dir, wzsound_path, demo_dir,
                  out_wzsound, out_demo_dir=None, progress_cb=None, cancel=None):
    """Patch unmodified ``version`` files with the project's replacements."""
    return _patch_by_rebuild(version, project_dir, wzsound_path, demo_dir, out_wzsound,
                             out_demo_dir=out_demo_dir, progress_cb=progress_cb, cancel=cancel)


def build_offset_map(orig_path, reduced_path):
    """Map every original RWAV offset to its offset in a reduced copy.

    The reduce preserves group/RWAV structure (same counts), only sizes change,
    so matching by position gives ``{orig_abs_offset: reduced_abs_offset}``.
    """
    import brsar_edit as be
    ro = be.BrsarReader(orig_path)
    rr = be.BrsarReader(reduced_path)
    mapping = {}
    with open(orig_path, "rb") as fo, open(reduced_path, "rb") as fr:
        for g_o, g_r in zip(ro.iter_groups(), rr.iter_groups()):
            refs_o = ro.rwar_rwavs(g_o, fo)
            refs_r = rr.rwar_rwavs(g_r, fr)
            for a, b in zip(refs_o, refs_r):
                mapping[a.abs_offset] = b.abs_offset
    return mapping


def patch_reduced_hd(project_dir, orig_wzsound, reduced_wzsound, orig_demo_dir,
                     reduced_demo_dir, out_wzsound, out_demo_dir=None,
                     progress_cb=None, cancel=None):
    """Patch the size-reduced HD files.

    Their sounds sit at different offsets than the HD data table says, so every
    target offset is translated (original -> reduced, by position) first.
    """
    wz_offsets = build_offset_map(orig_wzsound, reduced_wzsound) \
        if os.path.isfile(orig_wzsound) and os.path.isfile(reduced_wzsound) else {}
    demo_maps = {}

    def demo_offsets(name):
        if name not in demo_maps:
            original = os.path.join(orig_demo_dir, name + ".brsar") if orig_demo_dir else None
            reduced = os.path.join(reduced_demo_dir, name + ".brsar") if reduced_demo_dir else None
            both = original and reduced and os.path.isfile(original) and os.path.isfile(reduced)
            demo_maps[name] = build_offset_map(original, reduced) if both else {}
        return demo_maps[name]

    return _patch_by_rebuild("HD", project_dir, reduced_wzsound, reduced_demo_dir, out_wzsound,
                             out_demo_dir=out_demo_dir, wz_offsets=wz_offsets,
                             demo_offsets=demo_offsets, progress_cb=progress_cb, cancel=cancel)
