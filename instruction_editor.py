"""Instruction files seen as a set of ticked sounds.

An instruction file names sounds by position::

    Index_0036:
      - 1 - 21
    Demo04_01_0000:
      - All

The editor lists the *unique* sounds that were decoded to WAV (the ``Indexes``
and ``Demo`` folders).  A game sound usually sits in many positions, in WZSound
and in the cutscene files, and an instruction may name any of them, so a sound
counts as included when the instruction names it or any byte-identical copy of
it; patching replaces every copy either way.  A sound WZSound and a cutscene
file both have is listed with WZSound's.  Ticking a sound adds its own
position, unticking it removes the positions of all its copies, and everything
else in the file is written back the way it was read.
"""

import os
import re

import yaml

import wav_project as wp
import wzsound_data as wd

# The HD view of the tables holds every sound of both versions under the
# numbers instruction files use.
TABLE_VERSION = "HD"

INSTRUCTIONS_DIR = "Instructions"

_INDEX_DIR = re.compile(r"Index_(\d+)$")
_AUDIO_FILE = re.compile(r"Audio_(\d+)\.wav$", re.IGNORECASE)


class Sound:
    """One extracted WAV.

    ``key`` is the sound's own position, ``(kind, a, b, audio_number)`` with
    ``(kind, a, b)`` as returned by ``wd.parse_instruction_key``; ``keys`` are
    the positions of it and of every identical copy.  A sound that instruction
    files cannot name has neither.
    """

    __slots__ = ("label", "path", "key", "keys")

    def __init__(self, label, path, key=None, keys=()):
        self.label = label
        self.path = path
        self.key = key
        self.keys = keys


class SoundGroup:
    __slots__ = ("title", "sounds")

    def __init__(self, title, sounds):
        self.title = title
        self.sounds = sounds


def _numbered(folder, pattern):
    """``[(name, number)]`` of the entries of ``folder`` matching ``pattern``."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    found = [(name, int(match.group(1))) for name in names for match in [pattern.match(name)] if match]
    return sorted(found, key=lambda item: item[1])


def _label(prefix, audio, name):
    return f"{prefix}: {audio} - {name}" if name else f"{prefix}: {audio}"


def _audio_label(audio, name):
    """A sound listed under its own index: the group title already names the index."""
    return f"Audio {audio}: {name}" if name else f"Audio {audio}"


class _Catalogue:
    """Every sound of the tables by content: its positions in WZSound and in
    the cutscene files, and a name for it."""

    def __init__(self):
        self.keys = {}              # content -> [positions], WZSound's first
        self.name = {}              # content -> a name one of the copies has
        self.in_wzsound = set()     # contents WZSound has a position for
        self.wz_content = {}        # WZSound position -> content
        self.wz_name = {}           # WZSound position -> its own name
        self.hd_only_name = {}      # (index, HD audio number) -> name, for sounds only HD has
        self.demo = {}              # cutscene file -> (table, {id: position or None})

        for entry in wd.load_wzsound_table(TABLE_VERSION).values():
            index, audio, name = entry.get("wzprogram_index"), entry.get("rwav_audio_number"), entry.get("sound_name")
            if audio is None:
                if name:
                    self.hd_only_name.setdefault((index, entry.get("version_audio_number")), name)
                continue
            key = ("wz", index, None, audio)
            content = entry.get("rwav_data_hash")
            if key not in self.wz_content:
                self.wz_content[key] = content
                self._add(content, key)
                self.in_wzsound.add(content)
            if name:
                self.wz_name.setdefault(key, name)
                self.name.setdefault(content, name)

        for demo_name in wd.demo_table_names():
            table = wd.load_demo_table(TABLE_VERSION, demo_name)
            ranks = sorted({entry["rwsd_index"] for entry in table.values()})    # as wd.demo_rank_to_rwsd
            positions = {}
            for sid, entry in table.items():
                content = entry.get("rwav_data_hash")
                audio = entry.get("rwav_audio_number")
                key = None if audio is None else ("demo", demo_name, ranks.index(entry["rwsd_index"]), audio)
                positions[sid] = key
                if key is not None:
                    self._add(content, key)
                if entry.get("sound_name"):
                    self.name.setdefault(content, entry["sound_name"])
            self.demo[demo_name] = (table, positions)

    def _add(self, content, key):
        keys = self.keys.setdefault(content, [])
        if key not in keys:
            keys.append(key)


def index_groups(working_directory, catalogue=None):
    """The sounds in the ``Indexes`` folder, one group per index."""
    root = os.path.join(working_directory, wp.INDEX_DIR)
    if not os.path.isdir(root):
        return []
    catalogue = catalogue or _Catalogue()

    groups = []
    for folder, index in _numbered(root, _INDEX_DIR):
        sounds = []
        for filename, audio in _numbered(os.path.join(root, folder), _AUDIO_FILE):
            path = os.path.join(root, folder, filename)
            key = ("wz", index, None, audio)
            content = catalogue.wz_content.get(key)
            if content is None:
                sounds.append(Sound(_audio_label(audio, None), path))
                continue
            name = catalogue.wz_name.get(key) or catalogue.name.get(content)
            sounds.append(Sound(_audio_label(audio, name), path, key, tuple(catalogue.keys[content])))
        if sounds:
            groups.append(SoundGroup(f"Index {index}", sounds))

    # Sounds only the HD game has: they have no number instruction files can use.
    hd_root = os.path.join(root, wp.INDEX_HD_SUBDIR)
    hd_only = [
        Sound(_label(f"Index {index}", audio, catalogue.hd_only_name.get((index, audio))),
              os.path.join(hd_root, folder, filename))
        for folder, index in _numbered(hd_root, _INDEX_DIR)
        for filename, audio in _numbered(os.path.join(hd_root, folder), _AUDIO_FILE)
    ]
    if hd_only:
        groups.append(SoundGroup("HD only", hd_only))
    return groups


def demo_groups(working_directory, catalogue=None):
    """The sounds in the ``Demo`` folder, one group per cutscene file.

    The WAVs there are named after the table id of each entry.  Each sound is
    listed once: not again in a later cutscene file, and not at all when
    WZSound has it too (it is listed with the indexes).
    """
    root = os.path.join(working_directory, wp.DEMO_DIR)
    if not os.path.isdir(root):
        return []
    catalogue = catalogue or _Catalogue()

    groups, listed = [], set()
    for demo_name in sorted(os.listdir(root)):
        folder = os.path.join(root, demo_name)
        table, positions = catalogue.demo.get(demo_name, ({}, {})) if os.path.isdir(folder) else ({}, {})
        sounds = []
        for filename, sound_id in _numbered(folder, _AUDIO_FILE) if table else ():
            entry = table.get(sound_id)
            if entry is None:
                continue
            content = entry.get("rwav_data_hash")
            if content in listed or content in catalogue.in_wzsound:
                continue
            listed.add(content)
            key = positions[sound_id]
            name = entry.get("sound_name") or catalogue.name.get(content)
            path = os.path.join(folder, filename)
            if key is None:
                sounds.append(Sound(f"{demo_name}: {name or filename}", path))
            else:
                sounds.append(Sound(_label(f"{demo_name}_{key[2]:04d}", key[3], name), path,
                                    key, tuple(catalogue.keys[content])))
        if sounds:
            groups.append(SoundGroup(demo_name, sounds))
    return groups


def sound_groups(working_directory):
    """``{"index": index_groups, "demo": demo_groups}``, reading the tables once."""
    catalogue = _Catalogue()
    return {"index": index_groups(working_directory, catalogue), "demo": demo_groups(working_directory, catalogue)}


def _ranges(numbers):
    """``{1, 2, 3, 7}`` -> ``['1 - 3', 7]``."""
    values, run = [], []
    for number in sorted(numbers) + [None]:
        if run and number == run[-1] + 1:
            run.append(number)
            continue
        if run:
            values.append(run[0] if len(run) == 1 else f"{run[0]} - {run[-1]}")
        run = [number]
    return values


def _group_text(group):
    kind, a, b = group
    return f"Index_{a:04d}" if kind == "wz" else f"{a}_{b:04d}"


def _all_numbers(group):
    kind, a, b = group
    if kind == "wz":
        found = wd.resolve_wz_selection(TABLE_VERSION, a, "All")
    else:
        found = wd.resolve_demo_selection(TABLE_VERSION, a, b, "All")
    return {entry["rwav_audio_number"] for _sid, entry in found}


class Instruction:
    """The contents of an instruction file.

    ``numbers`` maps ``(kind, a, b)`` to the set of audio numbers selected under
    that key.
    """

    def __init__(self, text=""):
        data = yaml.safe_load(text.replace("\t", "  ")) or {}
        if not isinstance(data, dict):
            raise ValueError("an instruction file must be a list of Index_ and Demo keys")

        self.numbers = {}
        self._entries = []      # file order: [key text, values, group, numbers as read]
        for key, values in data.items():
            values = [] if values is None else values if isinstance(values, list) else [values]
            kind, a, b = wd.parse_instruction_key(key)
            group = None if kind is None else (kind, a, b)
            numbers = None
            if group is not None:
                try:
                    wanted = wd.parse_audio_filter(values)
                    numbers = _all_numbers(group) if wanted == "All" else set(wanted)
                except (ValueError, TypeError, AttributeError):
                    group = None        # unreadable values: keep the entry as it is
            if group is None:
                self._entries.append([str(key), values, None, None])
            elif group in self.numbers:      # the same key written twice
                self.numbers[group] |= numbers
                for entry in self._entries:
                    if entry[2] == group:
                        entry[3] = None
            else:
                self.numbers[group] = set(numbers)
                self._entries.append([str(key), values, group, frozenset(numbers)])

    def includes(self, sound):
        return any(key[3] in self.numbers.get(key[:3], ()) for key in sound.keys)

    def set_included(self, sound, included):
        if not included:
            for key in sound.keys:
                self.numbers.get(key[:3], set()).discard(key[3])
        elif sound.key is not None and not self.includes(sound):
            self.numbers.setdefault(sound.key[:3], set()).add(sound.key[3])

    def positions(self):
        """Every selected position as ``(kind, a, b, audio_number)``."""
        return {group + (number,) for group, numbers in self.numbers.items() for number in numbers}

    def to_text(self):
        lines = []

        def emit(key, values):
            lines.append(f"{key}:")
            lines.extend(f"  - {value}" for value in values)

        written = set()
        for key, values, group, as_read in self._entries:
            if group is None:
                lines.append(yaml.safe_dump({key: values}, default_flow_style=False).rstrip("\n"))
                continue
            written.add(group)
            current = self.numbers.get(group) or set()
            # The key is always written with four digits, however it was typed.
            if current == as_read:
                emit(_group_text(group), values)    # untouched: keep its own wording ("All", ranges as typed)
            elif current:
                emit(_group_text(group), _ranges(current))

        added = [group for group, numbers in self.numbers.items() if numbers and group not in written]
        for group in sorted(added, key=lambda g: (g[0] == "demo", g[1] if g[0] == "wz" else 0, str(g[1]), g[2] or 0)):
            emit(_group_text(group), _ranges(self.numbers[group]))
        return "\n".join(lines) + ("\n" if lines else "")


def instruction_files(working_directory):
    """``[(display name, path)]`` of the instruction files, by name."""
    folder = os.path.join(working_directory, INSTRUCTIONS_DIR)
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        return []
    return [(os.path.splitext(name)[0].replace("_", " "), os.path.join(folder, name))
            for name in names if name.lower().endswith((".yaml", ".yml"))]


def new_instruction_path(working_directory, name):
    return os.path.join(working_directory, INSTRUCTIONS_DIR, name.strip().title().replace(" ", "_") + ".yaml")


def project_instruction_names(working_directory, project_name):
    """The instruction names listed in a project's ``instructions.yaml``, in order."""
    path = os.path.join(working_directory, "Projects", project_name, "instructions.yaml")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            names = yaml.safe_load(handle)
    except OSError:
        return []           # a new project has no list yet
    except yaml.YAMLError as error:
        print(f"Could not read {path}: {error}")
        return []
    return names if isinstance(names, list) else []


def _merge_order(item):
    try:
        return int(str(item[0]).split("_")[1])
    except (IndexError, ValueError):
        return 0


def merged_instructions(working_directory, names, allow_cutscenes=True):
    """The instruction files ``names`` merged into one ``{key: [values]}``.

    Cutscene (``Demo``) keys are left out when ``allow_cutscenes`` is False.
    The order of the result is the order of a project's sounds, so it must
    stay as it is: by the number after the first underscore, keys with the
    same number in the order they were first read.
    """
    merged = {}
    for name in names:
        path = os.path.join(working_directory, INSTRUCTIONS_DIR, str(name).replace(" ", "_") + ".yaml")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                data = yaml.safe_load(handle.read().replace("\t", "    ")) or {}
        except OSError:
            print(f"Warning: {os.path.basename(path)} not found at {path}")
            continue

        for key, values in data.items():
            if allow_cutscenes is False and str(key).strip().lower().startswith("demo"):
                continue
            values = [] if values is None else values if isinstance(values, list) else [values]
            wanted = wd.parse_audio_filter(values)
            if wanted == "All":
                merged[key] = "All"
            elif merged.setdefault(key, set()) != "All":
                merged[key] |= wanted

    return {key: ["All"] if numbers == "All" else [str(value) for value in _ranges(numbers)]
            for key, numbers in sorted(merged.items(), key=_merge_order)}


def read_instruction(path):
    with open(path, "r", encoding="utf-8") as handle:
        return Instruction(handle.read())


def write_instruction(path, instruction):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(instruction.to_text())
