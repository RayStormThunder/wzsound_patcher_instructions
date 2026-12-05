"""WAV-based project model.

Replaces the old BRWSD / UnmodifiedRwavs workflow:

* ``build_original_wavs`` decodes every selected sound to a 16-bit PCM ``.wav``
  (``OriginalWavs/``) and writes the stable-key manifest.
* The user replaces individual sounds by dropping ``.wav`` files into
  ``ModifiedWavs/`` (same filename).
* ``patch_from_wavs`` re-encodes each modified ``.wav`` to DSP-ADPCM RWAV and
  writes it at the sound's byte offset(s) (SD or HD), skipping anything that no
  longer fits the original slot.

Naming matches the old scheme but with a ``.wav`` extension, e.g.
``Audio_0005_0001.wav`` or ``Demo03_02_00_0007.wav``.
"""

import json
import math
import os
import shutil

import rwav_converter
import wzsound_data as wd

ORIGINAL_DIR = "OriginalWavs"
MODIFIED_DIR = "ModifiedWavs"
MODIFIED_RWAV_DIR = "ModifiedRwavs"
MODIFIED_MANIFEST = "_modified_manifest.json"
INDEX_DIR = "Indexes"
INDEX_HD_SUBDIR = "Index_HD"
DEMO_DIR = "Demo"
PROGRAMDATA_DIR = "ProgramData"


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


def instructions_filename(version: str) -> str:
    return f"patch_instructions_{version}.txt"


def stem_of(filename: str) -> str:
    return os.path.splitext(filename)[0]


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

    For HD the four amiibo-era sounds that only exist in HD are routed to
    ``hd_only_folder`` (``Indexes/Index_HD``) keeping their raw HD audio number,
    while every shared sound is renumbered to its SD-equivalent audio number (so
    HD extraction matches SD).  SD extraction does no remapping.

    * Pass ``common_folder=None`` to only (re)build the HD-only folder.

    Byte-perfect duplicates are written only once.  Returns the count written.
    """
    try:
        with open(wzsound_path, "rb") as handle:
            data = handle.read()
    except OSError:
        return 0

    table = wd.load_wzsound_table(version)
    is_hd = version == "HD"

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
        audio = entry.get("rwav_audio_number")

        # Decide destination + the audio number to name the file with.
        out_audio = audio
        is_hd_only = False
        if is_hd and wz is not None and audio is not None:
            sd_audio = wd.hd_audio_to_sd(wz, audio)
            if sd_audio is None:
                is_hd_only = True          # HD-exclusive -> keep raw HD number
            else:
                out_audio = sd_audio       # renumber shared sound to match SD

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

        content = wd._content_hash(payload)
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


def build_demo_wavs(version, demo_dir, out_demo_root, progress_cb=None, cancel=None):
    """Decode every sound from the uploaded demo (cutscene) ``.brsar`` files.

    Each ``DemoXX_YY.brsar`` becomes a subfolder ``<out_demo_root>/DemoXX_YY``
    containing ``Audio_{index:04d}.wav`` for every sound in that demo.  SD and HD
    demos share the same layout (only byte sizes differ), so this works for
    either version.  Returns the number of WAVs written.
    """
    if not os.path.isdir(demo_dir):
        return 0

    brsar_files = sorted(
        f for f in os.listdir(demo_dir) if f.lower().endswith(".brsar")
    )
    os.makedirs(out_demo_root, exist_ok=True)

    written = 0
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
        os.makedirs(out_folder, exist_ok=True)

        for sid, entry in table.items():
            size = int(entry.get("rwav_size") or 0)
            offset = wd.offset_of(entry)
            if size <= 0 or offset < 0 or offset + size > len(data):
                continue
            payload = data[offset:offset + size]
            if payload[:4] != wd.RWAV_MAGIC:
                continue
            try:
                with open(os.path.join(out_folder, f"Audio_{int(sid):04d}.wav"), "wb") as out:
                    out.write(rwav_converter.rwav_to_wav_bytes(payload))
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


def plan_reduced_hd(working_directory):
    """Decide what still needs reducing.

    Returns ``(do_wzsound, demo_files, total_sounds)`` where ``demo_files`` is a
    list of demo ``.brsar`` names lacking a reduced copy and ``total_sounds`` is
    the RWAV count across everything that will be processed (for the progress
    bar).  WZSound is skipped when its reduced copy already exists, so adding
    cutscene files later only reduces the demos.
    """
    hd_wzsound = wzsound_source_path(working_directory, "HD")
    out_wzsound = reduced_hd_wzsound_path(working_directory)
    hd_demo = demo_source_dir(working_directory, "HD")
    out_demo = reduced_hd_demo_dir(working_directory)

    do_wz = os.path.isfile(hd_wzsound) and not os.path.isfile(out_wzsound)

    demo_files = []
    if os.path.isdir(hd_demo):
        for name in sorted(os.listdir(hd_demo)):
            if name.lower().endswith(".brsar") and not os.path.isfile(os.path.join(out_demo, name)):
                demo_files.append(name)

    total = 0
    if do_wz:
        total += count_rwav_refs(hd_wzsound)
    for name in demo_files:
        total += count_rwav_refs(os.path.join(hd_demo, name))
    return do_wz, demo_files, total


def build_reduced_brsar(src_path, out_path, progress_cb=None, cancel=None):
    """Re-encode every RWAV in a BRSAR from PCM to ADPCM, shrinking the file.

    No sound content is changed beyond the lossy PCM->ADPCM re-encode; the result
    is a smaller but functionally identical archive.  Uses the variable-size
    rebuild so the smaller sounds stay correctly aligned.

    ``progress_cb(done_sounds, total_sounds, phase)`` reports per-sound progress
    during the encode pass (``phase="Encoding"``) and holds at the total during
    the rebuild (``phase="Rebuilding"``).  Returns the number of sounds."""
    import hashlib
    import brsar_edit as be

    r = be.BrsarReader(src_path)
    refs = []
    with open(src_path, "rb") as handle:
        for g in r.iter_groups():
            refs.extend(r.rwar_rwavs(g, handle))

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

    def file_cb(done, _file_total, phase):
        if progress_cb:
            progress_cb(min(base[0] + done, total), total, phase)

    if do_wz:
        hd_wzsound = wzsound_source_path(working_directory, "HD")
        out_wzsound = reduced_hd_wzsound_path(working_directory)
        os.makedirs(os.path.dirname(out_wzsound), exist_ok=True)
        n = build_reduced_brsar(hd_wzsound, out_wzsound, progress_cb=file_cb, cancel=cancel)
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
                n = build_reduced_brsar(src, dst, progress_cb=file_cb, cancel=cancel)
            except Exception:
                # A demo whose structure we can't reduce is copied as-is.
                shutil.copyfile(src, dst)
                n = count_rwav_refs(src)
            base[0] += n
            done_demos += 1

    return (do_wz, done_demos)


def _wav_filename(key: dict) -> str:
    base = wd._make_filename(key, key.get("kind") == "demo")
    return os.path.splitext(base)[0] + ".wav"


def build_original_wavs(version, instructions, wzsound_path, demo_dir, output_folder,
                        progress_cb=None, cancel=None, wz_locations=None):
    """Decode every selected sound to a WAV in ``output_folder`` and write the
    manifest.  Returns the manifest dict (filename -> [stable keys]).

    ``wz_locations`` (from ``wd.locate_sounds``) gives the real position of each
    WZSound sound when ``wzsound_path`` is a rebuilt file whose data has shifted.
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

    selections = list(wd._iter_selections(instructions, version))
    total = len(selections) or 1

    for index, (key, _sid, entry, demo_name) in enumerate(selections):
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
        if wz_locations and not demo_name:
            offset, size = wz_locations.get(offset, (offset, size))
        if size <= 0 or offset < 0 or offset + size > len(source):
            continue

        payload = source[offset:offset + size]
        if payload[:4] != wd.RWAV_MAGIC:
            continue

        content_hash = wd._content_hash(payload)
        dedup_key = (demo_name or "", content_hash)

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

    import json
    with open(os.path.join(output_folder, wd.MANIFEST_NAME), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    return manifest


def original_slot_size(version, keys) -> int:
    """Largest original RWAV byte size among the keys' resolved ids."""
    best = 0
    for key in keys:
        for _sid, entry in wd.resolve_key_ids(version, key):
            best = max(best, int(entry.get("rwav_size") or 0))
    return best


def sound_display_name(version, keys) -> str:
    """Human label for a row, built from the representative stable key."""
    if not keys:
        return "Unknown"
    key = keys[0]
    if key.get("kind") == "demo":
        base = f"{key.get('demo_name')}  /  rwsd {key.get('rank')}  /  audio {key.get('rwav_audio_number')}"
    else:
        base = f"Index {key.get('wzprogram_index')}  /  audio {key.get('rwav_audio_number')}"
    name = None
    for _sid, entry in wd.resolve_key_ids(version, key):
        if entry.get("sound_name"):
            name = entry["sound_name"]
            break
    return f"{base}  —  {name}" if name else base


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
            "display_name": sound_display_name(version, keys),
            "compact_name": sound_compact_name(version, keys),
            "original_size": original_slot_size(version, keys),
        })
    return result


def filenames_for_instructions(version, instructions, manifest):
    """Ordered, de-duplicated list of manifest filenames selected by a single
    instruction set (used to group the UI list by instruction file)."""
    sig_to_file = {}
    for filename, keys in manifest.items():
        for key in keys:
            sig_to_file[wd._key_signature(key)] = filename

    result = []
    seen = set()
    for key, _sid, _entry, _demo in wd._iter_selections(instructions, version):
        filename = sig_to_file.get(wd._key_signature(key))
        if filename and filename not in seen:
            seen.add(filename)
            result.append(filename)
    return result


def encoded_rwav_size(wav_path: str) -> int:
    """Size (bytes) of the ADPCM RWAV the given WAV would encode to."""
    with open(wav_path, "rb") as handle:
        return len(rwav_converter.wav_bytes_to_rwav(handle.read()))


def _seed_entry(version, key):
    """The table entry whose identity matches ``key`` (not a hash-match copy)."""
    if key.get("kind") == "demo":
        rwsd = wd.demo_rank_to_rwsd(version, key.get("demo_name"), key.get("rank"))
        if rwsd is None:
            return None
        seeds = wd._demo_index(version, key.get("demo_name")).get(
            (rwsd, key.get("rwav_audio_number")), [])
    else:
        seeds = wd._wz_index(version).get(
            (key.get("wzprogram_index"), key.get("rwav_audio_number")), [])
    return seeds[0][1] if seeds else None


def build_modified_wavs(version, manifest, source_path, demo_dir, out_folder,
                        progress_cb=None, cancel=None):
    """For each manifest sound, decode the matching bytes from ``source_path``
    (an already-modified WZSound) into ``out_folder`` with the same filenames."""
    os.makedirs(out_folder, exist_ok=True)
    for name in os.listdir(out_folder):
        if name.lower().endswith(".wav"):
            try:
                os.remove(os.path.join(out_folder, name))
            except OSError:
                pass

    cache = wd._FileCache()
    wz_bytes = cache.read(source_path) if source_path else None

    files = sorted(manifest.keys())
    total = len(files) or 1
    for index, filename in enumerate(files):
        if cancel and cancel.get("cancelled"):
            break
        keys = manifest[filename]
        if not keys:
            continue
        key = keys[0]
        entry = _seed_entry(version, key)
        if entry is None:
            continue

        if key.get("kind") == "demo":
            source = cache.read(os.path.join(demo_dir, f"{key.get('demo_name')}.brsar")) if demo_dir else None
        else:
            source = wz_bytes
        if source is None:
            continue

        offset = wd.offset_of(entry)
        size = int(entry.get("rwav_size") or 0)
        if size <= 0 or offset < 0 or offset + size > len(source):
            continue
        payload = source[offset:offset + size]
        if payload[:4] != wd.RWAV_MAGIC:
            continue
        try:
            wav_bytes = rwav_converter.rwav_to_wav_bytes(payload)
        except Exception:
            continue
        with open(os.path.join(out_folder, filename), "wb") as handle:
            handle.write(wav_bytes)

        if progress_cb:
            progress_cb(index + 1, total, filename)


def patch_from_wavs(version, modified_folder, manifest, wzsound_path, demo_dir,
                    out_wzsound, out_demo_dir=None, progress_cb=None, cancel=None):
    """Encode each modified WAV to ADPCM RWAV and patch it into ``version``."""
    return wd.patch_version(
        version,
        modified_folder,
        manifest,
        wzsound_path,
        demo_dir,
        out_wzsound,
        out_demo_dir=out_demo_dir,
        progress_cb=progress_cb,
        cancel=cancel,
    )


# A re-encode of the same audio scores well above this against the original
# (lowest measured: 16 dB); a replaced sound scores around 0 dB or differs in length.
SAME_AUDIO_MIN_SNR_DB = 12.0


def make_same_audio_check(import_version, reference_version, reference_path):
    """Build the ``same_audio(entry, payload)`` test for ``wd.diff_changed_keys_by_hash``.

    True when ``payload`` decodes to the same audio as the unmodified sound in
    ``reference_path`` (an original WZSound, which may be the other version).
    """
    np = rwav_converter._np

    def reference_entry(entry):
        wz, audio = entry.get("wzprogram_index"), entry.get("rwav_audio_number")
        if wz is None or audio is None:
            return None
        if import_version != reference_version:
            audio = wd.hd_audio_to_sd(wz, audio) if import_version == "HD" else wd.sd_audio_to_hd(wz, audio)
            if audio is None:
                return None
        seeds = wd._wz_index(reference_version).get((wz, audio), [])
        return seeds[0][1] if seeds else None

    def same_audio(entry, payload):
        ref = reference_entry(entry)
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


def build_converted_project(import_version, original_version, instructions,
                            imported_path, imported_demo_dir,
                            unmodified_path, unmodified_demo_dir,
                            original_dir, modified_dir,
                            progress_cb=None, cancel=None):
    """Build a project from an already-modified WZSound.

    * ``ModifiedWavs`` + the manifest come from the imported (modified) file, so
      only the changed sounds land there.
    * ``OriginalWavs`` is re-extracted from an unmodified file the user has
      (``original_version`` may differ from the imported version; the stable
      keys are cross-version).

    Returns the manifest dict.
    """
    import json

    # Modified WAVs + manifest from the imported file (deduped by edited audio).
    manifest = build_original_wavs(import_version, instructions, imported_path,
                                   imported_demo_dir, modified_dir,
                                   progress_cb=progress_cb, cancel=cancel,
                                   wz_locations=wd.locate_sounds(import_version, imported_path))

    # Original WAVs from the unmodified file (any version the user actually has).
    build_modified_wavs(original_version, manifest, unmodified_path,
                        unmodified_demo_dir, original_dir,
                        progress_cb=progress_cb, cancel=cancel)

    # Patching reads the manifest from OriginalWavs, so store it there too.
    os.makedirs(original_dir, exist_ok=True)
    with open(os.path.join(original_dir, wd.MANIFEST_NAME), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    # Pre-encode the imported edits (that fit SD) into ModifiedRwavs + instructions.
    project_dir = os.path.dirname(original_dir)
    encode_fitting_modified(project_dir, progress_cb=progress_cb, cancel=cancel)

    return manifest


# --------------------------------------------------------------------------- #
# ModifiedRwavs: pre-encoded ADPCM + per-version patch-instruction files       #
# --------------------------------------------------------------------------- #

def _align32(value: int) -> int:
    return (value + 31) // 32 * 32


def estimate_adpcm_rwav_size(num_samples: int, channels: int) -> int:
    """Byte size of the ADPCM RWAV built for ``num_samples`` x ``channels``.

    Matches the layout produced by ``rwav_converter.build_rwav``.
    """
    info_content = 0x1C + 4 * channels + 0x1C * channels + 0x30 * channels
    data_off = _align32(0x20 + 8 + info_content)
    frames = (num_samples + 13) // 14 if num_samples > 0 else 0
    data_content = channels * frames * 8
    data_length = _align32(8 + data_content)
    return data_off + data_length


def max_samples_for_size(target_size: int, channels: int) -> int:
    """Largest sample count whose ADPCM RWAV fits within ``target_size``."""
    if channels <= 0 or target_size <= 0:
        return 0
    lo, hi = 0, 1
    while estimate_adpcm_rwav_size(hi, channels) <= target_size and hi < 10 ** 8:
        hi *= 2
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if estimate_adpcm_rwav_size(mid, channels) <= target_size:
            lo = mid
        else:
            hi = mid - 1
    return lo


def sd_slot_size(keys) -> int:
    """Original slot size in SD (the version the size check always uses)."""
    return original_slot_size("SD", keys)


def _resolve_targets(version, keys):
    """Return ``[(target, offset, size)]`` for every id (and hash-match) of the
    keys.  ``target`` is ``None`` for WZSound, else the demo file name."""
    seen = {}
    for key in keys:
        target = key.get("demo_name") if key.get("kind") == "demo" else None
        for _sid, entry in wd.resolve_key_ids(version, key):
            offset = wd.offset_of(entry)
            seen[(target, offset)] = (target, offset, int(entry.get("rwav_size") or 0))
    return [seen[k] for k in sorted(seen, key=lambda t: (t[0] or "", t[1]))]


def _modified_rwav_dir(project_dir):
    return os.path.join(project_dir, MODIFIED_RWAV_DIR)


def load_modified_manifest(project_dir):
    path = os.path.join(_modified_rwav_dir(project_dir), MODIFIED_MANIFEST)
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    return {}


def save_modified_manifest(project_dir, data):
    folder = _modified_rwav_dir(project_dir)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, MODIFIED_MANIFEST), "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)


def save_modified_rwav(project_dir, stem, keys, rwav_bytes):
    """Store a pre-encoded ADPCM rwav + remember its stable keys, then refresh
    the instruction files."""
    _put_modified_rwav(project_dir, stem, rwav_bytes)
    manifest = load_modified_manifest(project_dir)
    manifest[stem] = keys
    save_modified_manifest(project_dir, manifest)
    write_patch_instructions(project_dir)


def _put_modified_rwav(project_dir, stem, rwav_bytes):
    folder = _modified_rwav_dir(project_dir)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, stem + ".rwav"), "wb") as handle:
        handle.write(rwav_bytes)


def encode_fitting_modified(project_dir, progress_cb=None, cancel=None):
    """Pre-encode every ``ModifiedWavs`` sound into ``ModifiedRwavs`` (used after
    converting a project).  Any size is kept -- the patch rebuilds the WZSound to
    fit, so oversize sounds no longer need trimming."""
    modified_dir = os.path.join(project_dir, MODIFIED_DIR)
    original = wd.load_manifest(os.path.join(project_dir, ORIGINAL_DIR))
    manifest = load_modified_manifest(project_dir)

    files = [f for f in os.listdir(modified_dir) if f.lower().endswith(".wav")] \
        if os.path.isdir(modified_dir) else []
    total = len(files) or 1
    for index, filename in enumerate(sorted(files)):
        if cancel and cancel.get("cancelled"):
            break
        keys = original.get(filename)
        if not keys:
            continue
        try:
            with open(os.path.join(modified_dir, filename), "rb") as handle:
                rwav = rwav_converter.wav_bytes_to_rwav(handle.read())
        except Exception:
            continue
        _put_modified_rwav(project_dir, stem_of(filename), rwav)
        manifest[stem_of(filename)] = keys
        if progress_cb:
            progress_cb(index + 1, total, stem_of(filename))

    save_modified_manifest(project_dir, manifest)
    write_patch_instructions(project_dir)


def active_stems(project_dir):
    """Stems that are part of the project's currently-selected sounds."""
    original = wd.load_manifest(os.path.join(project_dir, ORIGINAL_DIR))
    return {stem_of(name) for name in original}


def write_patch_instructions(project_dir):
    """(Re)generate ``patch_instructions_SD.txt`` and ``patch_instructions_HD.txt``.

    Each replaced sound lists its target byte locations; it is marked
    ``disabled`` (data kept, not patched) when it is no longer part of the
    project's selected sounds, and ``enabled`` again once it is re-added.
    """
    folder = _modified_rwav_dir(project_dir)
    manifest = load_modified_manifest(project_dir)
    if not os.path.isdir(folder) and not manifest:
        return
    os.makedirs(folder, exist_ok=True)
    active = active_stems(project_dir)

    for version in ("SD", "HD"):
        lines = []
        for stem in sorted(manifest):
            keys = manifest[stem]
            has_rwav = os.path.isfile(os.path.join(folder, stem + ".rwav"))
            enabled = has_rwav and stem in active
            lines.append(f"{stem}:{'enabled' if enabled else 'disabled'}")
            for target, offset, _size in _resolve_targets(version, keys):
                if target:
                    lines.append(f"\t{target} 0x{offset:X}")
                else:
                    lines.append(f"\t0x{offset:X}")
        with open(os.path.join(folder, instructions_filename(version)), "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + ("\n" if lines else ""))


def read_patch_instructions(project_dir, version):
    """Parse an instruction file into ``{stem: {"enabled": bool, "locations": [(target, offset)]}}``."""
    path = os.path.join(_modified_rwav_dir(project_dir), instructions_filename(version))
    result = {}
    if not os.path.isfile(path):
        return result
    current = None
    with open(path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if not line.strip():
                continue
            if not line.startswith((" ", "\t")):
                name, _, flag = line.partition(":")
                current = name.strip()
                result[current] = {"enabled": flag.strip() == "enabled", "locations": []}
            elif current is not None:
                parts = line.strip().split()
                if len(parts) == 2:
                    result[current]["locations"].append((parts[0], int(parts[1], 16)))
                elif parts:
                    result[current]["locations"].append((None, int(parts[0], 16)))
    return result


def patch_from_instructions(version, project_dir, wzsound_path, demo_dir,
                            out_wzsound, out_demo_dir=None, progress_cb=None, cancel=None):
    """Patch ``version`` using the pre-encoded ModifiedRwavs + instruction file.

    Only ``enabled`` entries are written.  Offsets/sizes are resolved from the
    modified manifest so each copy is zero-padded to its original slot.
    """
    manifest = load_modified_manifest(project_dir)
    instructions = read_patch_instructions(project_dir, version)
    folder = _modified_rwav_dir(project_dir)

    enabled = [
        stem for stem, info in instructions.items()
        if info.get("enabled") and os.path.isfile(os.path.join(folder, stem + ".rwav"))
    ]

    wz_data = None
    if wzsound_path and os.path.isfile(wzsound_path):
        with open(wzsound_path, "rb") as handle:
            wz_data = bytearray(handle.read())

    demo_data = {}
    demo_changed = set()

    def demo_buffer(name):
        if name not in demo_data:
            path = os.path.join(demo_dir, name + ".brsar") if demo_dir else None
            if path and os.path.isfile(path):
                with open(path, "rb") as handle:
                    demo_data[name] = bytearray(handle.read())
            else:
                demo_data[name] = None
        return demo_data[name]

    summary = {"patched": 0, "locations": 0, "too_big": []}
    total = len(enabled) or 1

    for index, stem in enumerate(sorted(enabled)):
        if cancel and cancel.get("cancelled"):
            break
        with open(os.path.join(folder, stem + ".rwav"), "rb") as handle:
            rwav = handle.read()

        wrote = False
        for target, offset, size in _resolve_targets(version, manifest.get(stem, [])):
            buffer = demo_buffer(target) if target else wz_data
            if buffer is None or offset + size > len(buffer):
                continue
            if len(rwav) > size:
                if stem not in summary["too_big"]:
                    summary["too_big"].append(stem)
                continue
            buffer[offset:offset + len(rwav)] = rwav
            if size > len(rwav):
                buffer[offset + len(rwav):offset + size] = b"\x00" * (size - len(rwav))
            summary["locations"] += 1
            wrote = True
            if target:
                demo_changed.add(target)
        if wrote:
            summary["patched"] += 1
        if progress_cb:
            progress_cb(index + 1, total, stem)

    if wz_data is not None and out_wzsound:
        os.makedirs(os.path.dirname(out_wzsound), exist_ok=True)
        with open(out_wzsound, "wb") as handle:
            handle.write(wz_data)
    if out_demo_dir and demo_changed:
        os.makedirs(out_demo_dir, exist_ok=True)
        for name in sorted(demo_changed):
            buffer = demo_data.get(name)
            if buffer is not None:
                with open(os.path.join(out_demo_dir, name + ".brsar"), "wb") as handle:
                    handle.write(buffer)

    return summary


def _patch_by_rebuild(version, project_dir, wz_source, demo_source_dir, out_wzsound,
                      out_demo_dir=None, wz_offsets=None, demo_offsets=None,
                      progress_cb=None, cancel=None):
    """Apply every enabled replacement by rebuilding the archives, so a sound may
    be any size.  Used for the WZSound and for the demo/cutscene files.

    ``wz_offsets`` / ``demo_offsets(name)`` translate table offsets to positions
    in a source whose data has shifted (the reduced HD files); ``None`` means
    the source is an unmodified file and the table offsets apply as they are.
    """
    import brsar_edit as be

    manifest = load_modified_manifest(project_dir)
    instructions = read_patch_instructions(project_dir, version)
    folder = _modified_rwav_dir(project_dir)
    enabled = [
        stem for stem, info in instructions.items()
        if info.get("enabled") and os.path.isfile(os.path.join(folder, stem + ".rwav"))
    ]

    summary = {"patched": 0, "locations": 0, "missing": 0}
    wz_replacements = {}
    demo_replacements = {}   # demo name -> {offset: rwav}

    for stem in sorted(enabled):
        if cancel and cancel.get("cancelled"):
            break
        with open(os.path.join(folder, stem + ".rwav"), "rb") as handle:
            rwav = handle.read()
        wrote = False
        for target, offset, _size in _resolve_targets(version, manifest.get(stem, [])):
            if target is None:
                real = offset if wz_offsets is None else wz_offsets.get(offset)
                if real is None:
                    continue
                wz_replacements[real] = rwav
            else:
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
                    progress_cb(done, total, "Rebuilding WZSound")
            summary["missing"] += len(be.rebuild_with_replacement(
                wz_source, out_wzsound, wz_replacements, progress_cb=cb, ignore_missing=True))
        else:
            shutil.copyfile(wz_source, out_wzsound)

    if out_demo_dir and demo_source_dir:
        for name, replacements in sorted(demo_replacements.items()):
            source = os.path.join(demo_source_dir, name + ".brsar")
            if not os.path.isfile(source):
                summary["missing"] += len(replacements)
                continue
            os.makedirs(out_demo_dir, exist_ok=True)
            summary["missing"] += len(be.rebuild_with_replacement(
                source, os.path.join(out_demo_dir, name + ".brsar"), replacements, ignore_missing=True))

    summary["locations"] -= summary["missing"]
    return summary


def patch_from_instructions_anysize(version, project_dir, wzsound_path, demo_dir,
                                    out_wzsound, out_demo_dir=None, progress_cb=None, cancel=None):
    """Patch unmodified ``version`` files; replacements may be any size."""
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
