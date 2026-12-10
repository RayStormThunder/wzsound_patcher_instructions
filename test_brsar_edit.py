"""Self-contained tests for the BRSAR rebuild primitives (no real game file)."""

import hashlib
import math
import os
import struct
import tempfile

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


def test_adpcm_encoder_output_is_pinned():
    # The hd_small values in Data/ are this encoder's output for the HD sounds.
    # If this fails the encoder now produces different bytes: rebuild them with
    # build_sound_tables.py, then update the hash below.
    samples = [abs((i * 37) % 4000 - 2000) * 8 - 8000 + (i * 7919) % 601 - 300 for i in range(700)]
    sound = rc.RwavSound(encoding=rc.ENC_ADPCM, looped=1, sample_rate=32000,
                         loop_start=123, num_samples=len(samples))
    sound.channels.append(rc.ChannelData(samples=samples))
    assert hashlib.blake2b(rc.build_rwav(sound), digest_size=8).hexdigest() == "a7182e83c423129d"


def test_encoding_many_sounds_together_matches_one_by_one():
    # Lengths around frame boundaries, a clipping square wave, silence, and two
    # sounds long enough to outlast the rest and finish in the plain loop.
    lengths = [14, 15, 27, 28, 29, 139, 140, 141, 400, 999, 1000, 3000, 9000]
    jobs = []
    for n, length in enumerate(lengths):
        if n % 4 == 0:
            samples = [30000 if (i // 3) % 2 else -30000 for i in range(length)]
        elif n % 4 == 1:
            samples = [0] * length
        else:
            samples = [int(11000 * math.sin(i * (0.05 + 0.11 * n))) + (i * 7919) % 401 - 200 for i in range(length)]
        jobs.append((samples, rc.compute_coefficients(samples)))
    assert len(jobs) > rc.LOCKSTEP_MIN_JOBS
    assert rc.encode_dsp_adpcm_many(jobs) == [rc.encode_dsp_adpcm(samples, coefs) for samples, coefs in jobs]


def _fake_brsar(groups):
    """Build a minimal RSAR.  ``groups`` is a list of groups, each a list of
    archives, each a list of RWAV bytes.  Two file entries share the first
    archive of every group; the other archives have one file each."""
    ctrl = 0x01000000
    info = bytearray(0x34)                       # 6 collection refs + an empty list at 0x30

    def ref(pos, target):
        struct.pack_into(">II", info, pos, ctrl, target)

    def alloc(size):
        info.extend(bytes(size))
        return len(info) - size

    for i in range(6):
        ref(i * 8, 0x30)

    groups_list = alloc(4 + 8 * len(groups))
    struct.pack_into(">I", info, groups_list, len(groups))
    ref(4 * 8, groups_list)

    body = bytearray()
    file_data_lengths = []
    placements = []
    for gi, archives in enumerate(groups):
        ghead = alloc(0x28)
        ref(groups_list + 4 + gi * 8, ghead)
        rwars = [be.build_rwar(archive) for archive in archives]
        entries = []
        pos = 0
        for ai, rwar in enumerate(rwars):
            entries.extend([(pos, len(rwar))] * (2 if ai == 0 else 1))
            pos += len(rwar)
        entry_list = alloc(4 + 8 * len(entries))
        struct.pack_into(">I", info, entry_list, len(entries))
        struct.pack_into(">II", info, ghead + 0x20, ctrl, entry_list)
        for ei, (data_offset, data_length) in enumerate(entries):
            entry = alloc(0x18)
            ref(entry_list + 4 + ei * 8, entry)
            struct.pack_into(">5i", info, entry, len(file_data_lengths), 0, 0x20, data_offset, data_length)
            file_data_lengths.append(data_length)
        struct.pack_into(">ii", info, ghead, gi, -1)
        header_at = len(body)
        body += b"RWSD" + bytes(0x1C)
        placements.append((ghead, header_at, len(body), pos))
        body += b"".join(rwars)

    files_list = alloc(4 + 8 * len(file_data_lengths))
    struct.pack_into(">I", info, files_list, len(file_data_lengths))
    ref(3 * 8, files_list)
    for fi, data_length in enumerate(file_data_lengths):
        file_header = alloc(0x1C)
        ref(files_list + 4 + fi * 8, file_header)
        struct.pack_into(">IIi", info, file_header, 0x20, data_length, -1)

    info.extend(bytes(-(len(info) + 8) % 0x20))
    symb = b"SYMB" + struct.pack(">I", 0x20) + bytes(0x18)
    info_length = 8 + len(info)
    file_offset = 0x40 + len(symb) + info_length
    for ghead, header_at, data_at, data_length in placements:
        struct.pack_into(">4i", info, ghead + 0x10, file_offset + 0x20 + header_at, 0x20,
                         file_offset + 0x20 + data_at, data_length)
    file_length = 0x20 + len(body)
    header = struct.pack(">4sHHIHH", be.RSAR_MAGIC, 0xFEFF, 0x0104, file_offset + file_length, 0x40, 3)
    header += struct.pack(">6I", 0x40, len(symb), 0x40 + len(symb), info_length, file_offset, file_length)
    header += bytes(0x40 - len(header))
    return (header + symb + b"INFO" + struct.pack(">I", info_length) + bytes(info)
            + b"FILE" + struct.pack(">I", file_length) + bytes(0x18) + bytes(body))


def _read_sounds(path):
    reader = be.BrsarReader(path)
    with open(path, "rb") as handle:
        out = []
        for found in reader.all_rwavs():
            handle.seek(found.abs_offset)
            out.append(handle.read(found.size))
    return out


def test_rebuild_resizes_sounds_in_any_archive():
    sounds = [_fake_rwav(0x40, i + 1) for i in range(6)]
    # Group 1 holds three archives back to back, the first of them empty.
    groups = [[sounds[0:2]], [[], sounds[2:3], sounds[3:6]]]
    with tempfile.TemporaryDirectory() as root:
        src = os.path.join(root, "src.brsar")
        out = os.path.join(root, "out.brsar")
        with open(src, "wb") as handle:
            handle.write(_fake_brsar(groups))
        refs = be.BrsarReader(src).all_rwavs()
        assert _read_sounds(src) == sounds

        # Replacing a sound with itself reproduces the file exactly.
        be.rebuild_with_replacement(src, out, {refs[4].abs_offset: sounds[4]})
        with open(src, "rb") as a, open(out, "rb") as b:
            assert a.read() == b.read()

        smaller, bigger = _fake_rwav(0x20, 8), _fake_rwav(0xA0, 9)
        be.rebuild_with_replacement(src, out, {refs[0].abs_offset: smaller, refs[4].abs_offset: bigger})
        assert _read_sounds(out) == [smaller, sounds[1], sounds[2], sounds[3], bigger, sounds[5]]

        rebuilt = be.BrsarReader(out)
        assert rebuilt.header.file_size == os.path.getsize(out)
        for gi in range(2):
            group = rebuilt.group(gi)
            segments = rebuilt.group_segments(group)
            assert segments[0][0] == 0
            assert all(a[0] + a[1] == b[0] for a, b in zip(segments, segments[1:]))
            assert segments[-1][0] + segments[-1][1] == group.wave_data_length
            # File headers that recorded their archive's length still do.
            for entry in group.entries:
                fpos = rebuilt.file_header_pos(entry["file_id"])
                assert struct.unpack_from(">I", rebuilt.info, fpos + 4)[0] == entry["data_length"]
        # Both files sharing group 0's archive follow its new size.
        assert len({(e["data_offset"], e["data_length"]) for e in rebuilt.group(0).entries}) == 1


if __name__ == "__main__":
    test_pad_rwav()
    test_build_rwar_layout()
    test_build_rwar_single()
    test_adpcm_nibble_addresses()
    test_build_rwav_adpcm_header_matches_retail_layout()
    test_adpcm_encoder_stays_within_retail_limits()
    test_adpcm_encoder_output_is_pinned()
    test_encoding_many_sounds_together_matches_one_by_one()
    test_rebuild_resizes_sounds_in_any_archive()
    print("ALL BRSAR EDIT TESTS PASSED")
