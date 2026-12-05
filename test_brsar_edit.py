"""Self-contained tests for the BRSAR rebuild primitives (no real game file)."""

import math
import struct

import brsar_edit as be
import rwav_converter as rc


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


def test_adpcm_nibble_addresses():
    # (sample index, nibble address); the first four are header values read
    # from the retail SD WZSound, the last is a frame-boundary sample count.
    for sample, nibble in ((0, 2), (16294, 18622), (47694, 54508), (119473, 136541), (28, 34)):
        assert rc.nibbles_from_samples(sample) == nibble, (sample, nibble)
        assert rc.samples_from_nibbles(nibble) == sample, (sample, nibble)


def _build_adpcm(looped, loop_start, num_samples=28):
    samples = [int(8000 * math.sin(i / 3)) for i in range(num_samples)]
    sound = rc.RwavSound(encoding=rc.ENC_ADPCM, looped=looped, sample_rate=32000,
                         loop_start=loop_start, num_samples=num_samples)
    sound.channels.append(rc.ChannelData(samples=samples))
    rwav = rc.build_rwav(sound)

    wi = struct.unpack_from(">I", rwav, 0x10)[0] + 8
    table = struct.unpack_from(">I", rwav, wi + 0x10)[0]
    ci = wi + struct.unpack_from(">I", rwav, wi + table)[0]
    data_offset, adpcm_offset = struct.unpack_from(">II", rwav, ci)
    ai = wi + adpcm_offset
    ps, _yn1, _yn2, lps, lyn1, lyn2 = struct.unpack_from(">6h", rwav, ai + 0x22)
    data_start = struct.unpack_from(">I", rwav, 0x18)[0] + 8 + data_offset
    return dict(
        rwav=rwav,
        loop_field=struct.unpack_from(">I", rwav, wi + 8)[0],
        end_field=struct.unpack_from(">I", rwav, wi + 0x0C)[0],
        volumes=struct.unpack_from(">4I", rwav, ci + 8),
        ps=ps, lps=lps, lyn=(lyn1, lyn2),
        blob=rwav[data_start:],
    )


def test_build_rwav_adpcm_header_matches_retail_layout():
    plain = _build_adpcm(looped=0, loop_start=0)
    assert plain["loop_field"] == 2                      # address of sample 0
    assert plain["end_field"] == 34                      # 28 samples -> frame 2, +2
    assert plain["volumes"] == (0x01000000,) * 4
    assert (plain["lps"], plain["lyn"]) == (plain["ps"], (0, 0))
    # 28 samples is exactly two frames; the frame the end address points into
    # must still exist.
    data_len = struct.unpack_from(">I", plain["rwav"], 0x1C)[0]
    assert data_len - 8 >= 3 * rc.BYTES_PER_FRAME

    from_zero = _build_adpcm(looped=1, loop_start=0)
    assert from_zero["loop_field"] == 2
    assert (from_zero["lps"], from_zero["lyn"]) == (from_zero["ps"], (0, 0))

    mid = _build_adpcm(looped=1, loop_start=17)
    assert mid["loop_field"] == 16 + 3 + 2               # frame 1, sample 3
    decoded = rc.read_rwav(mid["rwav"])
    assert decoded.loop_start == 17
    recon = decoded.channels[0].samples
    assert mid["lps"] == mid["blob"][rc.BYTES_PER_FRAME]  # header of the loop frame
    assert mid["lyn"] == (recon[16], recon[15])


def test_adpcm_encoder_stays_within_retail_limits():
    # A full-scale square wave pushes the scale up; a pure tone pulls the fitted
    # predictor onto the stability limit.
    samples = [30000 if (i // 3) % 2 else -30000 for i in range(280)]
    samples += [int(12000 * math.sin(i * 0.09)) for i in range(560)]
    coefs = rc.compute_coefficients(samples)
    for k in range(8):
        radius = rc._pole_radius(coefs[2 * k] / 2048, coefs[2 * k + 1] / 2048)
        assert radius <= rc.MAX_POLE_RADIUS + 0.002, (k, coefs[2 * k], coefs[2 * k + 1], radius)
    blob, _ = rc.encode_dsp_adpcm(samples, coefs)
    assert max(blob[i] & 0x0F for i in range(0, len(blob), rc.BYTES_PER_FRAME)) <= rc.MAX_SCALE


if __name__ == "__main__":
    test_pad_rwav()
    test_build_rwar_layout()
    test_build_rwar_single()
    test_adpcm_nibble_addresses()
    test_build_rwav_adpcm_header_matches_retail_layout()
    test_adpcm_encoder_stays_within_retail_limits()
    print("ALL BRSAR EDIT TESTS PASSED")
