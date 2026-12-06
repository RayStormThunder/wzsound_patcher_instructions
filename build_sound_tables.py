"""Maintain the sound tables in ``Data/``.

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
        "duplicates"           : {'WZSound': [4444, 4445, 4572], 'Demo05_01': [12]},
    },

* A version's fields are ``None`` when the entry does not exist in it.  An HD
  entry that is only an extra reference to a sound SD also has (the fill
  entries of HD's added RWSD file) carries that sound's SD number, offset, size
  and hash, with ``rwsd_index_sd`` left ``None``.
* ``hd_small`` is the HD file after this program's PCM -> ADPCM reduction, so
  those values depend on the encoder in ``rwav_converter.py`` and must be
  rebuilt whenever its output changes.  The HD audio numbers apply to it too.
* ``duplicates`` lists the other entries holding byte-identical audio, by the
  file they are in: ``'WZSound'`` or the name of a cutscene (demo) file.  The
  game keeps many sounds in several places, and about half of the cutscene
  sounds are copies of WZSound sounds.  It is worked out from the hashes
  every time this script runs.
* WZSound HD adds one RWSD file (327) and four sounds SD does not have
  (``wzprogram_index`` 13 audio 158-159 and 25 audio 159-160), which is why the
  RWSD indexes and some audio numbers differ between the versions.

The tables are the only record of the sounds; this script checks them and
refreshes the ``hd_small`` values from the unmodified HD files::

    # check and rewrite the tables
    python build_sound_tables.py

    # after an encoder change: recompute the hd_small values (about 10 minutes)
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


def _label(name):
    return wd.WZSOUND_TABLE if name is None else name


def link_duplicates(tables):
    """Set every entry's ``duplicates``: the other entries, in any of
    ``tables`` (``{None or demo name: table}``), with the same SD or HD hash."""
    group = {}

    def find(ref):
        while group[ref] != ref:
            group[ref] = group[group[ref]]
            ref = group[ref]
        return ref

    order = sorted(tables, key=lambda name: (name is not None, name or ""))     # WZSound first
    for name in order:
        for sid in sorted(tables[name]):
            group[(name, sid)] = (name, sid)
    for field in ("rwav_hash_sd", "rwav_hash_hd"):
        first = {}
        for ref in group:
            value = tables[ref[0]][ref[1]].get(field)
            if value is not None:
                group[find(ref)] = find(first.setdefault(value, ref))

    members = {}
    for ref in group:
        members.setdefault(find(ref), []).append(ref)
    for refs in members.values():
        for ref in refs:
            duplicates = {}
            for name, sid in refs:
                if (name, sid) != ref:
                    duplicates.setdefault(_label(name), []).append(sid)
            tables[ref[0]][ref[1]]["duplicates"] = duplicates


def validate(tables):
    """Check the invariants the program relies on."""
    for version in ("sd", "hd", "hd_small"):
        fields = [f"rwav_offset_{version}", f"rwav_size_{version}", f"rwav_hash_{version}"]
        by_hash = {}
        for name, table in tables.items():
            for sid, entry in table.items():
                values = [entry[field] for field in fields]
                if any(v is None for v in values) != all(v is None for v in values):
                    raise ValueError(f"{_label(name)}: entry {sid} is half-filled for {version}")
                if values[2] is not None:
                    by_hash.setdefault(values[2], set()).add((_label(name), sid))
        by_label = {_label(name): table for name, table in tables.items()}
        exact = version != "hd_small"   # different audio may encode to the same bytes
        for same in by_hash.values():
            for label, sid in same:
                listed = {(other_label, other)
                          for other_label, ids in by_label[label][sid]["duplicates"].items() for other in ids
                          if by_label[other_label][other][fields[2]] is not None}
                others = same - {(label, sid)}
                if not listed <= others or (exact and listed != others):
                    raise ValueError(f"{label}: duplicates of entry {sid} disagree with its {version} hash")
    for name, table in tables.items():
        for sid, entry in table.items():
            if entry["rwav_offset_sd"] is not None and entry["rwav_audio_number_sd"] is None:
                raise ValueError(f"{_label(name)}: entry {sid} is in SD but has no SD audio number")
            if entry["rwav_offset_hd"] is None or entry["rwav_audio_number_hd"] is None:
                raise ValueError(f"{_label(name)}: entry {sid} is missing from HD")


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
    parser = argparse.ArgumentParser(description="Check the sound tables in Data/ and refresh their hd_small values.")
    parser.add_argument("--hd-wzsound", help="unmodified HD WZSound.brsar (fills its hd_small values)")
    parser.add_argument("--hd-demo", help="folder of unmodified HD demo .brsar files (fills their hd_small values)")
    parser.add_argument("--data", default=os.path.join(here, wd.DATA_FOLDER), help="tables folder (default: Data)")
    args = parser.parse_args(argv)

    started = time.time()
    tables = {name: wd.read_sound_file(_table_path(args.data, name)) for name in _table_names(args.data)}
    if not tables.get(None):
        parser.error(f"no sound tables in {args.data}")
    print(f"loaded {len(tables)} tables from {args.data}", flush=True)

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

    link_duplicates(tables)
    validate(tables)
    for name, table in tables.items():
        write_table(_table_path(args.data, name), table)

    wz = tables[None]
    print(f"wrote {len(tables)} tables to {args.data} in {time.time() - started:.0f}s: "
          f"WZSound has {len(wz)} entries, "
          f"{sum(1 for e in wz.values() if e['rwav_offset_sd'] is not None)} in SD, "
          f"{sum(1 for e in wz.values() if e['rwav_hash_hd_small'] is not None)} with hd_small values")
    return 0


if __name__ == "__main__":
    sys.exit(main())
