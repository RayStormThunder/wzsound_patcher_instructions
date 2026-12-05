"""Data-driven sound lookup/extraction/patching for WZSound.

Instead of searching the .brsar files for RWAV data, this module uses the
pre-computed sound tables in ``Data`` (written by ``build_sound_tables.py``).
One table describes a file in every version of the game: each entry holds the
SD, HD and size-reduced HD (``hd_small``) offset, size and hash of one sound,
so the entry id is the cross-version identity of that sound.

Key conventions
---------------
* Instruction key ``Index_NNN`` selects every sound whose ``wzprogram_index``
  equals ``NNN``.  The range values filter the sound's audio number.
* Instruction key ``DemoXX_YY_ZZZ`` selects sounds from the demo table
  ``DemoXX_YY``.  ``ZZZ`` is the 0-based rank of the demo's ``rwsd_index``
  sub-tables ordered ascending (which matches their physical order in the
  file).  The range values filter the sound's audio number.
* Audio numbers in instructions, project manifests and file names are the SD
  numbers.  WZSound HD inserts four sounds mid-archive, which shifts its own
  numbers (``rwav_audio_number_hd``).  A sound that only exists in HD keeps its
  HD number when that number is unused in SD (the extra cutscene bank sounds)
  and otherwise cannot be selected (the four inserted WZSound sounds).
* ``duplicates`` lists every other id whose audio bytes are identical, so
  patching one sound also patches all of its copies.
* ``load_wzsound_table(version)`` / ``load_demo_table(version, name)`` return a
  per-version view of a table with the field names the rest of the code uses
  (``rwav_offset``, ``rwav_size``, ``rwav_data_hash``, ``rwav_hash_matches``).
"""

import hashlib
import json
import os
import struct
import sys
from functools import lru_cache

RWAV_MAGIC = b"RWAV"

# An unmodified WZSound HD is well over a gigabyte; SD is comfortably under it.
# Only a fallback now: a size-reduced or rebuilt HD file can be SD-sized.
VERSION_SIZE_THRESHOLD = 1024 ** 3

# (SYMB length, INFO length) from the RSAR header.  Rebuilding a file only
# changes its FILE block, so these identify the version at any file size.
VERSION_HEADER_SIGNATURES = {(482496, 1129312): "SD", (482752, 1129760): "HD"}

DATA_FOLDER = "Data"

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


def _version_view(table: dict, version: str) -> dict:
    """``{id: entry}`` for the sounds that exist in ``version``.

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
            "rwav_hash_matches": [other for other in entry.get("duplicates") or [] if other in present],
            "known_hashes": frozenset(entry[name] for name in HASH_FIELDS if entry.get(name)),
        }
    return view


@lru_cache(maxsize=None)
def load_wzsound_table(version: str) -> dict:
    return _version_view(load_sound_table(), version)


@lru_cache(maxsize=None)
def load_demo_table(version: str, demo_name: str) -> dict:
    return _version_view(load_sound_table(demo_name), version)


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
    """``wzprogram_index -> [(id, entry)]`` for fast ``Index_NNN`` lookup."""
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
    """Return ``[(id, entry)]`` for an ``Index_NNN`` selection."""
    entries = _wz_program_index(version).get(wzprogram_index, [])
    return [(sid, entry) for sid, entry in entries if _audio_matches(entry, audio_filter)]


def demo_rank_to_rwsd(version: str, demo_name: str, rank: int):
    table = load_demo_table(version, demo_name)
    rwsd_values = sorted({entry["rwsd_index"] for entry in table.values()})
    if rank < 0 or rank >= len(rwsd_values):
        return None
    return rwsd_values[rank]


def resolve_demo_selection(version: str, demo_name: str, rank: int, audio_filter):
    """Return ``[(id, entry)]`` for a ``DemoXX_YY_ZZZ`` selection."""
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


def resolve_key_ids(version: str, key: dict):
    """Resolve a stable key to ``[(id, entry)]`` in ``version``, expanded to
    include every ``rwav_hash_matches`` copy.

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


def extract_unmodified(
    version,
    instructions,
    wzsound_path,
    demo_dir,
    output_folder,
    progress_cb=None,
    cancel=None,
):
    """Extract the original RWAV bytes for every selected sound.

    Reads bytes directly from ``wzsound_path`` (for ``Index_`` keys) and from
    ``demo_dir/<DemoName>.brsar`` (for ``Demo`` keys) using the offsets in the
    version's sound table.  Identical sounds (same bytes) are written once; the
    manifest records every stable key that mapped to each file so patching can
    expand them again.  Returns the manifest dict.
    """
    os.makedirs(output_folder, exist_ok=True)
    for name in os.listdir(output_folder):
        if name.lower().endswith(".rwav") or name == MANIFEST_NAME:
            try:
                os.remove(os.path.join(output_folder, name))
            except OSError:
                pass

    cache = _FileCache()
    wz_bytes = cache.read(wzsound_path) if wzsound_path else None

    # Group selected sounds by their actual bytes so identical audio is written
    # once.  hash_by_content maps content-hash -> filename; manifest maps
    # filename -> list of stable keys.
    content_to_file = {}
    manifest = {}
    seen_keys = set()

    selections = list(_iter_selections(instructions, version))
    total = len(selections) or 1

    for index, (key, sid, entry, demo_name) in enumerate(selections):
        if cancel and cancel.get("cancelled"):
            break

        if demo_name:
            source = cache.read(os.path.join(demo_dir, f"{demo_name}.brsar")) if demo_dir else None
        else:
            source = wz_bytes

        if source is None:
            continue

        offset = offset_of(entry)
        size = int(entry.get("rwav_size") or 0)
        if size <= 0 or offset < 0 or offset + size > len(source):
            continue

        payload = source[offset:offset + size]
        if payload[:4] != RWAV_MAGIC:
            # Offset did not land on an RWAV header; skip rather than corrupt.
            continue

        dedup_key = sound_group_key(demo_name, entry, payload)

        filename = content_to_file.get(dedup_key)
        if filename is None:
            filename = _make_filename(key, demo_name)
            # Guarantee uniqueness on disk.
            base, ext = os.path.splitext(filename)
            suffix = 1
            while filename in manifest:
                filename = f"{base}_{suffix}{ext}"
                suffix += 1
            content_to_file[dedup_key] = filename
            manifest[filename] = []
            with open(os.path.join(output_folder, filename), "wb") as handle:
                handle.write(payload)

        signature = (filename, _key_signature(key))
        if signature not in seen_keys:
            seen_keys.add(signature)
            manifest[filename].append(key)

        if progress_cb:
            progress_cb(index + 1, total, filename)

    with open(os.path.join(output_folder, MANIFEST_NAME), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    return manifest


def _make_filename(key: dict, demo_name) -> str:
    if key["kind"] == "wz":
        return "Audio_{:04d}_{:04d}.rwav".format(
            key["wzprogram_index"], key["rwav_audio_number"]
        )
    return "{}_{:02d}_{:04d}.rwav".format(
        key["demo_name"], key["rank"], key["rwav_audio_number"]
    )


def load_manifest(output_folder: str) -> dict:
    path = os.path.join(output_folder, MANIFEST_NAME)
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def rwav_data_hash(payload: bytes) -> str:
    """Reproduce the ``rwav_data_hash`` field.

    Matches ``brsar_reader.py``: BLAKE2b with ``digest_size=8`` (a 64-bit / 16
    hex-char digest) over the whole RWAV chunk.
    """
    return hashlib.blake2b(payload, digest_size=8).hexdigest()


def _content_hash(payload: bytes) -> str:
    """Content fingerprint for deduplication (same function as rwav_data_hash,
    so for the original file it equals the table's stored hash)."""
    return rwav_data_hash(payload)


def sound_group_key(demo_name, entry, payload):
    """Which extracted sounds share one project file.

    Byte-identical copies of one game sound (the table hash) form a file.  Two
    different game sounds stay separate even when a modified file gives them the
    same audio, and copies of one sound that were edited differently are split
    by the bytes actually read.
    """
    return (demo_name or "", entry.get("rwav_data_hash"), _content_hash(payload))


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


def locate_sounds(version, path):
    """Find where every WZSound table sound lives in ``path``.

    A rebuilt file (any-size patch, reduced HD) keeps the archive structure and
    the order of the sounds but shifts the data, so sounds are matched by
    position: the k-th sound in the file is the k-th table offset.

    Returns ``{table_offset: (offset, size)}``, or ``None`` when the file cannot
    be parsed or does not hold the same number of sounds as the table (callers
    then fall back to the table's own offsets).
    """
    import brsar_edit

    try:
        refs = brsar_edit.BrsarReader(path).all_rwavs()
    except Exception:
        return None
    table_offsets = sorted({offset_of(entry) for entry in load_wzsound_table(version).values()})
    if len(refs) != len(table_offsets):
        return None
    current = sorted((ref.abs_offset, ref.size) for ref in refs)
    return dict(zip(table_offsets, current))


def original_layout_problem(version, path):
    """Why ``path`` cannot serve as the unmodified ``version`` WZSound, or ``None``.

    The sound tables hold the offsets of the retail file, so the source must be
    that version with every sound where the table expects it; a patched-by-
    rebuild or size-reduced file is not.
    """
    detected = detect_wzsound_version(path)
    if detected != version:
        return f"it looks like the {detected} version"
    locations = locate_sounds(version, path)
    if locations is None:
        return "its sounds could not be read"
    sizes = {offset_of(e): int(e.get("rwav_size") or 0) for e in load_wzsound_table(version).values()}
    if any(offset != where or sizes.get(offset) != size for offset, (where, size) in locations.items()):
        return "its sounds have been moved or resized (it is a patched or size-reduced file)"
    return None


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
    table = load_wzsound_table(version)
    try:
        with open(modified_wzsound_path, "rb") as handle:
            data = handle.read()
    except OSError:
        return []

    locations = locate_sounds(version, modified_wzsound_path) or {}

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

    changed = set()
    for _size, entries in differing.values():
        for entry in entries:
            # Sounds without a number in instruction numbering cannot be listed.
            if entry.get("wzprogram_index") is not None and entry.get("rwav_audio_number") is not None:
                changed.add((entry.get("wzprogram_index"), entry.get("rwav_audio_number")))
    return sorted(changed)


def diff_changed_keys(version, modified_wzsound_path, original_wzsound_path):
    """Return a sorted list of ``(wzprogram_index, rwav_audio_number)`` whose
    bytes differ between the modified and original WZSound (non-demo only)."""
    table = load_wzsound_table(version)
    try:
        with open(modified_wzsound_path, "rb") as handle:
            modified = handle.read()
        with open(original_wzsound_path, "rb") as handle:
            original = handle.read()
    except OSError:
        return []

    changed = set()
    for _sid, entry in table.items():
        offset = offset_of(entry)
        size = int(entry.get("rwav_size") or 0)
        if size <= 0:
            continue
        if offset + size > len(modified) or offset + size > len(original):
            continue
        if modified[offset:offset + size] != original[offset:offset + size]:
            changed.add((entry.get("wzprogram_index"), entry.get("rwav_audio_number")))
    return sorted(k for k in changed if k[0] is not None and k[1] is not None)


def changed_keys_to_instructions(changed):
    """Group ``(wzprogram_index, audio_number)`` pairs into an instruction dict
    ``{"Index_NNN": [ranges]}`` with contiguous audio numbers compressed."""
    from collections import defaultdict

    by_program = defaultdict(set)
    for wzprogram_index, audio_number in changed:
        by_program[wzprogram_index].add(audio_number)

    instructions = {}
    for wzprogram_index in sorted(by_program):
        numbers = sorted(by_program[wzprogram_index])
        ranges = []
        start = prev = numbers[0]
        for number in numbers[1:]:
            if number == prev + 1:
                prev = number
            else:
                ranges.append(start if start == prev else f"{start} - {prev}")
                start = prev = number
        ranges.append(start if start == prev else f"{start} - {prev}")
        instructions[f"Index_{wzprogram_index:03d}"] = ranges
    return instructions


# --------------------------------------------------------------------------- #
# Patching                                                                     #
# --------------------------------------------------------------------------- #

def patch_version(
    version,
    modified_folder,
    manifest,
    wzsound_path,
    demo_dir,
    out_wzsound_path,
    out_demo_dir=None,
    progress_cb=None,
    cancel=None,
):
    """Apply every modified RWAV to ``version`` using the sound table offsets.

    For each modified file the manifest's stable keys are resolved to ids in
    ``version`` (expanded through ``rwav_hash_matches``) and the new bytes are
    written at each offset, as long as they are not larger than the original.

    Returns a summary dict with counts and a ``too_big`` list.
    """
    wz_data = None
    if wzsound_path and os.path.isfile(wzsound_path):
        with open(wzsound_path, "rb") as handle:
            wz_data = bytearray(handle.read())

    demo_data = {}          # demo_name -> bytearray
    demo_changed = set()

    def get_demo_buffer(demo_name):
        if demo_name not in demo_data:
            path = os.path.join(demo_dir, f"{demo_name}.brsar") if demo_dir else None
            if path and os.path.isfile(path):
                with open(path, "rb") as handle:
                    demo_data[demo_name] = bytearray(handle.read())
            else:
                demo_data[demo_name] = None
        return demo_data[demo_name]

    summary = {"patched": 0, "locations": 0, "too_big": [], "skipped": []}

    files = sorted(
        name for name in os.listdir(modified_folder)
        if name.lower().endswith((".rwav", ".wav")) and name in manifest
    )
    total = len(files) or 1

    for index, filename in enumerate(files):
        if cancel and cancel.get("cancelled"):
            break

        with open(os.path.join(modified_folder, filename), "rb") as handle:
            file_bytes = handle.read()

        if filename.lower().endswith(".wav"):
            import rwav_converter
            new_bytes = rwav_converter.wav_bytes_to_rwav(file_bytes)
        else:
            new_bytes = file_bytes

        wrote_any = False
        for key in manifest[filename]:
            for _sid, entry in resolve_key_ids(version, key):
                size = int(entry.get("rwav_size") or 0)
                offset = offset_of(entry)

                if key.get("kind") == "demo":
                    buffer = get_demo_buffer(key.get("demo_name"))
                    target_name = key.get("demo_name")
                else:
                    buffer = wz_data
                    target_name = None

                if buffer is None:
                    continue
                if offset + size > len(buffer):
                    continue
                if len(new_bytes) > size:
                    if filename not in summary["too_big"]:
                        summary["too_big"].append(filename)
                    continue

                buffer[offset:offset + len(new_bytes)] = new_bytes
                tail = size - len(new_bytes)
                if tail > 0:
                    buffer[offset + len(new_bytes):offset + size] = b"\x00" * tail

                summary["locations"] += 1
                wrote_any = True
                if target_name is not None:
                    demo_changed.add(target_name)

        if wrote_any:
            summary["patched"] += 1

        if progress_cb:
            progress_cb(index + 1, total, filename)

    # Write outputs.
    if wz_data is not None and out_wzsound_path:
        os.makedirs(os.path.dirname(out_wzsound_path), exist_ok=True)
        with open(out_wzsound_path, "wb") as handle:
            handle.write(wz_data)

    if out_demo_dir and demo_changed:
        os.makedirs(out_demo_dir, exist_ok=True)
        for demo_name in sorted(demo_changed):
            buffer = demo_data.get(demo_name)
            if buffer is None:
                continue
            with open(os.path.join(out_demo_dir, f"{demo_name}.brsar"), "wb") as handle:
                handle.write(buffer)

    return summary
