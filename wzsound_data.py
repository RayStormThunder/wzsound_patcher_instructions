"""Data-driven sound lookup/extraction/patching for WZSound.

Instead of searching the .brsar files for RWAV data, this module uses the
pre-computed sound tables in ``Data`` (written by ``build_sound_tables.py``).
One table describes a file in every version of the game: each entry holds the
SD, HD and size-reduced HD (``hd_small``) offset, size and hash of one sound,
so the entry id is the cross-version identity of that sound.

Key conventions
---------------
* Instruction key ``Index_NNNN`` selects every sound whose ``wzprogram_index``
  equals ``NNN``.  The range values filter the sound's audio number.
* Instruction key ``DemoXX_YY_ZZZZ`` selects sounds from the demo table
  ``DemoXX_YY``.  ``ZZZZ`` is the 0-based rank of the demo's ``rwsd_index``
  sub-tables ordered ascending (which matches their physical order in the
  file).  The range values filter the sound's audio number.
* Audio numbers in instructions, project manifests and file names are the SD
  numbers.  WZSound HD inserts four sounds mid-archive, which shifts its own
  numbers (``rwav_audio_number_hd``).  A sound that only exists in HD keeps its
  HD number when that number is unused in SD (the extra cutscene bank sounds)
  and otherwise cannot be selected (the four inserted WZSound sounds).
* ``duplicates`` lists every other entry whose audio bytes are identical, by
  file (``{'WZSound': [ids], 'Demo05_01': [ids]}``), so patching one sound
  also patches all of its copies, in WZSound and in the cutscene files alike
  (``resolve_key_copies``).
* ``load_wzsound_table(version)`` / ``load_demo_table(version, name)`` return a
  per-version view of a table with the field names the rest of the code uses
  (``rwav_offset``, ``rwav_size``, ``rwav_data_hash``, ``rwav_hash_matches``,
  ``other_file_matches``).
"""

import hashlib
import json
import os
import struct
import sys
from collections import namedtuple
from functools import lru_cache

RWAV_MAGIC = b"RWAV"

# An unmodified WZSound HD is well over a gigabyte; SD is comfortably under it.
# Only a fallback now: a size-reduced or rebuilt HD file can be SD-sized.
VERSION_SIZE_THRESHOLD = 1024 ** 3

# (SYMB length, INFO length) from the RSAR header.  Rebuilding a file only
# changes its FILE block, so these identify the version at any file size.
VERSION_HEADER_SIGNATURES = {(482496, 1129312): "SD", (482752, 1129760): "HD"}

DATA_FOLDER = "Data"

# The name WZSound goes by in the ``duplicates`` of the sound tables; the
# cutscene files go by their own name (``Demo05_01``).
WZSOUND_TABLE = "WZSound"

# Field suffix of each version in the sound tables.
VERSION_SUFFIX = {"SD": "sd", "HD": "hd"}
HASH_FIELDS = ("rwav_hash_sd", "rwav_hash_hd", "rwav_hash_hd_small")

MANIFEST_NAME = "_sound_manifest.json"


def data_root() -> str:
    """Folder that contains ``Data``."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _parse_sound_table(text: str) -> dict:
    """Read the ``SOUNDS = {id: {"field": value, ...}, ...}`` layout written by
    the table generator, one field per line."""
    table = {}
    entry = None
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        first = line[0]
        if first == '"':
            name, _, raw = line.partition(":")
            raw = raw.strip()
            if raw.endswith(","):
                raw = raw[:-1]
            lead = raw[0]
            if lead == "N":
                if raw != "None":
                    raise ValueError(raw)
                value = None
            elif lead in "'\"":
                if raw[-1] != lead or "\\" in raw:
                    raise ValueError(raw)
                value = raw[1:-1]
            elif lead == "[":
                if raw[-1] != "]":
                    raise ValueError(raw)
                inner = raw[1:-1].strip()
                value = [int(item) for item in inner.split(",")] if inner else []
            elif lead == "{":       # {'WZSound': [1, 2], 'Demo05_01': [3]}
                if raw[-1] != "}":
                    raise ValueError(raw)
                value = {}
                inner = raw[1:-1].strip()
                for part in inner.split("], ") if inner else ():
                    key, _, ids = part.partition(": [")
                    key = key.strip()
                    if key[0] not in "'\"" or key[-1] != key[0]:
                        raise ValueError(raw)
                    value[key[1:-1]] = [int(item) for item in ids.rstrip("]").split(",")]
            else:
                value = int(raw)
            entry[name.strip()[1:-1]] = value
        elif first.isdigit():
            if not line.endswith("{"):
                raise ValueError(line)
            entry = table[int(line[:line.index(":")])] = {}
        elif first != "#" and line not in ("SOUNDS = {", "},", "}"):
            raise ValueError(line)
    return table


def read_sound_file(path: str) -> dict:
    """Load a ``*_sounds.py`` table as ``{id: entry}``.

    The generated layout is read line by line: compiling a table this large as
    Python needs a compiled cache of several hundred megabytes.  A file that
    was edited into some other valid Python form is executed instead.
    """
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    try:
        return _parse_sound_table(text)
    except (ValueError, IndexError, TypeError):
        namespace = {}
        exec(compile(text, path, "exec"), namespace)
        return namespace.get("SOUNDS", {}) or {}


@lru_cache(maxsize=None)
def load_sound_table(demo_name=None) -> dict:
    """The full table for WZSound (default) or one demo file, all versions."""
    if demo_name is None:
        path = os.path.join(data_root(), DATA_FOLDER, "WZSound_sounds.py")
    else:
        path = os.path.join(data_root(), DATA_FOLDER, "demo", f"{demo_name}_sounds.py")
    return read_sound_file(path)


def _version_view(table: dict, version: str, name: str) -> dict:
    """``{id: entry}`` for the sounds of the table ``name`` that exist in ``version``.

    ``rwav_audio_number`` is the number used in instructions and keys (see the
    module notes); ``version_audio_number`` is the sound's own position in this
    version's archive.
    """
    suffix = VERSION_SUFFIX[version]
    offset_field, size_field, hash_field = (
        f"rwav_offset_{suffix}", f"rwav_size_{suffix}", f"rwav_hash_{suffix}")
    present = {sid for sid, entry in table.items() if entry.get(offset_field) is not None}

    sd_numbers = {}
    for entry in table.values():
        if entry.get("rwav_audio_number_sd") is not None:
            sd_numbers.setdefault(entry.get("wzprogram_index"), set()).add(entry["rwav_audio_number_sd"])

    view = {}
    for sid, entry in table.items():
        if sid not in present:
            continue
        duplicates = entry.get("duplicates") or {}
        if isinstance(duplicates, list):        # the older layout: ids in the same file
            duplicates = {name: duplicates}
        own_number = entry.get(f"rwav_audio_number_{suffix}")
        key_number = entry.get("rwav_audio_number_sd")
        if key_number is None and own_number not in sd_numbers.get(entry.get("wzprogram_index"), ()):
            key_number = own_number
        view[sid] = {
            "id": sid,
            "sound_name": entry.get("sound_name"),
            "format": entry.get("format"),
            "rwsd_index": entry.get(f"rwsd_index_{suffix}"),
            "wzprogram_index": entry.get("wzprogram_index"),
            "rwav_audio_number": key_number,
            "version_audio_number": own_number,
            "rwav_offset": entry.get(offset_field),
            "rwav_size": entry.get(size_field),
            "rwav_data_hash": entry.get(hash_field),
            # Identical sounds: ids in this file, and by file name in the others
            # (those are not checked against ``version`` here).
            "rwav_hash_matches": [other for other in duplicates.get(name, ()) if other in present],
            "other_file_matches": {other: ids for other, ids in duplicates.items() if other != name},
            "known_hashes": frozenset(entry[name] for name in HASH_FIELDS if entry.get(name)),
        }
    return view


@lru_cache(maxsize=None)
def load_wzsound_table(version: str) -> dict:
    return _version_view(load_sound_table(), version, WZSOUND_TABLE)


@lru_cache(maxsize=None)
def load_demo_table(version: str, demo_name: str) -> dict:
    return _version_view(load_sound_table(demo_name), version, demo_name)


def demo_table_names():
    """The cutscene files that have a sound table."""
    try:
        names = os.listdir(os.path.join(data_root(), DATA_FOLDER, "demo"))
    except OSError:
        return []
    return sorted(name[:-len("_sounds.py")] for name in names if name.endswith("_sounds.py"))


def parse_audio_filter(values):
    """Turn a list of instruction range values into ``'All'`` or a set of ints."""
    if not values:
        return set()

    result = set()
    for value in values:
        if isinstance(value, str) and value.strip().lower() == "all":
            return "All"
        if value == "All":
            return "All"

        if isinstance(value, int):
            result.add(value)
        elif isinstance(value, str):
            token = value.strip()
            if not token:
                continue
            if "-" in token:
                start, end = token.split("-")
                result.update(range(int(start.strip()), int(end.strip()) + 1))
            else:
                result.add(int(token))
    return result


def parse_instruction_key(key: str):
    """Return ``(kind, a, b)`` describing an instruction key.

    * ``('wz', wzprogram_index, None)``
    * ``('demo', demo_name, rank)``
    * ``(None, None, None)`` for unrecognised keys.
    """
    key = str(key).strip()
    lowered = key.lower()

    if lowered.startswith("index_"):
        try:
            return ("wz", int(key.split("_")[1]), None)
        except (IndexError, ValueError):
            return (None, None, None)

    if lowered.startswith("demo"):
        parts = key.split("_")
        if len(parts) < 3:
            return (None, None, None)
        try:
            rank = int(parts[-1])
        except ValueError:
            return (None, None, None)
        demo_name = "_".join(parts[:-1])
        return ("demo", demo_name, rank)

    return (None, None, None)


def _audio_matches(entry: dict, audio_filter) -> bool:
    number = entry.get("rwav_audio_number")
    if number is None:
        return False  # HD-only sound with no number in instruction numbering
    return audio_filter == "All" or number in audio_filter


@lru_cache(maxsize=None)
def _wz_program_index(version: str):
    """``wzprogram_index -> [(id, entry)]`` for fast ``Index_NNNN`` lookup."""
    index = {}
    for sid, entry in load_wzsound_table(version).items():
        index.setdefault(entry.get("wzprogram_index"), []).append((sid, entry))
    return index


@lru_cache(maxsize=None)
def _demo_rwsd_index(version: str, demo_name: str):
    """``rwsd_index -> [(id, entry)]`` for a demo table."""
    index = {}
    for sid, entry in load_demo_table(version, demo_name).items():
        index.setdefault(entry.get("rwsd_index"), []).append((sid, entry))
    return index


def resolve_wz_selection(version: str, wzprogram_index: int, audio_filter):
    """Return ``[(id, entry)]`` for an ``Index_NNNN`` selection."""
    entries = _wz_program_index(version).get(wzprogram_index, [])
    return [(sid, entry) for sid, entry in entries if _audio_matches(entry, audio_filter)]


def demo_rank_to_rwsd(version: str, demo_name: str, rank: int):
    table = load_demo_table(version, demo_name)
    rwsd_values = sorted({entry["rwsd_index"] for entry in table.values()})
    if rank < 0 or rank >= len(rwsd_values):
        return None
    return rwsd_values[rank]


def resolve_demo_selection(version: str, demo_name: str, rank: int, audio_filter):
    """Return ``[(id, entry)]`` for a ``DemoXX_YY_ZZZZ`` selection."""
    rwsd_index = demo_rank_to_rwsd(version, demo_name, rank)
    if rwsd_index is None:
        return []
    entries = _demo_rwsd_index(version, demo_name).get(rwsd_index, [])
    return [(sid, entry) for sid, entry in entries if _audio_matches(entry, audio_filter)]


def offset_of(entry: dict) -> int:
    raw = entry.get("rwav_offset")
    if isinstance(raw, int):
        return raw
    return int(str(raw), 16)


# --------------------------------------------------------------------------- #
# Stable keys (version-independent identity for the manifest)                  #
# --------------------------------------------------------------------------- #

def wz_key(entry: dict) -> dict:
    return {
        "kind": "wz",
        "wzprogram_index": entry.get("wzprogram_index"),
        "rwav_audio_number": entry.get("rwav_audio_number"),
    }


def demo_key(demo_name: str, rank: int, entry: dict) -> dict:
    return {
        "kind": "demo",
        "demo_name": demo_name,
        "rank": rank,
        "rwav_audio_number": entry.get("rwav_audio_number"),
    }


def _key_signature(key: dict):
    return tuple(sorted(key.items()))


@lru_cache(maxsize=None)
def _wz_index(version: str):
    """``(wzprogram_index, rwav_audio_number) -> [(id, entry)]`` for fast lookup."""
    index = {}
    for sid, entry in load_wzsound_table(version).items():
        index.setdefault(
            (entry.get("wzprogram_index"), entry.get("rwav_audio_number")), []
        ).append((sid, entry))
    return index


@lru_cache(maxsize=None)
def _demo_index(version: str, demo_name: str):
    """``(rwsd_index, rwav_audio_number) -> [(id, entry)]`` for a demo table."""
    index = {}
    for sid, entry in load_demo_table(version, demo_name).items():
        index.setdefault(
            (entry.get("rwsd_index"), entry.get("rwav_audio_number")), []
        ).append((sid, entry))
    return index


def resolve_key_copies(version: str, key: dict):
    """Every place the sound of a stable key is kept in ``version``:
    ``[(file, id, entry)]``, with ``file`` ``None`` for WZSound and otherwise
    the name of a cutscene file.  The key's own file comes first."""
    own = key.get("demo_name") if key.get("kind") == "demo" else None
    found = {}
    others = {}
    for sid, entry in resolve_key_ids(version, key):
        found[(own, sid)] = entry
        for name, ids in entry["other_file_matches"].items():
            others.setdefault(name, set()).update(ids)
    for name in sorted(others, key=lambda name: (name != WZSOUND_TABLE, name)):
        file = None if name == WZSOUND_TABLE else name
        table = load_wzsound_table(version) if file is None else load_demo_table(version, file)
        for sid in sorted(others[name]):
            if sid in table:
                found[(file, sid)] = table[sid]
    return [(file, sid, entry) for (file, sid), entry in found.items()]


def resolve_key_ids(version: str, key: dict):
    """Resolve a stable key to ``[(id, entry)]`` in ``version`` within the key's
    own file, expanded to include every ``rwav_hash_matches`` copy there.

    Uses the pre-built index so each lookup is O(1) instead of scanning the
    whole table (which has tens of thousands of entries).
    """
    kind = key.get("kind")
    audio = key.get("rwav_audio_number")

    if kind == "wz":
        table = load_wzsound_table(version)
        seeds = _wz_index(version).get((key.get("wzprogram_index"), audio), [])
    elif kind == "demo":
        demo_name = key.get("demo_name")
        table = load_demo_table(version, demo_name)
        rwsd_index = demo_rank_to_rwsd(version, demo_name, key.get("rank"))
        if rwsd_index is None:
            return []
        seeds = _demo_index(version, demo_name).get((rwsd_index, audio), [])
    else:
        return []

    collected = {}
    for sid, entry in seeds:
        collected[sid] = entry
        for match_id in entry.get("rwav_hash_matches", []) or []:
            if match_id in table:
                collected[match_id] = table[match_id]
    return list(collected.items())


# --------------------------------------------------------------------------- #
# Extraction                                                                   #
# --------------------------------------------------------------------------- #

class _FileCache:
    def __init__(self):
        self._data = {}

    def read(self, path: str):
        if path not in self._data:
            try:
                with open(path, "rb") as handle:
                    self._data[path] = handle.read()
            except OSError:
                self._data[path] = None
        return self._data[path]


def _iter_selections(instructions: dict, version: str):
    """Yield ``(key, [(id, entry)])`` for every instruction entry."""
    for raw_key, values in instructions.items():
        kind, a, b = parse_instruction_key(raw_key)
        audio_filter = parse_audio_filter(values)
        if kind == "wz":
            for sid, entry in resolve_wz_selection(version, a, audio_filter):
                yield wz_key(entry), sid, entry, None
        elif kind == "demo":
            for sid, entry in resolve_demo_selection(version, a, b, audio_filter):
                yield demo_key(a, b, entry), sid, entry, a


_manifest_cache = {}      # path -> ((mtime, size), manifest)


def load_manifest(output_folder: str) -> dict:
    """A project's manifest, ``{filename: [stable keys]}``; empty when there is none.

    The window asks for it several times a second, so the parsed file is kept
    until the file changes.  Treat the result as read-only.
    """
    path = os.path.join(output_folder, MANIFEST_NAME)
    try:
        info = os.stat(path)
    except OSError:
        _manifest_cache.pop(path, None)
        return {}
    stamp = (info.st_mtime_ns, info.st_size)
    cached = _manifest_cache.get(path)
    if cached is None or cached[0] != stamp:
        with open(path, "r", encoding="utf-8") as handle:
            cached = _manifest_cache[path] = (stamp, json.load(handle))
    return cached[1]


def save_manifest(folder: str, manifest: dict) -> None:
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, MANIFEST_NAME), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)


def rwav_data_hash(payload: bytes) -> str:
    """Reproduce the ``rwav_data_hash`` field.

    Matches ``brsar_reader.py``: BLAKE2b with ``digest_size=8`` (a 64-bit / 16
    hex-char digest) over the whole RWAV chunk.
    """
    return hashlib.blake2b(payload, digest_size=8).hexdigest()


def sound_group_key(entry, payload):
    """Which sounds read from a modified file share one project file.

    Copies of one game sound do (they have the same original hash, in WZSound
    and in the cutscene files alike), unless the file gives them different
    audio.  Different game sounds never do, even when given the same audio.
    """
    return (entry.get("rwav_data_hash"), rwav_data_hash(payload))


def detect_wzsound_version(path: str) -> str:
    """Return ``'SD'`` or ``'HD'`` for a WZSound file.

    The RSAR header's SYMB/INFO lengths identify the version even when the file
    was rebuilt or size-reduced; the file size is only a fallback.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(0x28)
        if len(head) >= 0x20 and head[:4] == b"RSAR":
            signature = struct.unpack_from(">I", head, 0x14)[0], struct.unpack_from(">I", head, 0x1C)[0]
            if signature in VERSION_HEADER_SIGNATURES:
                return VERSION_HEADER_SIGNATURES[signature]
        return "HD" if os.path.getsize(path) > VERSION_SIZE_THRESHOLD else "SD"
    except OSError:
        return "SD"


def _locate(table, path):
    import brsar_edit

    try:
        refs = brsar_edit.BrsarReader(path).all_rwavs()
    except Exception:
        return None
    table_offsets = sorted({offset_of(entry) for entry in table.values()})
    if len(refs) != len(table_offsets):
        return None
    current = sorted((ref.abs_offset, ref.size) for ref in refs)
    return dict(zip(table_offsets, current))


def locate_sounds(version, path):
    """Find where every WZSound table sound lives in ``path``.

    A rebuilt file (any-size patch, reduced HD) keeps the archive structure and
    the order of the sounds but shifts the data, so sounds are matched by
    position: the k-th sound in the file is the k-th table offset.

    Returns ``{table_offset: (offset, size)}``, or ``None`` when the file cannot
    be parsed or does not hold the same number of sounds as the table (callers
    then fall back to the table's own offsets).
    """
    return _locate(load_wzsound_table(version), path)


def _fitting_demo_table(version, demo_name, path):
    """The table that describes the cutscene file ``path``, or ``None``.

    The SD and HD versions of a few cutscene files do not hold the same number
    of sounds, and a folder may come from either game, so the tables of
    ``version`` are tried first and then those of the other version.
    """
    for candidate in (version, "HD" if version == "SD" else "SD"):
        try:
            table = load_demo_table(candidate, demo_name)
        except Exception:
            continue
        if table and _locate(table, path) is not None:
            return table
    return None


def locate_demo_sounds(version, demo_name, path):
    """Where each sound of the cutscene file ``path`` is, found by position as
    in ``locate_sounds``: ``{table id: (offset, size)}``, or ``None`` when the
    file does not fit the tables."""
    table = _fitting_demo_table(version, demo_name, path)
    if table is None:
        return None
    locations = _locate(table, path)
    return {sid: locations[offset_of(entry)] for sid, entry in table.items()}


def _layout_problem(table, path):
    """Why the file ``path`` does not hold the sounds of ``table`` where the game
    file has them, or ``None``.

    The sound tables hold the offsets of the retail file, so a source must have
    every sound where the table expects it; a patched-by-rebuild or size-reduced
    file does not.
    """
    locations = _locate(table, path)
    if locations is None:
        return "its sounds could not be read"
    sizes = {offset_of(e): int(e.get("rwav_size") or 0) for e in table.values()}
    if any(offset != where or sizes.get(offset) != size for offset, (where, size) in locations.items()):
        return "its sounds have been moved or resized (it is a patched or size-reduced file)"
    return None


def _compare_sounds(table, path, progress_cb=None, cancel=None):
    """Compare every sound of the file ``path`` with the game's, by hash.

    ``table`` is the view of one version, so SD files are held against the SD
    hashes and HD files against the HD ones.  Each sound is hashed the way the
    tables were (``rwav_data_hash``: BLAKE2b-64 over the bytes of the RWAV),
    which depends on nothing but those bytes and so gives the same result on
    every computer.

    Returns ``(why the file cannot be compared or None, sounds that differ,
    sounds)``, a sound several entries use counting once.
    """
    problem = _layout_problem(table, path)
    if problem:
        return problem, 0, 0
    expected = {offset_of(entry): (int(entry.get("rwav_size") or 0), entry.get("rwav_data_hash"))
                for entry in table.values()}
    different = 0
    try:
        with open(path, "rb") as handle:
            for index, offset in enumerate(sorted(expected)):
                if cancel and cancel.get("cancelled"):
                    break
                size, digest = expected[offset]
                handle.seek(offset)
                if rwav_data_hash(handle.read(size)) != digest:
                    different += 1
                if progress_cb and index % 500 == 0:
                    progress_cb(index, len(expected), "Checking sounds")
    except OSError:
        return "it could not be read", 0, 0
    return None, different, len(expected)


# What checking a file (or folder) offered as the game's own found:
#   wrong_version  the version it is instead, or None
#   problems       why it cannot be used at all
#   different      how many of its ``total`` sounds are not the game's
#   unknown        files the game does not have
OriginalCheck = namedtuple("OriginalCheck", "wrong_version problems different total unknown")


def check_original_wzsound(version, path, progress_cb=None, cancel=None):
    """Check that ``path`` is the unmodified ``version`` WZSound, sound by sound."""
    detected = detect_wzsound_version(path)
    if detected != version:
        return OriginalCheck(detected, [], 0, 0, [])
    problem, different, total = _compare_sounds(load_wzsound_table(version), path, progress_cb, cancel)
    return OriginalCheck(None, [problem] if problem else [], different, total, [])


def check_original_demos(version, paths, progress_cb=None, cancel=None):
    """Check that the cutscene files ``paths`` are the unmodified ``version``
    ones, sound by sound.

    The two games hold different data in nearly every cutscene file, so files
    that are the other game's are told apart by which tables their sounds match.
    """
    other = "HD" if version == "SD" else "SD"
    known = {name.lower(): name for name in demo_table_names()}
    matching = {version: 0, other: 0}
    problems, unknown = [], []
    different = total = 0
    for index, path in enumerate(paths):
        if cancel and cancel.get("cancelled"):
            break
        name = known.get(os.path.splitext(os.path.basename(path))[0].lower())
        if name is None:
            unknown.append(os.path.basename(path))
        else:
            problem, differs, count = _compare_sounds(load_demo_table(version, name), path, cancel=cancel)
            if problem or differs:
                other_problem, other_differs, other_count = _compare_sounds(
                    load_demo_table(other, name), path, cancel=cancel)
                if not other_problem:
                    matching[other] += other_count - other_differs
                    if problem and not other_differs:
                        problem = f"it is the {other} file"
            if problem:
                problems.append(f"{os.path.basename(path)}: {problem}")
            else:
                matching[version] += count - differs
                different += differs
                total += count
        if progress_cb:
            progress_cb(index + 1, len(paths), os.path.basename(path))
    if matching[other] > matching[version]:
        return OriginalCheck(other, [], 0, 0, [])
    return OriginalCheck(None, problems, different, total, unknown)


def _changed_entries(table, path, progress_cb=None, cancel=None, same_audio=None):
    """The entries of ``table`` whose sound in the file ``path`` is not the
    original one (see ``diff_changed_keys_by_hash``).  Empty when cancelled."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return []

    locations = _locate(table, path) or {}

    hash_cache = {}
    differing = {}          # current offset -> (current size, [entries])
    seen_offsets = set()
    items = list(table.items())
    total = len(items) or 1

    for index, (_sid, entry) in enumerate(items):
        if cancel and cancel.get("cancelled"):
            return []

        table_offset = offset_of(entry)
        offset, size = locations.get(table_offset, (table_offset, int(entry.get("rwav_size") or 0)))
        if size <= 0 or offset < 0 or offset + size > len(data):
            continue
        seen_offsets.add(offset)

        current = hash_cache.get(offset)
        if current is None:
            current = rwav_data_hash(data[offset:offset + size])
            hash_cache[offset] = current

        if current not in entry["known_hashes"]:
            differing.setdefault(offset, (size, []))[1].append(entry)

        if progress_cb and (index % 2000 == 0 or index + 1 == total):
            progress_cb(index + 1, total, "Scanning sounds")

    # Still mostly different: a re-encoded file the table has no hashes for.
    if same_audio is not None and len(differing) * 2 > len(seen_offsets):
        verdicts = {}
        pending = list(differing)
        for index, offset in enumerate(pending):
            if cancel and cancel.get("cancelled"):
                return []
            size, entries = differing[offset]
            payload = data[offset:offset + size]
            fingerprint = (hash_cache[offset], entries[0].get("rwav_data_hash"))
            if fingerprint not in verdicts:
                try:
                    verdicts[fingerprint] = bool(same_audio(entries[0], payload))
                except Exception:
                    verdicts[fingerprint] = False
            if verdicts[fingerprint]:
                del differing[offset]
            if progress_cb and (index % 50 == 0 or index + 1 == len(pending)):
                progress_cb(index + 1, len(pending), "Comparing audio")

    return [entry for _size, entries in differing.values() for entry in entries]


def diff_changed_keys_by_hash(version, modified_wzsound_path, progress_cb=None, cancel=None,
                              same_audio=None):
    """Return ``(wzprogram_index, audio_number)`` pairs whose data changed.

    Each sound is located by position (see ``locate_sounds``) and counts as
    unmodified when its bytes hash to any of the entry's known hashes: SD, HD
    or the size-reduced HD.

    ``same_audio(entry, payload)`` is only used when most of the file still
    differs after that (a file reduced by another build of the encoder); it
    returns True when ``payload`` is the same audio as the original sound.
    """
    changed = set()
    for entry in _changed_entries(load_wzsound_table(version), modified_wzsound_path,
                                  progress_cb, cancel, same_audio):
        # Sounds without a number in instruction numbering cannot be listed.
        if entry.get("wzprogram_index") is not None and entry.get("rwav_audio_number") is not None:
            changed.add((entry.get("wzprogram_index"), entry.get("rwav_audio_number")))
    return sorted(changed)


def diff_changed_demo_keys(version, demo_dir, progress_cb=None, cancel=None):
    """Return ``(demo_name, rank, audio_number)`` for the sounds that changed in
    the cutscene files (``DemoXX_YY.brsar``) of ``demo_dir``, found the way
    ``diff_changed_keys_by_hash`` finds them.  ``rank`` is the one instruction
    keys use."""
    try:
        names = sorted(os.path.splitext(name)[0] for name in os.listdir(demo_dir)
                       if name.lower().endswith(".brsar"))
    except OSError:
        return []

    changed = set()
    for index, name in enumerate(names):
        if cancel and cancel.get("cancelled"):
            return []
        path = os.path.join(demo_dir, f"{name}.brsar")
        table = _fitting_demo_table(version, name, path)
        if table:
            ranks = sorted({entry["rwsd_index"] for entry in table.values()})
            for entry in _changed_entries(table, path, cancel=cancel):
                if entry.get("rwav_audio_number") is not None:
                    changed.add((name, ranks.index(entry["rwsd_index"]), entry["rwav_audio_number"]))
        if progress_cb:
            progress_cb(index + 1, len(names), name)
    return sorted(changed)


def changed_keys_to_instructions(changed, changed_demo=()):
    """Turn changed sounds into an instruction dict, ``{key: [ranges]}`` with
    contiguous audio numbers compressed.

    ``changed`` holds ``(wzprogram_index, audio_number)`` pairs (keys
    ``Index_NNNN``) and ``changed_demo`` ``(demo_name, rank, audio_number)``
    triples (keys ``DemoXX_YY_ZZZZ``).
    """
    from collections import defaultdict

    selected = defaultdict(set)
    for wzprogram_index, audio_number in changed:
        selected[f"Index_{wzprogram_index:04d}"].add(audio_number)
    for demo_name, rank, audio_number in changed_demo:
        selected[f"{demo_name}_{rank:04d}"].add(audio_number)

    instructions = {}
    for key in sorted(selected):
        numbers = sorted(selected[key])
        ranges = []
        start = prev = numbers[0]
        for number in numbers[1:]:
            if number == prev + 1:
                prev = number
            else:
                ranges.append(start if start == prev else f"{start} - {prev}")
                start = prev = number
        ranges.append(start if start == prev else f"{start} - {prev}")
        instructions[key] = ranges
    return instructions
