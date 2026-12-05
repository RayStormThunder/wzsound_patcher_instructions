"""Round-trip tests for wzsound_data using synthetic sound tables and .brsar files.

Run with: python test_wzsound_data.py
"""

import os
import struct
import tempfile

import wzsound_data as wd


def _rwav(payload_len: int, fill: bytes) -> bytes:
    """Build a minimal RWAV chunk of exactly payload_len bytes."""
    body = (fill * payload_len)[: payload_len - 12]
    chunk = b"RWAV" + struct.pack(">I", 0xFEFF0102) + struct.pack(">I", payload_len) + body
    assert len(chunk) == payload_len
    return chunk


def _write_table(path: str, sounds: dict):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("SOUNDS = {\n")
        for sid, entry in sounds.items():
            handle.write(f"    {sid}: {{\n")
            for key, value in entry.items():
                handle.write(f"        {key!r}: {value!r},\n")
            handle.write("    },\n")
        handle.write("}\n")


def _reset_caches():
    wd.load_wzsound_table.cache_clear()
    wd.load_demo_table.cache_clear()
    wd._wz_index.cache_clear()
    wd._demo_index.cache_clear()
    wd._wz_program_index.cache_clear()
    wd._demo_rwsd_index.cache_clear()


def build_fixture(root: str):
    os.makedirs(os.path.join(root, "DataSD", "demo"))
    os.makedirs(os.path.join(root, "DataHD", "demo"))

    # --- SD WZSound: two logical sounds, sound A duplicated at 2 offsets. ---
    # Layout: A@0x20 (0x40 bytes) copy A@0x60, B@0xA0 (0x30 bytes)
    sd_sounds = {
        0: dict(sound_name="A", format="rwsd", rwsd_index=10, wzprogram_index=5,
                rwav_audio_number=0, rwav_offset="0x20", rwav_size=0x40,
                rwav_data_hash="aaaa", rwav_hash_matches=[1]),
        1: dict(sound_name=None, format="rbnk", rwsd_index=99, wzprogram_index=200,
                rwav_audio_number=3, rwav_offset="0x60", rwav_size=0x40,
                rwav_data_hash="aaaa", rwav_hash_matches=[0]),
        2: dict(sound_name="B", format="rwsd", rwsd_index=10, wzprogram_index=5,
                rwav_audio_number=1, rwav_offset="0xA0", rwav_size=0x30,
                rwav_data_hash="bbbb", rwav_hash_matches=[]),
    }
    _write_table(os.path.join(root, "DataSD", "WZSound_sounds.py"), sd_sounds)

    sd_buf = bytearray(0x100)
    sd_buf[0x20:0x60] = _rwav(0x40, b"\xA1")
    sd_buf[0x60:0xA0] = _rwav(0x40, b"\xA1")   # identical copy of A
    sd_buf[0xA0:0xD0] = _rwav(0x30, b"\xB2")

    # --- HD WZSound: same identities, different (larger) offsets/sizes. ---
    hd_sounds = {
        0: dict(sound_name="A", format="rwsd", rwsd_index=11, wzprogram_index=5,
                rwav_audio_number=0, rwav_offset="0x40", rwav_size=0x50,
                rwav_data_hash="cccc", rwav_hash_matches=[1]),
        1: dict(sound_name=None, format="rbnk", rwsd_index=120, wzprogram_index=200,
                rwav_audio_number=3, rwav_offset="0x90", rwav_size=0x50,
                rwav_data_hash="cccc", rwav_hash_matches=[0]),
        2: dict(sound_name="B", format="rwsd", rwsd_index=11, wzprogram_index=5,
                rwav_audio_number=1, rwav_offset="0xE0", rwav_size=0x40,
                rwav_data_hash="dddd", rwav_hash_matches=[]),
    }
    _write_table(os.path.join(root, "DataHD", "WZSound_sounds.py"), hd_sounds)

    hd_buf = bytearray(0x140)
    hd_buf[0x40:0x90] = _rwav(0x50, b"\xC3")
    hd_buf[0x90:0xE0] = _rwav(0x50, b"\xC3")
    hd_buf[0xE0:0x120] = _rwav(0x40, b"\xD4")

    # --- Demo table (SD + HD), rwsd sub-tables [0, 1]. ---
    demo_sd = {
        0: dict(sound_name=None, format="rwsd", rwsd_index=0, wzprogram_index=0,
                rwav_audio_number=0, rwav_offset="0x20", rwav_size=0x20,
                rwav_data_hash="e1", rwav_hash_matches=[]),
        1: dict(sound_name=None, format="rwsd", rwsd_index=1, wzprogram_index=1,
                rwav_audio_number=0, rwav_offset="0x40", rwav_size=0x20,
                rwav_data_hash="e2", rwav_hash_matches=[]),
    }
    _write_table(os.path.join(root, "DataSD", "demo", "Demo01_01_sounds.py"), demo_sd)
    _write_table(os.path.join(root, "DataHD", "demo", "Demo01_01_sounds.py"), demo_sd)

    demo_buf = bytearray(0x80)
    demo_buf[0x20:0x40] = _rwav(0x20, b"\xE1")
    demo_buf[0x40:0x60] = _rwav(0x20, b"\xE2")

    return sd_buf, hd_buf, demo_buf


def main():
    with tempfile.TemporaryDirectory() as root:
        sd_buf, hd_buf, demo_buf = build_fixture(root)
        wd.data_root = lambda: root  # redirect table lookups
        _reset_caches()

        program = os.path.join(root, "ProgramData")
        demo_dir = os.path.join(program, "demo")
        os.makedirs(demo_dir)
        sd_path = os.path.join(program, "WZSound.brsar")
        hd_path = os.path.join(program, "WZSoundHD.brsar")
        with open(sd_path, "wb") as f:
            f.write(sd_buf)
        with open(hd_path, "wb") as f:
            f.write(hd_buf)
        with open(os.path.join(demo_dir, "Demo01_01.brsar"), "wb") as f:
            f.write(demo_buf)

        instructions = {
            "Index_005": ["All"],        # sound A (audio 0) + sound B (audio 1)
            "Demo01_01_000": [0],        # demo rwsd 0
            "Demo01_01_001": [0],        # demo rwsd 1
        }

        out = os.path.join(root, "Unmod")
        manifest = wd.extract_unmodified("SD", instructions, sd_path, demo_dir, out)

        files = sorted(f for f in os.listdir(out) if f.endswith(".rwav"))
        print("Extracted:", files)
        # A and B both under wzprogram 5; plus two demo files.
        assert "Audio_0005_0000.rwav" in files, files
        assert "Audio_0005_0001.rwav" in files, files
        assert "Demo01_01_00_0000.rwav" in files, files
        assert "Demo01_01_01_0000.rwav" in files, files

        # Extracted A must be the real RWAV bytes at 0x20.
        with open(os.path.join(out, "Audio_0005_0000.rwav"), "rb") as f:
            assert f.read() == bytes(sd_buf[0x20:0x60])

        # --- Simulate editing: shrink A, keep B same size, oversize demo. ---
        mod = os.path.join(root, "Mod")
        os.makedirs(mod)
        new_a = _rwav(0x30, b"\x11")       # smaller than 0x40 -> allowed
        with open(os.path.join(mod, "Audio_0005_0000.rwav"), "wb") as f:
            f.write(new_a)
        big_b = _rwav(0x80, b"\x22")        # larger than 0x30 -> rejected
        with open(os.path.join(mod, "Audio_0005_0001.rwav"), "wb") as f:
            f.write(big_b)

        # --- Patch SD ---
        sd_out = os.path.join(root, "outSD", "WZSound.brsar")
        summary = wd.patch_version("SD", mod, manifest, sd_path, demo_dir, sd_out,
                                   out_demo_dir=os.path.join(root, "outSD", "demo"))
        print("SD summary:", summary)
        with open(sd_out, "rb") as f:
            patched = f.read()
        # A written at both 0x20 and its hash-match copy 0x60, zero padded.
        assert patched[0x20:0x20 + len(new_a)] == new_a
        assert patched[0x20 + len(new_a):0x60] == b"\x00" * (0x40 - len(new_a))
        assert patched[0x60:0x60 + len(new_a)] == new_a
        # B unchanged because oversize.
        assert patched[0xA0:0xD0] == bytes(sd_buf[0xA0:0xD0])
        assert "Audio_0005_0001.rwav" in summary["too_big"]
        assert summary["locations"] == 2  # two copies of A

        # --- Patch HD using the SAME manifest/edited files ---
        hd_out = os.path.join(root, "outHD", "WZSound.brsar")
        hd_summary = wd.patch_version("HD", mod, manifest, hd_path, demo_dir, hd_out,
                                      out_demo_dir=os.path.join(root, "outHD", "demo"))
        print("HD summary:", hd_summary)
        with open(hd_out, "rb") as f:
            patched_hd = f.read()
        # A maps to HD offsets 0x40 and 0x90 (hash-match), size 0x50.
        assert patched_hd[0x40:0x40 + len(new_a)] == new_a
        assert patched_hd[0x90:0x90 + len(new_a)] == new_a
        assert patched_hd[0x40 + len(new_a):0x90] == b"\x00" * (0x50 - len(new_a))
        assert hd_summary["locations"] == 2

        print("ALL TESTS PASSED")


def test_diff():
    with tempfile.TemporaryDirectory() as root:
        sd_buf, _hd_buf, _demo = build_fixture(root)
        wd.data_root = lambda: root
        _reset_caches()

        original = os.path.join(root, "orig.brsar")
        modified = os.path.join(root, "mod.brsar")
        with open(original, "wb") as f:
            f.write(sd_buf)

        # Change sound B (wzprogram 5, audio 1) only.
        edited = bytearray(sd_buf)
        edited[0xA0:0xD0] = _rwav(0x30, b"\x99")
        with open(modified, "wb") as f:
            f.write(edited)

        changed = wd.diff_changed_keys("SD", modified, original)
        print("diff changed:", changed)
        assert (5, 1) in changed
        assert (5, 0) not in changed  # sound A unchanged
        instructions = wd.changed_keys_to_instructions(changed)
        print("diff instructions:", instructions)
        assert instructions == {"Index_005": [1]}, instructions
        print("DIFF TESTS PASSED")


def test_hash_convert():
    """Hash-based change detection + version-agnostic converted extraction."""
    import wzsound_data as wd
    with tempfile.TemporaryDirectory() as root:
        sd_buf, hd_buf, _demo = build_fixture(root)
        wd.data_root = lambda: root
        _reset_caches()

        # Rewrite the fixture hashes to the REAL blake2b-64 of the fixture bytes so
        # the hash diff has something truthful to compare against.
        def real_hashes(buf, sounds):
            for sid, e in sounds.items():
                off = int(e["rwav_offset"], 16)
                e["rwav_data_hash"] = wd.rwav_data_hash(bytes(buf[off:off + e["rwav_size"]]))

        # Reload tables as plain dicts we can edit, then monkeypatch loaders.
        sd_sounds = dict(wd.load_wzsound_table("SD"))
        real_hashes(sd_buf, sd_sounds)
        wd.load_wzsound_table = lambda version, _sd=sd_sounds: _sd if version == "SD" else _sd
        wd._wz_index.cache_clear(); wd._wz_program_index.cache_clear()

        program = os.path.join(root, "ProgramData")
        os.makedirs(program)
        original = os.path.join(program, "WZSound.brsar")
        with open(original, "wb") as f:
            f.write(sd_buf)

        # Version detection by size.
        assert wd.detect_wzsound_version(original) == "SD"

        # Build a modified file: change sound B (wzprogram 5, audio 1) only.
        modified = os.path.join(program, "Modified.brsar")
        edited = bytearray(sd_buf)
        edited[0xA0:0xD0] = _rwav(0x30, b"\x55")
        with open(modified, "wb") as f:
            f.write(edited)

        changed = wd.diff_changed_keys_by_hash("SD", modified)
        print("hash-diff changed:", changed)
        assert (5, 1) in changed, changed
        assert (5, 0) not in changed, changed  # A and its copy unchanged
        instructions = wd.changed_keys_to_instructions(changed)
        assert instructions == {"Index_005": [1]}, instructions
        print("HASH CONVERT TESTS PASSED")


def test_convert_scan_on_rebuilt_files():
    """The change scan must follow sounds that moved in a rebuilt file and must
    not report sounds that were only re-encoded (a size-reduced file)."""
    import brsar_edit as be
    from test_brsar_edit import _fake_brsar, _fake_rwav

    sounds = [_fake_rwav(0x40, i + 1) for i in range(6)]
    with tempfile.TemporaryDirectory() as root:
        original = os.path.join(root, "original.brsar")
        with open(original, "wb") as f:
            f.write(_fake_brsar([[sounds[0:2]], [[], sounds[2:3], sounds[3:6]]]))
        reader = be.BrsarReader(original)
        refs = reader.all_rwavs()
        table = {
            i: dict(sound_name=None, format="rwsd", rwsd_index=1, wzprogram_index=7,
                    rwav_audio_number=i, rwav_offset=hex(found.abs_offset), rwav_size=found.size,
                    rwav_data_hash=wd.rwav_data_hash(sounds[i]), rwav_hash_matches=[])
            for i, found in enumerate(refs)
        }
        wd.load_wzsound_table = lambda version, _t=table: _t

        assert wd.diff_changed_keys_by_hash("SD", original) == []

        # Growing one sound shifts everything after it; only that sound changed.
        grown = os.path.join(root, "grown.brsar")
        be.rebuild_with_replacement(original, grown, {refs[1].abs_offset: _fake_rwav(0xC0, 0x77)})
        assert wd.diff_changed_keys_by_hash("SD", grown) == [(7, 1)]

        # A "reduced" file: every sound re-encoded to different bytes.
        reduced = os.path.join(root, "reduced.brsar")
        be.rebuild_with_replacement(
            original, reduced, {found.abs_offset: _fake_rwav(0x20, 0x40 + i) for i, found in enumerate(refs)})
        assert len(wd.diff_changed_keys_by_hash("SD", reduced)) == len(refs)
        assert wd.diff_changed_keys_by_hash("SD", reduced, baseline_paths=[reduced]) == []

        # The reduced file with one real edit on top.
        edited = os.path.join(root, "edited.brsar")
        where = wd.locate_sounds("SD", reduced)[refs[3].abs_offset][0]
        be.rebuild_with_replacement(reduced, edited, {where: _fake_rwav(0x60, 0x99)})
        assert wd.diff_changed_keys_by_hash("SD", edited, baseline_paths=[reduced]) == [(7, 3)]
        # No baseline: the audio comparison separates the edit from the re-encodes.
        sounds_like_original = lambda entry, payload: payload[0x20:0x21] != b"\x99"
        assert wd.diff_changed_keys_by_hash("SD", edited, same_audio=sounds_like_original) == [(7, 3)]

        # The header, not the size, identifies the version.
        signature = (reader.header.symb_length, reader.header.info_length)
        wd.VERSION_HEADER_SIGNATURES[signature] = "HD"
        try:
            assert wd.detect_wzsound_version(edited) == "HD"
        finally:
            del wd.VERSION_HEADER_SIGNATURES[signature]
        print("REBUILT-FILE CONVERT TESTS PASSED")


if __name__ == "__main__":
    main()
    test_diff()
    test_hash_convert()
    test_convert_scan_on_rebuilt_files()
