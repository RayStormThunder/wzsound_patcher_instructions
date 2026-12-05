"""Self-contained tests for the BRSAR rebuild primitives (no real game file)."""

import struct

import brsar_edit as be


def _fake_rwav(size, fill):
    """A minimal RWAV: magic + header with size field, padded to ``size``."""
    assert size >= 0x20
    buf = bytearray(b"\x00" * size)
    buf[0:4] = be.RWAV_MAGIC
    struct.pack_into(">HH", buf, 4, 0xFEFF, 0x0102)
    struct.pack_into(">I", buf, 8, size)
    for i in range(0x20, size):
        buf[i] = fill
    return bytes(buf)


def test_pad_rwav():
    raw = _fake_rwav(0x30, 0x11)[:0x2A]  # unaligned length 0x2A
    padded = be._pad_rwav(raw)
    assert len(padded) == 0x40, hex(len(padded))          # padded up to 0x20 multiple
    assert struct.unpack_from(">I", padded, 8)[0] == 0x40  # size field updated
    # Content preserved except the 4-byte size field at 0x08.
    assert padded[:8] == raw[:8]
    assert padded[12:len(raw)] == raw[12:]
    assert padded[len(raw):] == b"\x00" * (0x40 - len(raw))


def test_build_rwar_layout():
    rwavs = [_fake_rwav(0x40, 1), _fake_rwav(0x80, 2), _fake_rwav(0x60, 3)]
    rwar = be.build_rwar(rwavs)

    assert rwar[:4] == be.RWAR_MAGIC
    size = struct.unpack_from(">I", rwar, 8)[0]
    assert size == len(rwar)

    nblocks = struct.unpack_from(">H", rwar, 0x0E)[0]
    assert nblocks == 2
    tabl_off, tabl_len = struct.unpack_from(">II", rwar, 0x10)
    data_off, data_len = struct.unpack_from(">II", rwar, 0x18)
    assert tabl_off == 0x20
    assert data_off == 0x20 + tabl_len
    assert rwar[tabl_off:tabl_off + 4] == be.TABL_MAGIC
    assert rwar[data_off:data_off + 4] == be.DATA_MAGIC

    count = struct.unpack_from(">I", rwar, tabl_off + 8)[0]
    assert count == len(rwavs)

    # Walk TABL; every entry must land on its RWAV, sizes must match, 0x20-aligned.
    data_base = data_off
    expect_off = 0x20
    for i, w in enumerate(rwavs):
        ep = tabl_off + 0xC + i * 12
        _, off, sz = struct.unpack_from(">III", rwar, ep)
        assert off == expect_off, (i, hex(off), hex(expect_off))
        assert sz == len(w)
        assert off % be.ALIGN == 0
        abs_pos = data_base + off
        assert rwar[abs_pos:abs_pos + len(w)] == w
        expect_off += len(w)

    # No gaps: data block exactly spans header-pad + all rwavs.
    assert data_len == 0x20 + sum(len(w) for w in rwavs)


def test_build_rwar_single():
    w = _fake_rwav(0x73F80, 7)
    rwar = be.build_rwar([w])
    # Mirrors the real group0 geometry: 0x20 hdr + 0x20 TABL + (0x20 + size) DATA.
    assert len(rwar) == 0x20 + 0x20 + 0x20 + 0x73F80


if __name__ == "__main__":
    test_pad_rwav()
    test_build_rwar_layout()
    test_build_rwar_single()
    print("ALL BRSAR EDIT TESTS PASSED")
