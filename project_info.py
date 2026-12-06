"""Information about the project a WZSound was patched from, kept after the end of the file.

The RSAR header records the archive's length and nothing in the archive points
past it, so whatever follows is not part of the archive.  A WZSound patched by
this program gets a small block there, laid out to be readable in a hex editor
(numbers are big-endian, like the archive's)::

    0x00   8   "WZSPINFO"
    0x08   4   length of the whole block
    0x0C   4   layout version (1)
    then the fields, each starting on a 16-byte row:
           8   field name, padded with zero bytes
           4   length of the value
           4   zero
           ..  the value, padded with zero bytes to the next row

    TYPE       "SD", "HD" or "HDsmall" (the size-reduced HD file)
    VERSION    the version of the program that patched the file, e.g. "3.0.0"
    NAME       the project's name (UTF-8)
    INSTRUCT   one byte for each instruction of the project, in order: the id
               of a standard instruction, or FF for any other

Converting such a file back into a project uses it to name the project and to
include the same standard instructions again.
"""

import os
import shutil
import struct
from collections import namedtuple

import instruction_editor as ie
import wzsound_data as wd

MAGIC = b"WZSPINFO"
LAYOUT_VERSION = 1
ROW = 16
MAX_BLOCK = 1 << 16

# The instructions shipped with the program.  These ids are written into
# patched files: never change one or use it again.  A new standard instruction
# gets the next free id.
STANDARD_INSTRUCTIONS = {
    0x01: "Link Sound Effects",
    0x02: "Music And Jingles",
    0x03: "Weapon Item Sfx",
    0x04: "Loftwing Sound Effects",
    0x05: "Zelda Voice",
    0x06: "Groose Voice",
    0x07: "Fledge Voice",
    0x08: "Pipit Voice",
    0x09: "Karane Voice",
    0x0A: "Orielle Voice",
    0x0B: "Kina Voice",
    0x0C: "Kukiel Voice",
    0x0D: "Wryna Voice",
    0x0E: "Beedle Voice",
}
# An instruction that is not a standard one: the user's own, or a standard
# one that was edited.
CUSTOM_INSTRUCTION = 0xFF


class ProjectInfo(namedtuple("ProjectInfo", "kind version name instruction_ids")):
    """What a patched WZSound says about its project."""

    @property
    def standard_names(self):
        """The standard instructions the project had, in its order."""
        names = []
        for number in self.instruction_ids:
            name = STANDARD_INSTRUCTIONS.get(number)
            if name and name not in names:
                names.append(name)
        return names

    @property
    def has_custom(self):
        """Whether the project had instructions that are not standard ones (or
        standard ones this version of the program does not know)."""
        return any(number not in STANDARD_INSTRUCTIONS for number in self.instruction_ids)


def program_version():
    try:
        from version import VERSION
    except ImportError:
        return ""
    return str(VERSION)


# ---- the block ------------------------------------------------------------ #

def _padded(data):
    return data + bytes(-len(data) % ROW)


def build_block(kind, version, name, instruction_ids):
    fields = (("TYPE", kind.encode("ascii")), ("VERSION", version.encode("ascii", "replace")),
              ("NAME", name.encode("utf-8")), ("INSTRUCT", bytes(instruction_ids)))
    body = b"".join(tag.encode("ascii").ljust(8, b"\0") + struct.pack(">II", len(value), 0) + _padded(value)
                    for tag, value in fields)
    return MAGIC + struct.pack(">II", ROW + len(body), LAYOUT_VERSION) + body


def parse_block(block):
    """The ``ProjectInfo`` in ``block``, or ``None`` when it is not one."""
    if len(block) < ROW or block[:8] != MAGIC:
        return None
    length, layout = struct.unpack_from(">II", block, 8)
    if layout != LAYOUT_VERSION or length > len(block) or length % ROW:
        return None
    fields = {}
    position = ROW
    while position + ROW <= length:
        tag = block[position:position + 8].rstrip(b"\0").decode("ascii", "replace")
        size = struct.unpack_from(">I", block, position + 8)[0]
        position += ROW
        if position + size > length:
            return None
        fields[tag] = block[position:position + size]
        position += size + (-size % ROW)
    if not {"TYPE", "VERSION", "NAME", "INSTRUCT"} <= set(fields):
        return None
    return ProjectInfo(fields["TYPE"].decode("ascii", "replace"), fields["VERSION"].decode("ascii", "replace"),
                       fields["NAME"].decode("utf-8", "replace"), list(fields["INSTRUCT"]))


def _archive_end(handle):
    """Where the archive in the open file ends, or ``None`` if it is not an RSAR."""
    handle.seek(0)
    head = handle.read(12)
    if len(head) < 12 or head[:4] != b"RSAR":
        return None
    return struct.unpack_from(">I", head, 8)[0]


def write(path, kind, version, name, instruction_ids):
    """Put the block after the archive in ``path`` (replacing one that is there).
    Returns whether the file is an archive it could be added to."""
    with open(path, "r+b") as handle:
        end = _archive_end(handle)
        handle.seek(0, os.SEEK_END)
        if end is None or end > handle.tell():
            return False
        handle.seek(end)
        handle.truncate()
        handle.write(build_block(kind, version, name, instruction_ids))
    return True


def read(path):
    """The ``ProjectInfo`` after the archive in ``path``, or ``None``."""
    try:
        with open(path, "rb") as handle:
            end = _archive_end(handle)
            if end is None:
                return None
            handle.seek(end)
            return parse_block(handle.read(MAX_BLOCK))
    except OSError:
        return None


# ---- instructions --------------------------------------------------------- #

def _instruction_file(root, name):
    return os.path.join(root, ie.INSTRUCTIONS_DIR, str(name).strip().replace(" ", "_") + ".yaml")


def _sounds(root, names, version=ie.TABLE_VERSION):
    """The sounds (by content) the instructions ``names`` under ``root`` select."""
    selected = ie.merged_instructions(root, names, True)
    return {entry["rwav_data_hash"] for _key, _sid, entry, _demo in wd._iter_selections(selected, version)}


def _read(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def _is_shipped(working_directory, name):
    """Whether the instruction ``name`` still selects the sounds of the copy
    shipped with the program."""
    shipped_root = wd.data_root()
    own, shipped = _read(_instruction_file(working_directory, name)), _read(_instruction_file(shipped_root, name))
    if own is None or shipped is None:
        return False
    if own == shipped:
        return True
    try:
        return _sounds(working_directory, [name]) == _sounds(shipped_root, [name])
    except Exception:
        return False


def instruction_ids(working_directory, names):
    """The byte that stands for each of a project's instructions.

    An instruction counts as standard when it has the name of one and still
    selects the sounds of the copy shipped with the program; anything else
    is ``CUSTOM_INSTRUCTION``.
    """
    numbers = {name.lower(): number for number, name in STANDARD_INSTRUCTIONS.items()}
    result = []
    for name in names:
        number = numbers.get(str(name).strip().replace("_", " ").lower())
        if number is not None and not _is_shipped(working_directory, name):
            number = None
        result.append(CUSTOM_INSTRUCTION if number is None else number)
    return result


def split_changed(version, working_directory, info, changed, changed_demo):
    """Divide the changed sounds of a file between the standard instructions its
    project had and the rest.

    ``changed`` and ``changed_demo`` are what ``wd.diff_changed_keys_by_hash`` and
    ``wd.diff_changed_demo_keys`` found.  Returns ``(names, changed,
    changed_demo)``: the standard instructions to include, and the changed
    sounds none of them selects (a sound counts as selected when any copy of
    it is).
    """
    names = []
    for name in info.standard_names:
        own = _instruction_file(working_directory, name)
        if not os.path.isfile(own):
            shipped = _instruction_file(wd.data_root(), name)
            if not os.path.isfile(shipped):
                continue
            os.makedirs(os.path.dirname(own), exist_ok=True)
            shutil.copyfile(shipped, own)       # a standard instruction that went missing
        names.append(name)

    covered = _sounds(working_directory, names, version)

    def uncovered(key):
        found = wd.resolve_key_ids(version, key)
        return not found or found[0][1]["rwav_data_hash"] not in covered

    rest = [(index, audio) for index, audio in changed
            if uncovered({"kind": "wz", "wzprogram_index": index, "rwav_audio_number": audio})]
    rest_demo = [(demo, rank, audio) for demo, rank, audio in changed_demo
                 if uncovered({"kind": "demo", "demo_name": demo, "rank": rank, "rwav_audio_number": audio})]
    return names, rest, rest_demo
