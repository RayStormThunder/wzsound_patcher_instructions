"""Build the sound tables in ``Data/``.

One table per game file (``Data/WZSound_sounds.py`` and
``Data/demo/<Demo>_sounds.py``).  Every entry describes one sound in all three
forms the program works with::

    0: {
        "sound_name"           : 'BGM_BOSS_A_CHANCE',
        "format"               : 'rwsd',
        "rwsd_index_sd"        : 328,
        "rwsd_index_hd"        : 329,
        "wzprogram_index"      : 0,
        "rwav_audio_number_sd" : 0,
        "rwav_audio_number_hd" : 0,
        "rwav_offset_sd"       : '0x18A7C0',
        "rwav_offset_hd"       : '0x18AA80',
        "rwav_offset_hd_small" : '0x18AA80',
        "rwav_size_sd"         : 475008,
        "rwav_size_hd"         : 1661664,
        "rwav_size_hd_small"   : 475008,
        "rwav_hash_sd"         : '4dbabf3ee221b9fd',
        "rwav_hash_hd"         : '9174adf5e23b5efd',
        "rwav_hash_hd_small"   : '61644526469613b8',
        "duplicates"           : [4444, 4445, 4572, 29838, 29956, 37195, 37279],
    },

* A version's fields are ``None`` when the entry does not exist in it.  An HD
  entry that is only an extra reference to a sound SD also has (the fill
  entries of HD's added RWSD file) carries that sound's SD number, offset, size
  and hash, with ``rwsd_index_sd`` left ``None``.
* ``hd_small`` is the HD file after this program's PCM -> ADPCM reduction, so
  those values depend on the encoder in ``rwav_converter.py`` and must be
  rebuilt whenever its output changes.  The HD audio numbers apply to it too.
* ``duplicates`` lists the other ids holding byte-identical audio.

Usage::

    # one-time: merge the per-version tables written by brsar_reader.py
    python build_sound_tables.py --legacy-sd DataSD --legacy-hd DataHD \
        --hd-wzsound <HD WZSound.brsar> --hd-demo <HD demo folder>

    # later: refresh only the hd_small values of the existing tables
    python build_sound_tables.py --hd-wzsound <HD WZSound.brsar> --hd-demo <HD demo folder>
"""

import argparse
import os
import shutil
import sys
import tempfile
import time

import brsar_edit
import wav_project as wp
import wzsound_data as wd

FIELDS = (
    "sound_name", "format", "rwsd_index_sd", "rwsd_index_hd", "wzprogram_index",
    "rwav_audio_number_sd", "rwav_audio_number_hd",
    "rwav_offset_sd", "rwav_offset_hd", "rwav_offset_hd_small",
    "rwav_size_sd", "rwav_size_hd", "rwav_size_hd_small",
    "rwav_hash_sd", "rwav_hash_hd", "rwav_hash_hd_small",
    "duplicates",
)
SOUND_FIELDS = ("rwav_audio_number", "rwav_offset", "rwav_size", "rwav_hash")

# WZSound HD adds one RWSD file and four sounds that SD does not have.  The
# audio numbers were found by aligning the decoded SD and HD audio.
WZSOUND_HD_INSERTED_RWSD = (327,)
WZSOUND_HD_INSERTED_AUDIO = {13: (158, 159), 25: (159, 160)}


def _without_inserted(number, inserted):
    """Number of an HD item in SD numbering, or ``None`` if HD inserted it."""
    if number is None:
        return -1
    if number in inserted:
        return None
    return number - sum(1 for value in inserted if value < number)


def merge_legacy(sd, hd, inserted_audio=None, inserted_rwsd=()):
    """Merge per-version tables (``brsar_reader.py`` layout) into one table
    keyed by the HD ids, which keep both versions in file order."""
    inserted_audio = inserted_audio or {}

    def identity(entry, audio, rwsd):
        return (entry["wzprogram_index"], audio, entry["format"], rwsd, entry["sound_name"] or "")

    sd_ids = {}
    for sid, entry in sd.items():
        key = identity(entry, entry["rwav_audio_number"],
                       -1 if entry["rwsd_index"] is None else entry["rwsd_index"])
        if key in sd_ids:
            raise ValueError(f"SD entries {sd_ids[key]} and {sid} are indistinguishable")
        sd_ids[key] = sid

    table = {}
    paired = set()
    for hid, entry in hd.items():
        audio = _without_inserted(entry["rwav_audio_number"],
                                  inserted_audio.get(entry["wzprogram_index"], ()))
        rwsd = _without_inserted(entry["rwsd_index"], inserted_rwsd)
        sid = None if audio is None or rwsd is None else sd_ids.get(identity(entry, audio, rwsd))
        match = sd.get(sid) or {}
        if sid is not None:
            paired.add(sid)
        table[hid] = {
            "sound_name": entry["sound_name"],
            "format": entry["format"],
            "rwsd_index_sd": match.get("rwsd_index"),
            "rwsd_index_hd": entry["rwsd_index"],
            "wzprogram_index": entry["wzprogram_index"],
            "rwav_audio_number_sd": match.get("rwav_audio_number"),
            "rwav_audio_number_hd": entry["rwav_audio_number"],
            "rwav_offset_sd": match.get("rwav_offset"),
            "rwav_offset_hd": entry["rwav_offset"],
            "rwav_offset_hd_small": None,
            "rwav_size_sd": match.get("rwav_size"),
            "rwav_size_hd": entry["rwav_size"],
            "rwav_size_hd_small": None,
            "rwav_hash_sd": match.get("rwav_data_hash"),
            "rwav_hash_hd": entry["rwav_data_hash"],
            "rwav_hash_hd_small": None,
            "duplicates": list(entry["rwav_hash_matches"]),
        }

    if len(paired) != len(sd):
        raise ValueError(f"{len(sd) - len(paired)} SD entries have no HD counterpart")

    # An HD-only entry pointing at a sound SD also has takes that sound's values.
    by_hd_offset = {}
    for entry in table.values():
        if entry["rwav_offset_sd"] is not None:
            by_hd_offset.setdefault(entry["rwav_offset_hd"], entry)
    for entry in table.values():
        if entry["rwav_offset_sd"] is None:
            same_sound = by_hd_offset.get(entry["rwav_offset_hd"])
            if same_sound:
                for name in SOUND_FIELDS:
                    entry[f"{name}_sd"] = same_sound[f"{name}_sd"]
    return table


def reduced_sounds(original_path, reduced_path):
    """``{original offset: (offset, size, hash)}`` of every sound in the reduced
    copy; the reduce keeps the sounds in the same structural order."""
    original = brsar_edit.BrsarReader(original_path).all_rwavs()
    reduced = brsar_edit.BrsarReader(reduced_path).all_rwavs()
    if len(original) != len(reduced):
        raise ValueError(f"{reduced_path}: {len(reduced)} sounds, expected {len(original)}")
    result = {}
    with open(reduced_path, "rb") as handle:
        for before, after in zip(original, reduced):
            handle.seek(after.abs_offset)
            result[before.abs_offset] = (
                after.abs_offset, after.size, wd.rwav_data_hash(handle.read(after.size)))
    return result


def fill_hd_small(table, original_path, work_dir, cache, label):
    """Reduce ``original_path`` with the current encoder and record where each
    sound ends up."""
    reduced_path = os.path.join(work_dir, "reduced.brsar")
    last = [0.0]

    def progress(done, total, phase):
        if time.time() - last[0] >= 20:
            last[0] = time.time()
            print(f"    {label}: {phase} {done}/{total}", flush=True)

    wp.build_reduced_brsar(original_path, reduced_path, progress_cb=progress, cache=cache)
    sounds = reduced_sounds(original_path, reduced_path)
    os.remove(reduced_path)
    for sid, entry in table.items():
        offset = int(entry["rwav_offset_hd"], 16)
        if offset not in sounds:
            raise ValueError(f"{label}: entry {sid} at {entry['rwav_offset_hd']} is not a sound in the file")
        small_offset, small_size, small_hash = sounds[offset]
        entry["rwav_offset_hd_small"] = f"0x{small_offset:X}"
        entry["rwav_size_hd_small"] = small_size
        entry["rwav_hash_hd_small"] = small_hash


def validate(table, label):
    """Check the invariants the program relies on."""
    for version in ("sd", "hd", "hd_small"):
        fields = [f"rwav_offset_{version}", f"rwav_size_{version}", f"rwav_hash_{version}"]
        by_hash = {}
        for sid, entry in table.items():
            values = [entry[name] for name in fields]
            if any(v is None for v in values) != all(v is None for v in values):
                raise ValueError(f"{label}: entry {sid} is half-filled for {version}")
            if values[2] is not None:
                by_hash.setdefault(values[2], set()).add(sid)
        exact = version != "hd_small"   # different audio may encode to the same bytes
        for same in by_hash.values():
            for sid in same:
                listed = {other for other in table[sid]["duplicates"]
                          if table[other][fields[2]] is not None}
                if not listed <= same - {sid} or (exact and listed != same - {sid}):
                    raise ValueError(f"{label}: duplicates of entry {sid} disagree with its {version} hash")
    for sid, entry in table.items():
        if entry["rwav_offset_sd"] is not None and entry["rwav_audio_number_sd"] is None:
            raise ValueError(f"{label}: entry {sid} is in SD but has no SD audio number")
        if entry["rwav_offset_hd"] is None or entry["rwav_audio_number_hd"] is None:
            raise ValueError(f"{label}: entry {sid} is missing from HD")


def write_table(path, table):
    width = max(len(name) for name in FIELDS) + 3
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# Auto-generated by build_sound_tables.py\n")
        handle.write("SOUNDS = {\n")
        for sid in sorted(table):
            entry = table[sid]
            handle.write(f"\t{sid}: {{\n")
            for name in FIELDS:
                quoted = f'"{name}"'
                handle.write(f"\t\t{quoted:<{width}}: {entry[name]!r},\n")
            handle.write("\t},\n")
        handle.write("}\n")


def _table_names(folder):
    demo = os.path.join(folder, "demo")
    names = [None]
    if os.path.isdir(demo):
        names += sorted(f[:-len("_sounds.py")] for f in os.listdir(demo) if f.endswith("_sounds.py"))
    return names


def _table_path(folder, name):
    if name is None:
        return os.path.join(folder, "WZSound_sounds.py")
    return os.path.join(folder, "demo", f"{name}_sounds.py")


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Build the sound tables in Data/.")
    parser.add_argument("--legacy-sd", help="folder of SD tables written by brsar_reader.py")
    parser.add_argument("--legacy-hd", help="folder of HD tables written by brsar_reader.py")
    parser.add_argument("--hd-wzsound", help="unmodified HD WZSound.brsar (fills its hd_small values)")
    parser.add_argument("--hd-demo", help="folder of unmodified HD demo .brsar files (fills their hd_small values)")
    parser.add_argument("--out", default=os.path.join(here, wd.DATA_FOLDER), help="output folder (default: Data)")
    args = parser.parse_args(argv)

    if bool(args.legacy_sd) != bool(args.legacy_hd):
        parser.error("--legacy-sd and --legacy-hd must be given together")

    started = time.time()
    tables = {}
    if args.legacy_sd:
        for name in _table_names(args.legacy_hd):
            sd = wd.read_sound_file(_table_path(args.legacy_sd, name))
            hd = wd.read_sound_file(_table_path(args.legacy_hd, name))
            if name is None:
                tables[name] = merge_legacy(sd, hd, WZSOUND_HD_INSERTED_AUDIO, WZSOUND_HD_INSERTED_RWSD)
            else:
                tables[name] = merge_legacy(sd, hd)
        print(f"merged {len(tables)} tables from the per-version files", flush=True)
    else:
        for name in _table_names(args.out):
            tables[name] = wd.read_sound_file(_table_path(args.out, name))
        if not tables.get(None):
            parser.error(f"no existing tables in {args.out}; pass --legacy-sd/--legacy-hd")
        print(f"loaded {len(tables)} existing tables from {args.out}", flush=True)

    work_dir = tempfile.mkdtemp(prefix="wz_tables_")
    try:
        cache = {}
        if args.hd_wzsound:
            print("reducing HD WZSound (several minutes)...", flush=True)
            fill_hd_small(tables[None], args.hd_wzsound, work_dir, cache, "WZSound")
        if args.hd_demo:
            for name in sorted(n for n in tables if n is not None):
                source = os.path.join(args.hd_demo, f"{name}.brsar")
                if not tables[name]:
                    continue
                if not os.path.isfile(source):
                    raise FileNotFoundError(source)
                fill_hd_small(tables[name], source, work_dir, cache, name)
            print("reduced the HD demo files", flush=True)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    for name, table in tables.items():
        validate(table, name or "WZSound")
        write_table(_table_path(args.out, name), table)

    wz = tables[None]
    print(f"wrote {len(tables)} tables to {args.out} in {time.time() - started:.0f}s: "
          f"WZSound has {len(wz)} entries, "
          f"{sum(1 for e in wz.values() if e['rwav_offset_sd'] is not None)} in SD, "
          f"{sum(1 for e in wz.values() if e['rwav_hash_hd_small'] is not None)} with hd_small values")
    return 0


if __name__ == "__main__":
    sys.exit(main())
