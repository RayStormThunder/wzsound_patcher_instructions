"""Structural BRSAR (RSAR) parser - foundation for variable-size editing.

This module parses the nested RSAR -> INFO(Groups) -> FILE(RWSD/RWAR -> TABL ->
RWAV) structure so individual RWAV sounds can be located by the exact chain of
offset tables that must be updated when a sound is resized.

Layout (big-endian throughout), validated against the real SD/HD WZSound.brsar:

    RSAR header (0x40)
      SYMB block
      INFO block
        RuintCollection (6 fixed ruints, relative to INFO+8):
          0 Sounds  1 Banks  2 PlayerInfo  3 Files  4 Groups  5 Footer
        Groups: RuintList -> INFOGroupHeader(0x28) each:
          _stringId @0x00
          _entryNum @0x04
          _extFilePathRef @0x08  (ruint, 8 bytes)
          _headerOffset @0x10    (absolute from RSAR file -> RWSD header block)
          _headerLength @0x14
          _waveDataOffset @0x18  (absolute from RSAR file -> RWAR data block)
          _waveDataLength @0x1C
          _listOffset @0x20      (ruint -> RuintList of INFOGroupEntry 0x18)
      FILE block (0x20 header, then group header+data blocks)
        RWAR (0x20 header, 2 blocks: TABL, DATA)
          TABL (count, then [control u32, offset(rel to DATA data), size u32])
          DATA (0x08 header, then the RWAVs)

The TABL entry offset is relative to the DATA block's data start
(``rwar_offset + DATA_block_offset + 8``); confirmed to equal the data table's
absolute ``rwav_offset``.
"""

import struct
from dataclasses import dataclass, field
from typing import List, Optional

RSAR_MAGIC = b"RSAR"
INFO_MAGIC = b"INFO"
FILE_MAGIC = b"FILE"
RWAR_MAGIC = b"RWAR"
TABL_MAGIC = b"TABL"
DATA_MAGIC = b"DATA"
RWAV_MAGIC = b"RWAV"


def _u16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def _u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def _i32(b, o):
    return struct.unpack_from(">i", b, o)[0]


@dataclass
class RsarHeader:
    version: int
    file_size: int
    symb_offset: int
    symb_length: int
    info_offset: int
    info_length: int
    file_offset: int
    file_length: int


@dataclass
class RwavRef:
    """One RWAV inside a group's RWAR, with the full offset chain to patch."""
    group_index: int
    rwav_index: int
    abs_offset: int          # absolute file offset of the RWAV ("RWAV" magic)
    size: int                # RWAV byte size
    rwar_offset: int         # absolute offset of the containing RWAR
    tabl_entry_pos: int      # absolute file offset of this TABL entry (8+ bytes in)


@dataclass
class GroupInfo:
    index: int
    string_id: int
    header_offset: int
    header_length: int
    wave_data_offset: int
    wave_data_length: int
    group_header_pos: int     # absolute file offset of the INFOGroupHeader struct
    entries: list = field(default_factory=list)


def parse_header(data: bytes) -> RsarHeader:
    if data[:4] != RSAR_MAGIC:
        raise ValueError("Not an RSAR file")
    version = _u16(data, 6)
    file_size = _u32(data, 8)
    symb_offset, symb_length = _u32(data, 0x10), _u32(data, 0x14)
    info_offset, info_length = _u32(data, 0x18), _u32(data, 0x1C)
    file_offset, file_length = _u32(data, 0x20), _u32(data, 0x24)
    return RsarHeader(version, file_size, symb_offset, symb_length,
                      info_offset, info_length, file_offset, file_length)


class BrsarReader:
    """Reads structural metadata from a BRSAR file (header + INFO + RWAR tables).

    The large FILE block is only touched via ``seek`` reads, so this works on
    the 600MB+ / 2GB WZSound files without loading them fully.
    """

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as handle:
            self.header = parse_header(handle.read(0x40))
            handle.seek(self.header.info_offset)
            self.info = handle.read(self.header.info_length)
        self._cb = 8  # RuintCollection base (INFO + 8); ruint offsets are relative to it

    def _ruint_target(self, pos):
        """Resolve a ruint at absolute INFO-array ``pos`` to an INFO-array index."""
        return self._cb + _u32(self.info, pos + 4)

    def _collection_entry(self, i):
        return self._ruint_target(self._cb + i * 8)

    def group_count(self):
        groups = self._collection_entry(4)
        return _i32(self.info, groups)

    def group(self, gi) -> GroupInfo:
        groups = self._collection_entry(4)
        gidx = self._cb + _u32(self.info, groups + 4 + gi * 8 + 4)
        g = GroupInfo(
            index=gi,
            string_id=_i32(self.info, gidx),
            header_offset=_i32(self.info, gidx + 0x10),
            header_length=_i32(self.info, gidx + 0x14),
            wave_data_offset=_i32(self.info, gidx + 0x18),
            wave_data_length=_i32(self.info, gidx + 0x1C),
            group_header_pos=self.header.info_offset + gidx,
        )
        list_idx = self._cb + _u32(self.info, gidx + 0x24)
        n = _i32(self.info, list_idx)
        for ei in range(n):
            eidx = self._cb + _u32(self.info, list_idx + 4 + ei * 8 + 4)
            g.entries.append(dict(
                pos=eidx,                       # INFO-array index of this INFOGroupEntry
                file_id=_i32(self.info, eidx),
                header_offset=_i32(self.info, eidx + 4),
                header_length=_i32(self.info, eidx + 8),
                data_offset=_i32(self.info, eidx + 0xC),
                data_length=_i32(self.info, eidx + 0x10),
            ))
        return g

    def iter_groups(self):
        for gi in range(self.group_count()):
            yield self.group(gi)

    def file_header_pos(self, file_id):
        """INFO-array index of the INFOFileHeader for ``file_id`` (or ``None``)."""
        files = self._collection_entry(3)
        if not 0 <= file_id < _i32(self.info, files):
            return None
        return self._cb + _u32(self.info, files + 4 + file_id * 8 + 4)

    def group_segments(self, group: GroupInfo):
        """Distinct RWAR archives of a group as ``(data_offset, data_length)``.

        Several files of a group may share one RWAR (same offset/length), and a
        group may also hold several RWARs back to back (the last WZSound group
        and every demo file do).
        """
        return sorted({(e["data_offset"], e["data_length"]) for e in group.entries if e["data_length"] > 0})

    def rwar_refs(self, group: GroupInfo, rwar: int, handle, first_index=0) -> List[RwavRef]:
        """Parse the TABL of the RWAR at absolute offset ``rwar``."""
        handle.seek(rwar)
        head = handle.read(0x40)
        if head[:4] != RWAR_MAGIC:
            return []
        nblocks = _u16(head, 0x0E)
        tabl_off = data_off = None
        for i in range(nblocks):
            bo = _u32(head, 0x10 + i * 8)
            handle.seek(rwar + bo)
            tag = handle.read(4)
            if tag == TABL_MAGIC:
                tabl_off = bo
            elif tag == DATA_MAGIC:
                data_off = bo
        if tabl_off is None or data_off is None:
            return []
        handle.seek(rwar + tabl_off)
        tabl = handle.read(0x10)
        count = _u32(tabl, 8)
        entries_pos = rwar + tabl_off + 0xC  # after magic(4)+len(4)+count(4)
        data_base = rwar + data_off       # TABL offsets are relative to DATA block start
        refs = []
        handle.seek(entries_pos)
        raw = handle.read(count * 12)
        for i in range(count):
            off = _u32(raw, i * 12 + 4)
            size = _u32(raw, i * 12 + 8)
            refs.append(RwavRef(
                group_index=group.index,
                rwav_index=first_index + i,
                abs_offset=data_base + off,
                size=size,
                rwar_offset=rwar,
                tabl_entry_pos=entries_pos + i * 12,
            ))
        return refs

    def rwar_rwavs(self, group: GroupInfo, handle) -> List[RwavRef]:
        """Every RWAV of a group, across all of its RWAR archives, in file order."""
        refs = []
        for data_offset, _length in self.group_segments(group):
            refs.extend(self.rwar_refs(group, group.wave_data_offset + data_offset, handle, len(refs)))
        return refs

    def all_rwavs(self) -> List[RwavRef]:
        """Every RWAV in the file, in structural (group, archive, table) order."""
        refs = []
        with open(self.path, "rb") as handle:
            for group in self.iter_groups():
                refs.extend(self.rwar_rwavs(group, handle))
        return refs


# --------------------------------------------------------------------------- #
# Variable-size rebuild                                                        #
# --------------------------------------------------------------------------- #

ALIGN = 0x20


def _align_up(n, a=ALIGN):
    return (n + a - 1) & ~(a - 1)


def _pad_rwav(raw: bytes) -> bytes:
    """Pad an RWAV to 0x20 and set its header size field to the padded length.

    Keeps the TABL-size == RWAV-header-size invariant the format relies on.
    """
    padded = _align_up(len(raw))
    buf = bytearray(raw)
    buf.extend(b"\x00" * (padded - len(raw)))
    struct.pack_into(">I", buf, 8, padded)   # RWAV header size field @0x08
    return bytes(buf)


def build_rwar(rwav_list: List[bytes]) -> bytes:
    """Build a complete RWAR archive from a list of (already padded) RWAVs.

    Layout: RWAR header (0x20) + TABL block + DATA block, where the first RWAV
    sits 0x20 into the DATA block (8-byte DATA header + 0x18 padding), and every
    RWAV is 0x20-aligned and packed with no gaps.
    """
    count = len(rwav_list)
    tabl_len = _align_up(0xC + count * 12)
    data_len = 0x20 + sum(len(w) for w in rwav_list)
    rwar_size = 0x20 + tabl_len + data_len

    out = bytearray()
    # RWAR header (0x20)
    out += RWAR_MAGIC
    out += struct.pack(">HHIHH", 0xFEFF, 0x0100, rwar_size, 0x20, 2)
    out += struct.pack(">II", 0x20, tabl_len)              # block0: TABL
    out += struct.pack(">II", 0x20 + tabl_len, data_len)   # block1: DATA

    # TABL block
    tabl = bytearray()
    tabl += TABL_MAGIC
    tabl += struct.pack(">II", tabl_len, count)
    cur = 0x20
    for w in rwav_list:
        tabl += struct.pack(">III", 0x01000000, cur, len(w))
        cur += len(w)
    tabl += b"\x00" * (tabl_len - len(tabl))
    out += tabl

    # DATA block: magic + len + 0x18 padding, then the RWAVs
    out += DATA_MAGIC
    out += struct.pack(">I", data_len)
    out += b"\x00" * 0x18
    for w in rwav_list:
        out += w
    return bytes(out)


def rebuild_with_replacement(src_path, out_path, replacements, progress_cb=None,
                             ignore_missing=False):
    """Rebuild a BRSAR with one or more RWAVs replaced by arbitrary-size data.

    ``replacements``: dict ``{abs_offset: new_rwav_bytes}`` where ``abs_offset``
    is the absolute file offset of the RWAV to replace (matches the data table's
    ``rwav_offset``) and ``new_rwav_bytes`` is a complete RWAV (any size; it is
    padded to 0x20 automatically).

    The whole FILE block is streamed region-by-region in offset order; only the
    RWARs that actually change are rebuilt in memory, so this handles the 2GB HD
    file without loading it fully.  All group/FILE/RSAR offsets and lengths are
    recomputed so the result is self-consistent.

    Returns the sorted list of replacement offsets that were NOT found.  With
    ``ignore_missing=False`` (default) a non-empty result raises ``ValueError``;
    with ``ignore_missing=True`` those offsets are simply left unapplied.
    """
    r = BrsarReader(src_path)
    groups = list(r.iter_groups())

    # Map each replacement offset to (group_index, rwav_index); figure out which
    # groups change and build their new RWAR bytes + new data length.
    remaining = dict(replacements)
    new_data_by_group = {}          # group_index -> new bytes of the group's data block
    new_segments_by_group = {}      # group_index -> {(old_off, old_len): (new_off, new_len)}

    with open(src_path, "rb") as handle:
        for g in groups:
            segments = [(seg, r.rwar_refs(g, g.wave_data_offset + seg[0], handle))
                        for seg in r.group_segments(g)]
            if not any(ref.abs_offset in remaining for _seg, refs in segments for ref in refs):
                continue
            # The archives must tile the group's data block exactly.
            pos = 0
            for (off, length), _refs in segments:
                if off != pos:
                    pos = -1
                    break
                pos = off + length
            if pos != g.wave_data_length:
                continue

            parts = []
            mapping = {}
            new_pos = 0
            for (off, length), refs in segments:
                if any(ref.abs_offset in remaining for ref in refs):
                    rwav_list = []
                    for ref in refs:
                        if ref.abs_offset in remaining:
                            rwav_list.append(_pad_rwav(remaining.pop(ref.abs_offset)))
                        else:
                            handle.seek(ref.abs_offset)
                            rwav_list.append(handle.read(ref.size))
                    part = build_rwar(rwav_list)
                else:
                    handle.seek(g.wave_data_offset + off)
                    part = handle.read(length)
                mapping[(off, length)] = (new_pos, len(part))
                parts.append(part)
                new_pos += len(part)
            new_data_by_group[g.index] = b"".join(parts)
            new_segments_by_group[g.index] = mapping

    if remaining:
        if not ignore_missing:
            raise ValueError(f"replacement offsets not found: {sorted(remaining)}")
    missing = sorted(remaining)

    # Walk all FILE regions in offset order, assigning new offsets.
    regions = []  # (orig_offset, orig_length, kind, group_index)
    for g in groups:
        regions.append((g.header_offset, g.header_length, "H", g.index))
        regions.append((g.wave_data_offset, g.wave_data_length, "D", g.index))
    regions.sort()

    file_data_start = r.header.file_offset + 0x20
    new_header_off = {}
    new_wave_off = {}
    new_regions = []  # (orig_offset, orig_length, kind, group_index, new_length)
    pos = file_data_start
    for off, length, kind, gi in regions:
        if kind == "H":
            new_len = length
            new_header_off[gi] = pos
        else:
            new_len = len(new_data_by_group[gi]) if gi in new_data_by_group else length
            new_wave_off[gi] = pos
        new_regions.append((off, length, kind, gi, new_len))
        pos += new_len
    new_file_data_len = pos - file_data_start
    new_file_block_len = 0x20 + new_file_data_len

    # Patch a copy of INFO with the recomputed group offsets/lengths.
    info = bytearray(r.info)
    base = r.header.info_offset
    for g in groups:
        gidx = g.group_header_pos - base
        struct.pack_into(">i", info, gidx + 0x10, new_header_off[g.index])
        struct.pack_into(">i", info, gidx + 0x18, new_wave_off[g.index])
        if g.index in new_data_by_group:
            struct.pack_into(">i", info, gidx + 0x1C, len(new_data_by_group[g.index]))
            mapping = new_segments_by_group[g.index]
            for e in g.entries:
                if e["data_length"] > 0:
                    new_off, new_len = mapping[(e["data_offset"], e["data_length"])]
                    struct.pack_into(">i", info, e["pos"] + 0x0C, new_off)
                    struct.pack_into(">i", info, e["pos"] + 0x10, new_len)
                    # A file that owns its whole archive records the same length
                    # in its file header; keep the two in step.
                    fpos = r.file_header_pos(e["file_id"])
                    if fpos is not None and _u32(r.info, fpos + 4) == e["data_length"]:
                        struct.pack_into(">I", info, fpos + 4, new_len)

    # New RSAR header: SYMB and INFO are unchanged in size; only FILE grows.
    new_total = r.header.file_offset + new_file_block_len
    with open(src_path, "rb") as src:
        header = bytearray(src.read(0x40))
        struct.pack_into(">I", header, 8, new_total)              # total file size
        struct.pack_into(">I", header, 0x24, new_file_block_len)  # FILE length

        with open(out_path, "wb") as out:
            out.write(header)
            # SYMB (copied verbatim)
            src.seek(r.header.symb_offset)
            _copy_stream(src, out, r.header.symb_length)
            # INFO (modified)
            out.write(info)
            # FILE header (0x20) with new length
            src.seek(r.header.file_offset)
            file_hdr = bytearray(src.read(0x20))
            struct.pack_into(">I", file_hdr, 4, new_file_block_len)
            out.write(file_hdr)
            # FILE data: stream each region in order
            total = len(new_regions) or 1
            for i, (off, length, kind, gi, new_len) in enumerate(new_regions):
                if kind == "D" and gi in new_data_by_group:
                    out.write(new_data_by_group[gi])
                else:
                    src.seek(off)
                    _copy_stream(src, out, length)
                if progress_cb and i % 64 == 0:
                    progress_cb(i, total)
            if progress_cb:
                progress_cb(total, total)
    return missing


def _copy_stream(src, dst, length, chunk=1 << 20):
    while length > 0:
        n = min(chunk, length)
        buf = src.read(n)
        if not buf:
            break
        dst.write(buf)
        length -= len(buf)
