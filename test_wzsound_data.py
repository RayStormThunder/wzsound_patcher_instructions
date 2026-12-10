"""Round-trip tests for wzsound_data using synthetic sound tables and .brsar files.

Run with: python test_wzsound_data.py
"""

import os
import shutil
import struct
import tempfile
import time

import build_sound_tables as tables
import wzsound_data as wd


def _rwav(payload_len: int, fill: bytes) -> bytes:
    """Build a minimal RWAV chunk of exactly payload_len bytes."""
    body = (fill * payload_len)[: payload_len - 12]
    chunk = b"RWAV" + struct.pack(">I", 0xFEFF0102) + struct.pack(">I", payload_len) + body
    assert len(chunk) == payload_len
    return chunk


def _entry(name, fmt, rwsd, wz, audio, sd=None, hd=None, small=None):
    """One table entry.  ``rwsd`` and ``audio`` are ``(sd, hd)`` pairs; ``sd``,
    ``hd`` and ``small`` are ``(offset, bytes)`` of the sound in that version.
    Its duplicates are worked out from the hashes when the tables are written."""
    entry = {"sound_name": name, "format": fmt, "wzprogram_index": wz,
             "rwsd_index_sd": rwsd[0], "rwsd_index_hd": rwsd[1],
             "rwav_audio_number_sd": audio[0], "rwav_audio_number_hd": audio[1],
             "duplicates": {}}
    for version, sound in (("sd", sd), ("hd", hd), ("hd_small", small)):
        offset, payload = sound if sound else (None, None)
        entry[f"rwav_offset_{version}"] = None if offset is None else f"0x{offset:X}"
        entry[f"rwav_size_{version}"] = None if payload is None else len(payload)
        entry[f"rwav_hash_{version}"] = None if payload is None else wd.rwav_data_hash(payload)
    return entry


def _use_tables(root, wzsound, demos=None):
    """Write the tables under ``root`` and point the loaders at them."""
    tables.link_duplicates({None: wzsound, **(demos or {})})
    tables.write_table(os.path.join(root, wd.DATA_FOLDER, "WZSound_sounds.py"), wzsound)
    for name, table in (demos or {}).items():
        tables.write_table(os.path.join(root, wd.DATA_FOLDER, "demo", f"{name}_sounds.py"), table)
    wd.data_root = lambda: root
    for cached in (wd.load_sound_table, wd.load_wzsound_table, wd.load_demo_table, wd._wz_index,
                   wd._demo_index, wd._wz_program_index, wd._demo_rwsd_index):
        cached.cache_clear()


def build_fixture(root: str):
    # SD WZSound: sound A (0x40 bytes) at 0x20 with an identical copy at 0x60,
    # sound B (0x30 bytes) at 0xA0.  HD: the same sounds, larger, elsewhere.
    a_sd, b_sd = _rwav(0x40, b"\xA1"), _rwav(0x30, b"\xB2")
    a_hd, b_hd = _rwav(0x50, b"\xC3"), _rwav(0x40, b"\xD4")
    sd_buf = bytearray(0x100)
    sd_buf[0x20:0x60] = a_sd
    sd_buf[0x60:0xA0] = a_sd
    sd_buf[0xA0:0xD0] = b_sd
    hd_buf = bytearray(0x140)
    hd_buf[0x40:0x90] = a_hd
    hd_buf[0x90:0xE0] = a_hd
    hd_buf[0xE0:0x120] = b_hd
    wzsound = {
        0: _entry("A", "rwsd", (10, 11), 5, (0, 0), sd=(0x20, a_sd), hd=(0x40, a_hd)),
        1: _entry(None, "rbnk", (99, 120), 200, (3, 3), sd=(0x60, a_sd), hd=(0x90, a_hd)),
        2: _entry("B", "rwsd", (10, 11), 5, (1, 1), sd=(0xA0, b_sd), hd=(0xE0, b_hd)),
    }

    # Demo file (same layout in SD and HD), rwsd sub-tables [0, 1].
    d0, d1 = _rwav(0x20, b"\xE1"), _rwav(0x20, b"\xE2")
    demo_buf = bytearray(0x80)
    demo_buf[0x20:0x40] = d0
    demo_buf[0x40:0x60] = d1
    demo = {
        0: _entry(None, "rwsd", (0, 0), 0, (0, 0), sd=(0x20, d0), hd=(0x20, d0)),
        1: _entry(None, "rwsd", (1, 1), 1, (0, 0), sd=(0x40, d1), hd=(0x40, d1)),
    }

    _use_tables(root, wzsound, {"Demo01_01": demo})
    return sd_buf, hd_buf, demo_buf


def test_hash_convert():
    """Hash-based change detection against the hashes stored in the table."""
    with tempfile.TemporaryDirectory() as root:
        sd_buf, hd_buf, _demo = build_fixture(root)

        original = os.path.join(root, "WZSound.brsar")
        with open(original, "wb") as f:
            f.write(sd_buf)
        assert wd.diff_changed_keys_by_hash("SD", original) == []

        # Change sound B (wzprogram 5, audio 1) only.
        modified = os.path.join(root, "Modified.brsar")
        edited = bytearray(sd_buf)
        edited[0xA0:0xD0] = _rwav(0x30, b"\x55")
        with open(modified, "wb") as f:
            f.write(edited)

        changed = wd.diff_changed_keys_by_hash("SD", modified)
        print("hash-diff changed:", changed)
        assert changed == [(5, 1)], changed  # A and its copy unchanged
        assert wd.changed_keys_to_instructions(changed) == {"Index_0005": [1]}

        # The same check works on the HD layout of the same table.
        hd_modified = os.path.join(root, "ModifiedHD.brsar")
        edited = bytearray(hd_buf)
        edited[0x40:0x90] = _rwav(0x50, b"\x66")
        with open(hd_modified, "wb") as f:
            f.write(edited)
        assert wd.diff_changed_keys_by_hash("HD", hd_modified) == [(5, 0)]
        print("HASH CONVERT TESTS PASSED")


def test_hd_numbering_and_hd_only_sounds():
    """Keys use the SD audio number even where HD shifts it, and a sound that
    only HD has is reachable only when its number is free in SD numbering."""
    sounds = {name: _rwav(0x20, bytes([i + 1])) for i, name in enumerate("abcdef")}
    hd_buf = bytearray(0x200)
    for i, name in enumerate("abcdef"):
        hd_buf[0x20 + i * 0x20:0x40 + i * 0x20] = sounds[name]
    at = lambda i: 0x20 + i * 0x20
    wzsound = {
        # archive 3: HD inserts a sound at audio number 1, pushing "c" to 2
        0: _entry(None, "rwsd", (0, 0), 3, (0, 0), sd=(0x20, sounds["a"]), hd=(at(0), sounds["a"])),
        1: _entry("NEW", "rwsd", (None, 1), 3, (None, 1), hd=(at(1), sounds["b"])),
        2: _entry(None, "rwsd", (0, 0), 3, (1, 2), sd=(0x40, sounds["c"]), hd=(at(2), sounds["c"])),
        # archive 4: HD appends a sound after the last SD one
        3: _entry(None, "rbnk", (2, 3), 4, (0, 0), sd=(0x60, sounds["d"]), hd=(at(3), sounds["d"])),
        4: _entry(None, "rbnk", (None, 3), 4, (None, 1), hd=(at(4), sounds["e"])),
    }
    with tempfile.TemporaryDirectory() as root:
        _use_tables(root, wzsound)
        sd, hd = wd.load_wzsound_table("SD"), wd.load_wzsound_table("HD")
        assert sorted(sd) == [0, 2, 3] and sorted(hd) == [0, 1, 2, 3, 4]

        offsets = lambda version, wz, audio: sorted(
            wd.offset_of(entry) for _sid, entry in wd.resolve_key_ids(
                version, {"kind": "wz", "wzprogram_index": wz, "rwav_audio_number": audio}))
        assert offsets("SD", 3, 1) == [0x40]
        assert offsets("HD", 3, 1) == [at(2)]      # SD number 1 is HD's shifted sound "c"
        assert offsets("HD", 4, 1) == [at(4)]      # appended HD-only sound keeps its number
        assert offsets("SD", 4, 1) == []

        select = lambda version, wz: sorted(
            entry["rwav_audio_number"] for _sid, entry in wd.resolve_wz_selection(version, wz, "All"))
        assert select("HD", 3) == [0, 1]           # the inserted sound cannot be selected
        assert select("HD", 4) == [0, 1]
        assert hd[1]["rwav_audio_number"] is None and hd[1]["version_audio_number"] == 1
        print("HD NUMBERING TESTS PASSED")


def test_convert_keeps_one_file_per_game_sound():
    """Different game sounds given the same replacement audio stay separate
    project files; the copies of one sound still share a file."""
    import io
    import wave

    import rwav_converter as rc
    import wav_project as wp

    def sound(seed, frames):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(22050)
            wav.writeframes(b"".join(
                struct.pack("<h", (seed * 37 * i) % 2000 - 1000) for i in range(frames)))
        return rc.wav_bytes_to_rwav(buf.getvalue())

    a, b, replacement = sound(1, 280), sound(2, 280), sound(3, 140)
    assert len(a) == len(b) and len(replacement) < len(a)
    size = len(a)
    at = [0x20, 0x20 + size, 0x20 + 2 * size]          # A, A's copy, B
    wzsound = {
        0: _entry("A", "rwsd", (10, 10), 5, (0, 0), sd=(at[0], a)),
        1: _entry(None, "rbnk", (99, 99), 200, (3, 3), sd=(at[1], a)),
        2: _entry("B", "rwsd", (10, 10), 5, (1, 1), sd=(at[2], b)),
    }
    # An in-place patch: every slot holds the same new sound, zero padded.
    modified = bytearray(0x20 + 3 * size)
    for offset in at:
        modified[offset:offset + len(replacement)] = replacement
    with tempfile.TemporaryDirectory() as root:
        _use_tables(root, wzsound)
        path = os.path.join(root, "modified.brsar")
        with open(path, "wb") as f:
            f.write(modified)
        manifest = wp.extract_sound_wavs(
            "SD", {"Index_005": ["All"], "Index_200": ["All"]}, path, None, os.path.join(root, "wavs"))
        groups = sorted(sorted((k["wzprogram_index"], k["rwav_audio_number"]) for k in keys)
                        for keys in manifest.values())
        assert groups == [[(5, 0), (200, 3)], [(5, 1)]], groups

        # The list groups a project file under an instruction naming any copy of its sound.
        built_from_copy = {"a.wav": [{"kind": "wz", "wzprogram_index": 200, "rwav_audio_number": 3}]}
        assert wp.filenames_for_instructions("SD", {"Index_005": [0]}, built_from_copy) == ["a.wav"]
        assert wp.filenames_for_instructions("SD", {"Index_005": [1]}, built_from_copy) == []

        # A project's sounds come from the tables: nothing is read or extracted.
        selected = wp.select_sounds("SD", {"Index_200": ["All"], "Index_005": ["All"], "Demo01_01_000": [0]}, root)
        assert selected == {
            "Audio_0200_0003.wav": [{"kind": "wz", "wzprogram_index": 200, "rwav_audio_number": 3},
                                    {"kind": "wz", "wzprogram_index": 5, "rwav_audio_number": 0}],
            "Audio_0005_0001.wav": [{"kind": "wz", "wzprogram_index": 5, "rwav_audio_number": 1}]}, selected

        # Its original is the WAV in Indexes, kept there once under the first copy's
        # position; one that is missing is decoded again from the uploaded WZSound.
        keys = selected["Audio_0200_0003.wav"]
        in_indexes = os.path.join(root, "Indexes", "Index_0005", "Audio_0000.wav")
        assert wp.original_wav_path(root, "SD", keys) == (in_indexes, False)
        assert wp.extract_original_wav(root, "SD", keys) is None        # no game file uploaded
        uploaded = wp.wzsound_source_path(root, "SD")
        os.makedirs(os.path.dirname(uploaded))
        unmodified = bytearray(0x20 + 3 * size)
        for offset, data in zip(at, (a, a, b)):
            unmodified[offset:offset + size] = data
        with open(uploaded, "wb") as f:
            f.write(unmodified)
        assert wp.extract_original_wav(root, "SD", keys) == in_indexes
        with open(in_indexes, "rb") as f:
            assert f.read() == rc.rwav_to_wav_bytes(a)
        assert wp.original_wav_path(root, "SD", keys) == (in_indexes, True)
        # A WAV kept under another copy's position is used as it is.
        under_copy = os.path.join(root, "Indexes", "Index_0200", "Audio_0003.wav")
        os.makedirs(os.path.dirname(under_copy))
        os.replace(in_indexes, under_copy)
        assert wp.original_wav_path(root, "SD", keys) == (under_copy, True)
        print("CONVERT GROUPING TESTS PASSED")


def test_instruction_editor():
    """Ticking sounds in an instruction: copies count, untouched entries keep their wording."""
    import instruction_editor as ie

    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0 with a copy at Index 200 audio 3; B at Index 5 audio 1
        for folder, names in (("Indexes/Index_0005", ("Audio_0000.wav", "Audio_0001.wav")),
                              ("Demo/Demo01_01", ("Audio_0000.wav", "Audio_0001.wav"))):
            os.makedirs(os.path.join(root, folder))
            for name in names:
                open(os.path.join(root, folder, name), "wb").close()

        (group,) = ie.index_groups(root)
        a, b = group.sounds
        assert group.title == "Index 5" and a.label == "Audio 0: A"
        assert set(a.keys) == {("wz", 5, None, 0), ("wz", 200, None, 3)}

        # The copy is named, not the extracted sound itself; the file is written back as
        # read, except that keys get their four digits (older files have three).
        text = "Index_0200:\n  - All\nNotes:\n- 7\n"
        instruction = ie.Instruction("Index_200:\n  - All\nNotes:\n- 7\n")
        assert instruction.includes(a) and not instruction.includes(b)
        assert instruction.to_text() == text

        instruction.set_included(b, True)
        assert instruction.to_text() == text + "Index_0005:\n  - 1\n"
        instruction.set_included(a, False)      # removes every copy's entry
        assert instruction.to_text() == "Notes:\n- 7\nIndex_0005:\n  - 1\n"

        ranged = ie.Instruction("Index_005:\n  - 0 - 1\n")
        ranged.set_included(a, False)
        assert ranged.to_text() == "Index_0005:\n  - 1\n"

        (demo,) = ie.demo_groups(root)
        assert [sound.label for sound in demo.sounds] == ["Demo01_01_0000: 0", "Demo01_01_0001: 0"]
        ranged.set_included(demo.sounds[1], True)
        assert ranged.to_text() == "Index_0005:\n  - 1\nDemo01_01_0001:\n  - 0\n"
        print("INSTRUCTION EDITOR TESTS PASSED")


def test_merged_instructions():
    """A project's instruction files merged: this order is the order of its sounds."""
    import instruction_editor as ie

    with tempfile.TemporaryDirectory() as root:
        folder = os.path.join(root, "Instructions")
        os.makedirs(folder)
        files = {
            "First_Set.yaml": "Index_020:\n  - 4\n  - 1 - 2\nDemo02_01_000:\n  - 3\nIndex_005:\n  - 7\n",
            "Second_Set.yaml": "Index_005:\n\t- All\nDemo01_01_000:\n\t- 0\nIndex_020:\n\t- 3\n",   # tabs
        }
        for name, text in files.items():
            with open(os.path.join(folder, name), "w") as f:
                f.write(text)

        merged = ie.merged_instructions(root, ["First Set", "Missing", "Second Set"], True)
        # By the number after the first underscore; equal numbers in the order first read.
        assert list(merged.items()) == [
            ("Demo02_01_000", ["3"]), ("Demo01_01_000", ["0"]),
            ("Index_005", ["All"]), ("Index_020", ["1 - 4"])], merged
        assert list(ie.merged_instructions(root, ["First Set", "Second Set"], False)) == ["Index_005", "Index_020"]
        with open(os.path.join(folder, "Second_Set.yaml")) as f:
            assert f.read() == files["Second_Set.yaml"]        # the file itself is left alone

        project = os.path.join(root, "Projects", "Mine")
        os.makedirs(project)
        assert ie.project_instruction_names(root, "Mine") == []
        with open(os.path.join(project, "instructions.yaml"), "w") as f:
            f.write("- Second Set\n- First Set\n")
        assert ie.project_instruction_names(root, "Mine") == ["Second Set", "First Set"]
        print("MERGED INSTRUCTIONS TESTS PASSED")


def test_setup_again_keeps_replacements_of_renamed_sounds():
    """A replaced sound that is selected through another copy keeps its replacement."""
    import wav_project as wp

    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0 with a copy at Index 200 audio 3; B at Index 5 audio 1
        key = lambda index, audio: {"kind": "wz", "wzprogram_index": index, "rwav_audio_number": audio}
        old = {"Audio_0200_0003.wav": [key(200, 3)], "Audio_0005_0001.wav": [key(5, 1)]}
        new = {"Audio_0005_0000.wav": [key(5, 0)], "Audio_0005_0001.wav": [key(5, 1)]}
        modified = os.path.join(root, wp.MODIFIED_DIR)
        os.makedirs(modified)
        for name in old:
            with open(os.path.join(modified, name), "wb") as f:
                f.write(name.encode())
        # What the first one was made as, kept while the default volume has it louder.
        normal = os.path.join(root, wp.NORMAL_LEVEL_DIR)
        os.makedirs(normal)
        with open(os.path.join(normal, "Audio_0200_0003.wav"), "wb") as f:
            f.write(b"as made")
        wp._save_levelled(root, {"Audio_0200_0003.wav": "digest"})

        assert wp.carry_replacements("SD", old, new, root) == 1
        assert sorted(os.listdir(modified)) == ["Audio_0005_0000.wav", "Audio_0005_0001.wav"]
        with open(os.path.join(modified, "Audio_0005_0000.wav"), "rb") as f:
            assert f.read() == b"Audio_0200_0003.wav"
        # That goes along with it.
        assert sorted(os.listdir(normal)) == ["Audio_0005_0000.wav", wp._LEVELLED_NAME]
        assert wp._load_levelled(root) == {"Audio_0005_0000.wav": "digest"}

        # A replacement already stored under the new name is not overwritten.
        with open(os.path.join(modified, "Audio_0200_0003.wav"), "wb") as f:
            f.write(b"older")
        assert wp.carry_replacements("SD", old, new, root) == 0
        assert len(os.listdir(modified)) == 3
        print("CARRIED REPLACEMENTS TESTS PASSED")


def test_long_tasks_run_behind_a_progress_window():
    """The window's long tasks: off its thread, cancelled by closing, errors passed on."""
    import sys
    import threading

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    import wzspi_mainwindow as gui

    app = QApplication.instance() or QApplication([])

    def open_window():
        return next(w for w in app.topLevelWidgets() if isinstance(w, gui.ProgressDialog) and w.isVisible())

    def task(run):
        run.update(1, 4)
        return threading.get_ident()

    thread, cancelled = gui.run_with_progress(None, "Title", "Text", task)
    assert thread != threading.get_ident() and cancelled is False

    def until_cancelled(run):
        while not run.cancel["cancelled"]:
            time.sleep(0.01)
        still_open.append(open_window().ui.generated_text.text())
        return "stopped"

    still_open = []
    QTimer.singleShot(100, lambda: open_window().close())
    assert gui.run_with_progress(None, "Title", "Text", until_cancelled) == ("stopped", True)
    assert still_open == ["Cancelling..."]        # the window waits for the task to stop

    def failing(run):
        raise ValueError("no good")

    try:
        gui.run_with_progress(None, "Title", "Text", failing)
        raise AssertionError("the task's error was not raised")
    except ValueError:
        pass
    assert not any(isinstance(w, gui.ProgressDialog) and w.isVisible() for w in app.topLevelWidgets())
    print("PROGRESS WINDOW TESTS PASSED")


def test_edited_descriptions_are_saved_to_a_copy():
    """A local build's description box: what it shows is written back as the
    file's HTML, into a copy that differs only where descriptions were edited."""
    import sys

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtGui import QTextCursor, QTextDocument
    from PySide6.QtWidgets import QApplication
    import hover_editor

    app = QApplication.instance() or QApplication([])
    source = (
        "def get_hover_descriptions():\n"
        "    return {\n"
        "        # first\n"
        "        \"one\": \"\"\"\n"
        "                <div style='font-size:14pt;'>One</div>\n"
        "                <div>\n"
        "                        The first, with <b>bold</b> and a <a href='https://example.com/'>link</a>.\n"
        "                </div>\n"
        "        \"\"\",\n"
        "        'two': 'plain',   # second\n"
        "    }\n")

    with tempfile.TemporaryDirectory() as root:
        built_in, copy = os.path.join(root, "built_in.py"), os.path.join(root, "hover_text.py")
        with open(built_in, "w", newline="") as f:
            f.write(source.replace("\n", "\r\n"))
        descriptions = hover_editor.DescriptionFile(built_in, copy)
        one = hover_editor.entries(source)["one"]

        # Shown and saved again without typing anything: nothing differs.
        document = QTextDocument()
        document.setHtml(one.value)
        assert descriptions.set_lines("one", hover_editor.document_lines(document)) == one.value
        with open(copy, newline="") as f:
            assert f.read() == source.replace("\n", "\r\n")

        # Typed: a new title, a blank line and characters the file must not hold as they are.
        cursor = QTextCursor(document)
        cursor.select(QTextCursor.LineUnderCursor)
        cursor.insertText("Uno")
        cursor.movePosition(QTextCursor.End)
        cursor.insertBlock()
        cursor.insertBlock()
        cursor.insertText('Quotes """, a back\\slash, <tags> & caf\u00e9')
        saved = descriptions.set_lines("one", hover_editor.document_lines(document))
        assert descriptions.set_lines("missing", ["x"]) is None

        with open(copy, encoding="utf-8") as f:
            text = f.read()
        found = hover_editor.entries(text)
        assert found["one"].value == saved and found["two"].value == "plain"
        assert "# first" in text and "'two': 'plain',   # second" in text
        assert "<b>bold</b> and a <a href='https://example.com/'>link</a>.<br>" in saved

        # Qt shows the saved description as it was typed, and a restart picks it up.
        again = QTextDocument()
        again.setHtml(saved)
        assert hover_editor.document_lines(again) == hover_editor.document_lines(document)
        assert again.toPlainText().split("\n")[-1].strip() == 'Quotes """, a back\\slash, <tags> & caf\u00e9'
        assert hover_editor.DescriptionFile(built_in, copy).changed == {"one": saved}
        print("DESCRIPTION EDITING TESTS PASSED")


def test_manifest_is_reread_when_it_changes():
    with tempfile.TemporaryDirectory() as root:
        assert wd.load_manifest(root) == {}
        path = os.path.join(root, wd.MANIFEST_NAME)
        with open(path, "w") as f:
            f.write('{"a.wav": []}')
        assert wd.load_manifest(root) == {"a.wav": []}
        assert wd.load_manifest(root) is wd.load_manifest(root)
        with open(path, "w") as f:
            f.write('{"a.wav": [], "b.wav": []}')
        assert sorted(wd.load_manifest(root)) == ["a.wav", "b.wav"]
        os.remove(path)
        assert wd.load_manifest(root) == {}
        print("MANIFEST CACHE TESTS PASSED")


def test_patch_encodes_replacements_from_wavs():
    """Patching reads ModifiedWavs directly: project sounds with a WAV are encoded and
    written to every copy, leftover and unreadable WAVs are left out."""
    import io
    import wave

    import brsar_edit as be
    import rwav_converter as rc
    import wav_project as wp
    from test_brsar_edit import _fake_brsar, _fake_rwav

    def wav(frames):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(22050)
            out.writeframes(b"".join(struct.pack("<h", (i * 53) % 1500 - 750) for i in range(frames)))
        return buf.getvalue()

    sounds = [_fake_rwav(0x40, 1), _fake_rwav(0x40, 1), _fake_rwav(0x40, 2), _fake_rwav(0x40, 3)]
    with tempfile.TemporaryDirectory() as root:
        source = os.path.join(root, "WZSound.brsar")
        with open(source, "wb") as f:
            f.write(_fake_brsar([[sounds[0:2]], [sounds[2:4]]]))
        refs = be.BrsarReader(source).all_rwavs()
        at = [ref.abs_offset for ref in refs]
        _use_tables(root, {
            0: _entry("A", "rwsd", (1, 1), 7, (0, 0), sd=(at[0], sounds[0])),
            1: _entry(None, "rbnk", (2, 2), 9, (4, 4), sd=(at[1], sounds[1])),
            2: _entry("B", "rwsd", (1, 1), 7, (1, 1), sd=(at[2], sounds[2])),
            3: _entry("C", "rwsd", (1, 1), 7, (2, 2), sd=(at[3], sounds[3])),
        })
        key = lambda audio: {"kind": "wz", "wzprogram_index": 7, "rwav_audio_number": audio}
        project = os.path.join(root, "Project")
        os.makedirs(os.path.join(project, wp.MODIFIED_DIR))
        wd.save_manifest(project, {"a.wav": [key(0)], "b.wav": [key(1)], "c.wav": [key(2)]})
        replacement = wav(700)
        for name, data in (("a.wav", replacement), ("b.wav", b"not a wav"), ("gone.wav", wav(50))):
            with open(os.path.join(project, wp.MODIFIED_DIR, name), "wb") as f:
                f.write(data)

        assert sorted(wp.replaced_sounds(project)) == ["a.wav", "b.wav"]
        out = os.path.join(root, "out", "WZSound.brsar")
        summary = wp.patch_project("SD", project, source, None, out)
        assert summary["patched"] == 1 and summary["locations"] == 2 and summary["failed"] == ["b.wav"], summary

        encoded = rc.wav_bytes_to_rwav(replacement)
        with open(out, "rb") as f:
            data = f.read()
        patched = [data[ref.abs_offset:ref.abs_offset + ref.size] for ref in be.BrsarReader(out).all_rwavs()]
        assert patched[0][:len(encoded)] == encoded and patched[1][:len(encoded)] == encoded   # A and its copy
        assert patched[2] == sounds[2] and patched[3] == sounds[3]

        # A cancelled patch writes nothing.
        cancelled = os.path.join(root, "cancelled", "WZSound.brsar")
        wp.patch_project("SD", project, source, None, cancelled, cancel={"cancelled": True})
        assert not os.path.exists(cancelled)
        print("PATCH FROM WAVS TESTS PASSED")


def test_sounds_shared_between_files():
    """A sound WZSound and the cutscene files both have is one sound: its WAV is
    kept once, it is listed with WZSound's, and a patch replaces it in every file."""
    import io
    import wave

    import brsar_edit as be
    import instruction_editor as ie
    import rwav_converter as rc
    import wav_project as wp
    from test_brsar_edit import _fake_brsar

    def wav(seed, frames=300):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(22050)
            out.writeframes(b"".join(struct.pack("<h", (seed * 37 * i) % 2000 - 1000) for i in range(frames)))
        return buf.getvalue()

    def sounds_of(path):
        with open(path, "rb") as f:
            data = f.read()
        return [(ref.abs_offset, data[ref.abs_offset:ref.abs_offset + ref.size]) for ref in be.BrsarReader(path).all_rwavs()]

    shared, only_wzsound, only_cutscenes = (rc.wav_bytes_to_rwav(wav(seed)) for seed in (1, 2, 3))
    with tempfile.TemporaryDirectory() as root:
        wz_path, demo_dir = wp.wzsound_source_path(root, "SD"), wp.demo_source_dir(root, "SD")
        os.makedirs(os.path.dirname(wz_path))
        os.makedirs(demo_dir)
        files = {wz_path: [shared, only_wzsound],
                 os.path.join(demo_dir, "Demo01_01.brsar"): [only_cutscenes, shared],
                 os.path.join(demo_dir, "Demo02_01.brsar"): [only_cutscenes]}
        for path, sounds in files.items():
            with open(path, "wb") as f:
                f.write(_fake_brsar([[sounds]]))
        wz, first, second = (sounds_of(path) for path in files)
        _use_tables(root, {
            0: _entry("A", "rwsd", (1, 1), 7, (0, 0), sd=wz[0], hd=wz[0]),
            1: _entry("B", "rwsd", (1, 1), 7, (1, 1), sd=wz[1], hd=wz[1]),
        }, {
            "Demo01_01": {0: _entry(None, "rwsd", (0, 0), 0, (0, 0), sd=first[0], hd=first[0]),
                          1: _entry(None, "rwsd", (0, 0), 0, (1, 1), sd=first[1], hd=first[1])},
            "Demo02_01": {0: _entry(None, "rwsd", (0, 0), 0, (0, 0), sd=second[0], hd=second[0])},
        })
        wz_key = {"kind": "wz", "wzprogram_index": 7, "rwav_audio_number": 0}
        demo_key = lambda name, audio: {"kind": "demo", "demo_name": name, "rank": 0, "rwav_audio_number": audio}

        # The tables name the copies by file, and the loader reads that back.
        assert wd.load_sound_table()[0]["duplicates"] == {"Demo01_01": [1]}
        assert wd.load_sound_table("Demo01_01")[1]["duplicates"] == {"WZSound": [0]}
        assert wd.load_sound_table("Demo01_01")[0]["duplicates"] == {"Demo02_01": [0]}
        assert [copy[:2] for copy in wd.resolve_key_copies("SD", wz_key)] == [(None, 0), ("Demo01_01", 1)]
        assert [copy[:2] for copy in wd.resolve_key_copies("SD", demo_key("Demo01_01", 1))] == [("Demo01_01", 1), (None, 0)]

        # Uploading: WZSound's sounds go to Indexes; of the cutscene sounds only the
        # one WZSound does not have is kept, once.
        indexes, demo = os.path.join(root, wp.INDEX_DIR), os.path.join(root, wp.DEMO_DIR)
        assert wp.build_index_wavs("SD", wz_path, common_folder=indexes) == 2
        assert wp.build_demo_wavs("SD", demo_dir, demo, index_root=indexes) == 1
        assert os.listdir(demo) == ["Demo01_01"] and os.listdir(os.path.join(demo, "Demo01_01")) == ["Audio_0000.wav"]

        # The instruction editor lists each sound once, with every position it has.
        groups = ie.sound_groups(root)
        assert [sound.keys for sound in groups["index"][0].sounds] == [
            (("wz", 7, None, 0), ("demo", "Demo01_01", 0, 1)), (("wz", 7, None, 1),)]
        (cutscenes,) = groups["demo"]
        assert [sound.keys for sound in cutscenes.sounds] == [(("demo", "Demo01_01", 0, 0), ("demo", "Demo02_01", 0, 0))]

        # A project: one sound however it is selected, named after WZSound's position.
        selected = wp.select_sounds("SD", {"Demo01_01_0000": ["All"], "Demo02_01_0000": [0], "Index_0007": [0]}, root)
        assert selected == {
            "Audio_0007_0000.wav": [wz_key, demo_key("Demo01_01", 1)],
            "Demo01_01_00_0000.wav": [demo_key("Demo01_01", 0), demo_key("Demo02_01", 0)]}, selected
        in_indexes = os.path.join(indexes, "Index_0007", "Audio_0000.wav")
        assert wp.original_wav_path(root, "SD", [demo_key("Demo01_01", 1)]) == (in_indexes, True)
        assert wp.original_wav_path(root, "SD", [demo_key("Demo02_01", 0)]) == (
            os.path.join(demo, "Demo01_01", "Audio_0000.wav"), True)

        # Patching a sound selected through its cutscene position replaces WZSound's copy too.
        project = os.path.join(root, "Project")
        os.makedirs(os.path.join(project, wp.MODIFIED_DIR))
        wd.save_manifest(project, {"x.wav": [demo_key("Demo01_01", 1)]})
        replacement = wav(9, 500)
        with open(os.path.join(project, wp.MODIFIED_DIR, "x.wav"), "wb") as f:
            f.write(replacement)
        encoded = rc.wav_bytes_to_rwav(replacement)
        out = os.path.join(root, "out")
        summary = wp.patch_project("SD", project, wz_path, demo_dir, os.path.join(out, "WZSound.brsar"),
                                   out_demo_dir=os.path.join(out, "demo"))
        assert summary["patched"] == 1 and summary["locations"] == 2, summary
        assert os.listdir(os.path.join(out, "demo")) == ["Demo01_01.brsar"]
        patched_wz = sounds_of(os.path.join(out, "WZSound.brsar"))
        patched_demo = sounds_of(os.path.join(out, "demo", "Demo01_01.brsar"))
        assert patched_wz[0][1][:len(encoded)] == encoded and patched_wz[1][1] == wz[1][1]
        assert patched_demo[1][1][:len(encoded)] == encoded and patched_demo[0][1] == first[0][1]

        # A project that leaves cutscenes alone only patches WZSound.
        alone = os.path.join(root, "alone")
        summary = wp.patch_project("SD", project, wz_path, demo_dir, os.path.join(alone, "WZSound.brsar"))
        assert summary["locations"] == 1 and os.listdir(alone) == ["WZSound.brsar"], summary
        print("SHARED SOUNDS TESTS PASSED")


def test_convert_scan_on_rebuilt_files():
    """The change scan must follow sounds that moved in a rebuilt file and must
    not report sounds that were only re-encoded (a size-reduced file)."""
    import brsar_edit as be
    from test_brsar_edit import _fake_brsar, _fake_rwav

    sounds = [_fake_rwav(0x40, i + 1) for i in range(6)]
    smaller = [_fake_rwav(0x20, 0x40 + i) for i in range(6)]
    with tempfile.TemporaryDirectory() as root:
        original = os.path.join(root, "original.brsar")
        with open(original, "wb") as f:
            f.write(_fake_brsar([[sounds[0:2]], [[], sounds[2:3], sounds[3:6]]]))
        reader = be.BrsarReader(original)
        refs = reader.all_rwavs()

        def table(with_small):
            return {
                i: _entry(None, "rwsd", (1, 1), 7, (i, i), hd=(found.abs_offset, sounds[i]),
                          small=(0, smaller[i]) if with_small else None)
                for i, found in enumerate(refs)
            }

        _use_tables(root, table(with_small=True))
        assert wd.diff_changed_keys_by_hash("HD", original) == []

        # Growing one sound shifts everything after it; only that sound changed.
        grown = os.path.join(root, "grown.brsar")
        be.rebuild_with_replacement(original, grown, {refs[1].abs_offset: _fake_rwav(0xC0, 0x77)})
        assert wd.diff_changed_keys_by_hash("HD", grown) == [(7, 1)]

        # A "reduced" file: every sound re-encoded to the bytes the table knows.
        reduced = os.path.join(root, "reduced.brsar")
        be.rebuild_with_replacement(
            original, reduced, {found.abs_offset: smaller[i] for i, found in enumerate(refs)})
        assert wd.diff_changed_keys_by_hash("HD", reduced) == []

        # The reduced file with one real edit on top.
        edited = os.path.join(root, "edited.brsar")
        where = wd.locate_sounds("HD", reduced)[refs[3].abs_offset][0]
        be.rebuild_with_replacement(reduced, edited, {where: _fake_rwav(0x60, 0x99)})
        assert wd.diff_changed_keys_by_hash("HD", edited) == [(7, 3)]

        # A table without the reduced hashes: every sound differs, and the audio
        # comparison separates the edit from the re-encodes.
        _use_tables(root, table(with_small=False))
        assert len(wd.diff_changed_keys_by_hash("HD", edited)) == len(refs)
        sounds_like_original = lambda entry, payload: payload[0x20:0x21] != b"\x99"
        assert wd.diff_changed_keys_by_hash("HD", edited, same_audio=sounds_like_original) == [(7, 3)]

        # The header, not the size, identifies the version.
        signature = (reader.header.symb_length, reader.header.info_length)
        wd.VERSION_HEADER_SIGNATURES[signature] = "HD"
        try:
            assert wd.detect_wzsound_version(edited) == "HD"
        finally:
            del wd.VERSION_HEADER_SIGNATURES[signature]

        # Cutscene files are scanned the same way: here the rebuilt file with the
        # grown sound, its six sounds split over the sub-tables 3 and 8.
        demo_table = {
            i: _entry(None, "rwsd", (3 if i < 2 else 8,) * 2, 0, (i % 4, i % 4), hd=(found.abs_offset, sounds[i]))
            for i, found in enumerate(refs)
        }
        _use_tables(root, table(with_small=True), {"Demo01_01": demo_table})
        demo_dir = os.path.join(root, "demo")
        os.makedirs(demo_dir)
        shutil.copyfile(original, os.path.join(demo_dir, "Demo01_01.brsar"))
        shutil.copyfile(original, os.path.join(demo_dir, "NotACutscene.brsar"))
        assert wd.diff_changed_demo_keys("HD", demo_dir) == []
        be.rebuild_with_replacement(original, os.path.join(demo_dir, "Demo01_01.brsar"),
                                    {refs[4].abs_offset: _fake_rwav(0xC0, 0x77)})
        assert wd.diff_changed_demo_keys("HD", demo_dir) == [("Demo01_01", 1, 0)]
        assert wd.changed_keys_to_instructions([(7, 3), (7, 4), (7, 6)], [("Demo01_01", 1, 0)]) == {
            "Demo01_01_0001": [0], "Index_0007": ["3 - 4", 6]}
        print("REBUILT-FILE CONVERT TESTS PASSED")


def test_uploads_are_checked_sound_by_sound():
    """An uploaded game file is held against the hashes of its own version."""
    import brsar_edit as be
    from test_brsar_edit import _fake_brsar, _fake_rwav

    # The hash depends on the bytes alone: the same value on every computer.
    assert wd.rwav_data_hash(b"RWAV" + bytes(range(64))) == "38c3df2f5351b833"

    sd_sounds = [_fake_rwav(0x40, i + 1) for i in range(4)]
    hd_sounds = [_fake_rwav(0x60, i + 0x21) for i in range(4)]
    with tempfile.TemporaryDirectory() as root:
        paths = {}
        for version, sounds in (("SD", sd_sounds), ("HD", hd_sounds)):
            paths[version] = os.path.join(root, f"{version}.brsar")
            with open(paths[version], "wb") as f:
                f.write(_fake_brsar([[sounds[0:2]], [sounds[2:4]]]))
        refs = {version: be.BrsarReader(path).all_rwavs() for version, path in paths.items()}

        def table():
            return {i: _entry(None, "rwsd", (1, 1), 7, (i, i), sd=(refs["SD"][i].abs_offset, sd_sounds[i]),
                              hd=(refs["HD"][i].abs_offset, hd_sounds[i])) for i in range(4)}

        _use_tables(root, table(), {"Demo01_01": table(), "Demo01_02": table()})
        # The fixtures share one header, so the version it stands for is set by hand.
        header = be.BrsarReader(paths["SD"]).header
        signature = (header.symb_length, header.info_length)

        def wzsound(version, path, header_version):
            wd.VERSION_HEADER_SIGNATURES[signature] = header_version
            try:
                return wd.check_original_wzsound(version, path)
            finally:
                del wd.VERSION_HEADER_SIGNATURES[signature]

        assert wzsound("SD", paths["SD"], "SD") == (None, [], 0, 4, [])
        assert wzsound("HD", paths["HD"], "HD") == (None, [], 0, 4, [])
        assert wzsound("SD", paths["HD"], "HD").wrong_version == "HD"

        # A sound changed in place: found by its hash, the file is otherwise usable.
        changed = os.path.join(root, "changed.brsar")
        shutil.copyfile(paths["SD"], changed)
        with open(changed, "r+b") as f:
            f.seek(refs["SD"][2].abs_offset + 0x30)
            f.write(b"\xEE")
        assert wzsound("SD", changed, "SD") == (None, [], 1, 4, [])

        # A rebuilt file has its sounds elsewhere: it cannot be used at all.
        rebuilt = os.path.join(root, "rebuilt.brsar")
        be.rebuild_with_replacement(paths["SD"], rebuilt, {refs["SD"][0].abs_offset: _fake_rwav(0xC0, 0x77)})
        check = wzsound("SD", rebuilt, "SD")
        assert check.wrong_version is None and len(check.problems) == 1 and "moved or resized" in check.problems[0]

        # Cutscene files: the other game's are told apart by the hashes they match.
        folder = os.path.join(root, "demo")
        os.makedirs(folder)
        files = [os.path.join(folder, name) for name in ("demo01_01.brsar", "Demo01_02.brsar", "Mine.brsar")]
        for path in files:
            shutil.copyfile(paths["SD"], path)
        assert wd.check_original_demos("SD", files[:2]) == (None, [], 0, 8, [])
        assert wd.check_original_demos("HD", files[:2]).wrong_version == "SD"
        shutil.copyfile(changed, files[1])
        assert wd.check_original_demos("SD", files) == (None, [], 1, 8, ["Mine.brsar"])
        shutil.copyfile(paths["HD"], files[1])       # one file of the other game among the right ones
        assert wd.check_original_demos("SD", files[:2]) == (None, ["Demo01_02.brsar: it is the HD file"], 0, 4, [])
        print("UPLOAD CHECK TESTS PASSED")


def test_project_info_after_the_archive():
    """A patched WZSound says which project it came from, after the end of the archive."""
    import project_info

    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0 with a copy at Index 200 audio 3; B at Index 5 audio 1
        work = os.path.join(root, "install")

        def instruction(folder, name, text):
            os.makedirs(os.path.join(folder, "Instructions"), exist_ok=True)
            with open(os.path.join(folder, "Instructions", name), "w") as f:
                f.write(text)

        # The shipped instructions are next to the tables.
        instruction(root, "Link_Sound_Effects.yaml", "Index_0005:\n  - 0\n")
        instruction(root, "Music_And_Jingles.yaml", "Index_0005:\n  - 1\n")
        instruction(work, "Link_Sound_Effects.yaml", "Index_0200:\n  - 3\n")        # the same sound, by its copy
        instruction(work, "Music_And_Jingles.yaml", "Index_0005:\n  - 0 - 1\n")    # edited: no longer the standard one
        instruction(work, "My_Pack.yaml", "Index_0005:\n  - 1\n")
        ids = project_info.instruction_ids(work, ["Link Sound Effects", "Music And Jingles", "My Pack"])
        assert ids == [0x01, 0xFF, 0xFF], ids

        archive = b"RSAR" + struct.pack(">HHI", 0xFEFF, 0x0104, 0x60) + bytes(0x54)
        path = os.path.join(root, "WZSound.brsar")
        with open(path, "wb") as f:
            f.write(archive)
        assert project_info.read(path) is None
        assert project_info.write(path, "HDsmall", "3.0.0", "My Voice Pack", ids)
        info = project_info.read(path)
        assert info == ("HDsmall", "3.0.0", "My Voice Pack", [0x01, 0xFF, 0xFF]), info
        assert info.standard_names == ["Link Sound Effects"] and info.has_custom
        with open(path, "rb") as f:
            data = f.read()
        assert data[:0x60] == archive and data[0x60:0x68] == b"WZSPINFO"     # the archive itself is untouched
        assert data[0x70:0x74] == b"TYPE" and data[0x80:0x87] == b"HDsmall"   # readable in a hex editor

        # Patching again replaces the block instead of adding another.
        assert project_info.write(path, "SD", "3.0.1", "Other", [0x02, 0x7E])
        info = project_info.read(path)
        assert info == ("SD", "3.0.1", "Other", [0x02, 0x7E]), info
        assert info.standard_names == ["Music And Jingles"] and info.has_custom   # an id this version does not know
        assert not project_info.ProjectInfo("SD", "3.0.0", "X", [0x02, 0x01]).has_custom
        assert os.path.getsize(path) == 0x60 + len(project_info.build_block("SD", "3.0.1", "Other", [0x02, 0x7E]))

        other = os.path.join(root, "notes.txt")
        with open(other, "wb") as f:
            f.write(b"not an archive")
        assert not project_info.write(other, "SD", "3.0.0", "X", []) and project_info.read(other) is None

        # Converting: the changed sounds the listed instructions select stay with
        # them (through any copy); the rest is for a new instruction.
        info = project_info.ProjectInfo("SD", "3.0.0", "Mine", [0x01, 0xFF])
        names, rest, rest_demo = project_info.split_changed(
            "SD", work, info, [(5, 1), (200, 3)], [("Demo01_01", 0, 0)])
        assert names == ["Link Sound Effects"] and rest == [(5, 1)] and rest_demo == [("Demo01_01", 0, 0)], (names, rest)

        # A standard instruction that is gone from the install is put back.
        os.remove(os.path.join(work, "Instructions", "Link_Sound_Effects.yaml"))
        names, rest, _demo = project_info.split_changed("SD", work, info, [(5, 0), (5, 1)], [])
        assert names == ["Link Sound Effects"] and rest == [(5, 1)], (names, rest)
        assert os.path.isfile(os.path.join(work, "Instructions", "Link_Sound_Effects.yaml"))
        print("PROJECT INFO TESTS PASSED")


def test_converted_project_takes_a_free_name():
    """A converted project never lands on an existing one: a number is added to its name."""
    import sys
    import types

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    import wzspi_mainwindow as gui

    with tempfile.TemporaryDirectory() as root:
        window = types.SimpleNamespace(_project_dir=lambda name: os.path.join(root, name))
        free = lambda name: gui.WZSPI_MainWindow._free_project_name(window, name)
        assert free("voice pack") == "Voice_Pack"
        os.makedirs(os.path.join(root, "Voice_Pack"))
        assert free("voice pack") == "Voice_Pack_2"
        os.makedirs(os.path.join(root, "Voice_Pack_2"))
        assert free("Voice Pack") == "Voice_Pack_3"
        assert free("Voice Pack 2") == "Voice_Pack_3"      # counts on from a name that already has a number
        assert free("Other 7") == "Other_7"
        print("FREE PROJECT NAME TESTS PASSED")


def test_load_offers_the_project_opened_last():
    """Load Project lists the project that was opened last first, whatever the times of
    the project folders are."""
    import functools
    import sys
    import types

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    import wzspi_mainwindow as gui

    with tempfile.TemporaryDirectory() as root:
        offered, opened = [], []
        window = types.SimpleNamespace(working_directory=root, _open_project=opened.append, project_name=None)
        for name in ("_recent_projects_path", "_recent_projects", "_note_project_opened", "_projects_by_last_use"):
            setattr(window, name, functools.partial(getattr(gui.WZSPI_MainWindow, name), window))
        assert window._projects_by_last_use() == []         # there is no Projects folder yet

        # Three projects.  Working in a project saves into the folders inside it, which leaves
        # the time of the project folder as it was: here "Pack" has the newest folder, but
        # "Pack_V2" is the one that was worked in (its files are newer).
        times = {"Pack": 3000, "Pack_V2": 1000, "Other": 2000}
        for name, when in times.items():
            folder = os.path.join(root, "Projects", name)
            os.makedirs(os.path.join(folder, "ModifiedWavs"))
            for inside in ("ModifiedWavs", "project_version.txt"):
                if inside.endswith(".txt"):
                    open(os.path.join(folder, inside), "w").close()
                os.utime(os.path.join(folder, inside), (when - 500, when - 500))
            os.utime(folder, (when, when))
        v2_file = os.path.join(root, "Projects", "Pack_V2", "project_version.txt")
        os.utime(v2_file, (4000, 4000))
        os.utime(os.path.join(root, "Projects", "Pack_V2"), (1000, 1000))
        open(os.path.join(root, "Projects", "not_a_project.txt"), "w").close()
        # Nothing was kept about them yet: the newest of a folder and what is in it tells.
        assert window._projects_by_last_use() == ["Pack_V2", "Pack", "Other"]

        # From then on the project that is opened is kept, and comes first.
        window._note_project_opened("Other")
        assert window._projects_by_last_use() == ["Other", "Pack_V2", "Pack"]
        window._note_project_opened("Pack")
        window._note_project_opened("Other")
        window._note_project_opened("Pack")
        assert window._recent_projects() == ["Pack", "Other"]
        assert window._projects_by_last_use() == ["Pack", "Other", "Pack_V2"]
        window._note_project_opened("Gone")                 # a project that is no longer there is not listed
        assert window._projects_by_last_use() == ["Pack", "Other", "Pack_V2"]

        # The list of Load Project is in that order, so the first one is what it offers.
        def pick(_parent, _title, _label, items, **_options):
            offered.append(list(items))
            return items[0], True

        kept = gui.QInputDialog.getItem
        gui.QInputDialog.getItem = staticmethod(pick)
        try:
            window._note_project_opened("Pack_V2")
            gui.WZSPI_MainWindow.load_project(window)
        finally:
            gui.QInputDialog.getItem = kept
        assert offered == [["Pack V2", "Pack", "Other"]] and opened == ["Pack_V2"]

        # A file that can not be read is as good as none.
        with open(window._recent_projects_path(), "w") as f:
            f.write("{not json")
        assert window._recent_projects() == [] and window._projects_by_last_use() == ["Pack_V2", "Pack", "Other"]
        print("LOAD PROJECT TESTS PASSED")


def test_default_volume_of_replacements():
    """The setting "Default DB": where the volume of a replacement is chosen it starts
    as that says, and the replacements that never had one chosen are made as loud as
    it says when it changes, and are back as they were made with "Normal DB".  Also:
    a widget the mouse is no longer over is told so."""
    import io
    import json
    import sys
    import wave

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QCursor, QEnterEvent
    from PySide6.QtWidgets import QApplication
    import wav_project as wp
    import wzspi_mainwindow as gui

    def wav(values, rate=8000):
        out = io.BytesIO()
        with wave.open(out, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(struct.pack(f"<{len(values)}h", *values))
        return out.getvalue()

    def heard(path):
        with wave.open(path) as handle:
            count = handle.getnframes()
            return list(struct.unpack(f"<{count}h", handle.readframes(count)))

    def read(path):
        with open(path, "rb") as f:
            return f.read()

    def write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0; B at Index 5 audio 1
        project = os.path.join(root, "Projects", "Pack")
        in_bank = os.path.join(project, "SoundBank", "a.wav")
        made_as = wav([100] * 30 + [50] * 70)
        a_name, b_name = "Audio_0005_0000.wav", "Audio_0005_0001.wav"
        a, b = (os.path.join(project, wp.MODIFIED_DIR, name) for name in (a_name, b_name))
        normal_dir = os.path.join(project, wp.NORMAL_LEVEL_DIR)
        for path, data in {
            os.path.join(root, "Instructions", "Mine.yaml"): b"Index_0005:\n  - 0 - 1\n",
            os.path.join(project, "instructions.yaml"): b"- Mine\n",
            os.path.join(root, "ProgramData", "WZSoundSD", "WZSound.brsar"): b"",
            # The original of A is 400 all through; that of B cannot be had.
            os.path.join(root, "Indexes", "Index_0005", "Audio_0000.wav"): wav([400, -400] * 25),
            in_bank: wav([3] * 100), a: made_as, b: made_as,
        }.items():
            write(path, data)

        window = gui.WZSPI_MainWindow(root)
        show_clips, warn = gui.ClipsView.exec, gui.QMessageBox.warning
        warned = []
        gui.QMessageBox.warning = staticmethod(lambda _parent, _title, text, *more: warned.append(text))
        try:
            window.audio_output.setVolume(0)
            window._open_project("Pack")
            assert window.settings["default_level"] == "normal"
            # Neither replacement ever had a volume chosen for it.
            assert set(wp.default_level_followers(project)) == {a_name, b_name}

            # Another default: they are made as loud as their original at once, and what
            # they were made as is kept.  B, whose original cannot be had, is left.
            window.set_default_level("peak")
            assert heard(a) == [400] * 30 + [200] * 70 and read(os.path.join(normal_dir, a_name)) == made_as
            assert read(b) == made_as and len(warned) == 1 and b_name in warned[0] and a_name not in warned[0]
            with open(os.path.join(root, "ProgramData", "settings.json")) as f:
                assert json.load(f)["default_level"] == "peak"
            # Yet another: made from what it was made as, not from what the last one left.
            window.set_default_level("average")
            assert heard(a) == [580] * 30 + [290] * 70 and read(os.path.join(normal_dir, a_name)) == made_as
            # Changed by something else in the meantime: that is what it is made from now.
            other = wav([10] * 50)
            write(a, other)
            window.set_default_level("peak")
            assert heard(a) == [400] * 50 and read(os.path.join(normal_dir, a_name)) == other
            # "Normal DB": as they were made, and nothing is kept any more.
            window.set_default_level("normal")
            assert read(a) == other and read(b) == made_as and not os.path.exists(normal_dir)
            assert len(warned) == 3     # no original is needed to leave a sound as it is

            # A replacement that has a volume of its own keeps it, whatever the default.
            window.set_default_level("peak")
            assert heard(a) == [400] * 50
            write(a, made_as)
            its_own = {"muffle": 0, "echo": 0, "level": "normal"}
            wp.set_sound_bank_use(project, a_name, [{"path": in_bank, "start": 0, "length": 100, "total": 100}], its_own)
            assert set(wp.default_level_followers(project)) == {b_name}
            window.set_default_level("average")
            assert read(a) == made_as and not os.path.exists(os.path.join(normal_dir, a_name))

            # Where the volume is chosen, a replacement starts with its own and one that
            # never had one with the default.
            starts = []
            gui.ClipsView.exec = lambda view: starts.append(
                [name for name, button in view.level_buttons.items() if button.isChecked()]) or view.reject()
            window.select_sound(a_name)
            window.panel_test.click()
            window.panel_replace.click()
            window.panel_test.click()       # Back
            wp.set_sound_bank_use(project, a_name, [{"path": in_bank, "start": 0, "length": 100, "total": 100}],
                                  {"muffle": 0, "echo": 0})
            window.panel_test.click()
            window.panel_replace.click()
            window.panel_test.click()       # Back
            assert starts == [["normal"], ["average"]]

            # The setting is one of the three, in the settings; choosing one there sets it.
            dialog = gui.SettingsDialog(window)
            choice = dialog.combo_default_level
            assert [choice.itemText(index) for index in range(choice.count())] == ["Normal DB", "Match AVG DB", "Match Peak DB"]
            assert choice.currentData() == "average"
            choice.setCurrentIndex(2)
            assert window.settings["default_level"] == "peak" and heard(a) == [400] * 30 + [200] * 70
            dialog.deleteLater()
            # One that is not one of the three is not taken from the file.
            with open(os.path.join(root, "ProgramData", "settings.json"), "w") as f:
                json.dump({"default_level": "loudest", "start_expanded": 0}, f)
            loaded = window._load_settings()
            assert loaded["default_level"] == "normal" and loaded["start_expanded"] is False

            # A widget that still takes the mouse to be over it when it is not is told that
            # the mouse has left; one the mouse is over is left alone.
            window.show()
            app.processEvents()
            left, over = window.ui.button_load_project, window.ui.button_create_project
            QCursor.setPos(over.mapToGlobal(over.rect().center()))
            at = app.widgetAt(QCursor.pos())
            assert at is over
            enter = lambda button: app.sendEvent(button, QEnterEvent(QPointF(1, 1), QPointF(1, 1), QPointF(1, 1)))
            enter(left), enter(over)
            assert left.underMouse() and over.underMouse()
            assert window._clear_stale_hover(at) >= 1
            assert not left.underMouse() and over.underMouse()
            # So is a list, whose own ``update`` is another one than a widget's.
            enter(window.ui.list_options)
            assert window._clear_stale_hover(at) == 1 and not window.ui.list_options.underMouse()
            # Every kind of widget there is in the window can be told.
            everything = window.findChildren(gui.QWidget)
            for widget in everything:
                enter(widget)
            assert window._clear_stale_hover(None) >= len(everything)
            assert not any(widget.underMouse() for widget in everything)
            enter(over)
            # That is looked into once the mouse is over something else.
            enter(left)
            window._hover_at, window._hover_ticks = left, 0
            window._check_hover()
            assert not left.underMouse() and over.underMouse() and window._hover_at is over
        finally:
            gui.ClipsView.exec, gui.QMessageBox.warning = show_clips, warn
            window.project_state_timer.stop()
            window.media_player.setSource(gui.QUrl())
            window.close()
            app.processEvents()
        print("DEFAULT VOLUME TESTS PASSED")


def test_project_sounds_follow_its_instructions():
    """A sound no instruction of the project selects any more leaves the project:
    the list never has a group for sounds without an instruction."""
    import json
    import sys

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtWidgets import QApplication
    import wzspi_mainwindow as gui

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0; B at Index 5 audio 1
        instruction = os.path.join(root, "Instructions", "Mine.yaml")
        project = os.path.join(root, "Projects", "Pack")
        uploaded = os.path.join(root, "ProgramData", "WZSoundSD", "WZSound.brsar")
        for path in (instruction, uploaded, os.path.join(project, "instructions.yaml")):
            os.makedirs(os.path.dirname(path), exist_ok=True)
        open(uploaded, "wb").close()
        with open(os.path.join(project, "instructions.yaml"), "w") as f:
            f.write("- Mine\n")

        def select(numbers):
            with open(instruction, "w") as f:
                f.write(f"Index_0005:\n  - {numbers}\n")

        # The manifest was made when the instruction still selected both sounds.
        key = lambda audio: {"kind": "wz", "wzprogram_index": 5, "rwav_audio_number": audio}
        wd.save_manifest(project, {"Audio_0005_0000.wav": [key(0)], "Audio_0005_0001.wav": [key(1)]})
        select("1")

        window = gui.WZSPI_MainWindow(root)
        try:
            window._open_project("Pack")
            groups = lambda: [(group["name"], group["filenames"]) for group in window._groups]
            assert groups() == [("Mine", ["Audio_0005_0001.wav"])], groups()
            with open(os.path.join(project, wd.MANIFEST_NAME)) as f:
                assert list(json.load(f)) == ["Audio_0005_0001.wav"]

            # Changed while the project is open and the list drawn again as it is.
            select("0")
            window.populate_sound_rows()
            assert groups() == [] and wd.load_manifest(project) == {}

            # Opening the project works its sounds out again.
            window._open_project("Pack")
            assert groups() == [("Mine", ["Audio_0005_0000.wav"])], groups()
        finally:
            window.project_state_timer.stop()
            window.close()
            app.processEvents()
        print("PROJECT SOUNDS TESTS PASSED")


def test_arrow_keys_step_through_the_rows_shown():
    """Up and Down select the sound shown above or below, never one in a closed group."""
    import sys

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    import wzspi_mainwindow as gui

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0; B at Index 5 audio 1; two sounds in Demo01_01
        project = os.path.join(root, "Projects", "Pack")
        files = {
            os.path.join(root, "Instructions", "First.yaml"): "Index_0005:\n  - 0\n",
            os.path.join(root, "Instructions", "Second.yaml"): "Index_0005:\n  - 1\n",
            os.path.join(root, "Instructions", "Third.yaml"): "Demo01_01_0000:\n  - 0\nDemo01_01_0001:\n  - 0\n",
            os.path.join(project, "instructions.yaml"): "- First\n- Second\n- Third\n",
            os.path.join(root, "ProgramData", "WZSoundSD", "WZSound.brsar"): "",
            os.path.join(root, "ProgramData", "demoSD", "Demo01_01.brsar"): "",
        }
        for path, text in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)

        window = gui.WZSPI_MainWindow(root)
        try:
            window.audio_output.setVolume(0)
            window.show()               # rows count as shown only once the window is
            window._open_project("Pack")
            app.processEvents()
            for index, opened in enumerate((True, False, True)):       # the middle group is closed
                window._groups[index]["header"].setChecked(opened)
            app.processEvents()
            first, second, third, fourth = ("Audio_0005_0000.wav", "Audio_0005_0001.wav",
                                            "Demo01_01_00_0000.wav", "Demo01_01_01_0000.wav")
            assert list(window._row_buttons) == [first, second, third, fourth]

            def press(key):
                row = next(button for buttons in window._row_buttons.values() for button in buttons if button.isChecked())
                app.sendEvent(row, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier))
                return window.selected_filename, [name for name, buttons in window._row_buttons.items()
                                                  if buttons[0].isChecked()]

            window._row_buttons[first][0].click()
            assert press(Qt.Key_Down) == (third, [third])       # past the closed group
            assert press(Qt.Key_Down) == (fourth, [fourth])
            assert press(Qt.Key_Down) == (fourth, [fourth])     # the last one
            assert press(Qt.Key_Right) == (fourth, [fourth])
            assert press(Qt.Key_Up) == (third, [third])
            assert press(Qt.Key_Up) == (first, [first])
            assert press(Qt.Key_Up) == (first, [first])
        finally:
            window.project_state_timer.stop()
            window.close()
            app.processEvents()
        print("ARROW KEYS TESTS PASSED")


def test_instruction_sounds_are_extracted_to_folders():
    """Extract Instructions: one folder per instruction, holding exactly its sounds."""
    import wav_project as wp

    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0 with a copy at Index 200 audio 3; B at Index 5 audio 1
        index = os.path.join(root, "Indexes", "Index_0005")
        os.makedirs(index)
        with open(os.path.join(index, "Audio_0000.wav"), "wb") as f:
            f.write(b"sound A")                 # B's WAV is gone and no game file is uploaded to decode it from

        folder = os.path.join(root, "Instructions", "Sounds")
        os.makedirs(os.path.join(folder, "Mine"))
        for name in ("Audio_0009_0009.wav", "notes.txt"):
            with open(os.path.join(folder, "Mine", name), "wb") as f:
                f.write(b"old")

        summary = wp.extract_instruction_sounds(
            root, "SD", {"Mine": {"Index_0200": ["3"], "Index_0005": ["1"]}, "Empty": {"Index_0777": ["All"]}})
        assert summary == {"sounds": 1, "missing": ["Mine/Audio_0005_0001.wav"]}, summary
        # Named as in a project, the sound no longer selected removed, other files left alone.
        assert sorted(os.listdir(os.path.join(folder, "Mine"))) == ["Audio_0200_0003.wav", "notes.txt"]
        with open(os.path.join(folder, "Mine", "Audio_0200_0003.wav"), "rb") as f:
            assert f.read() == b"sound A"
        assert os.listdir(folder) == ["Mine"]       # no folder for an instruction without sounds
        print("EXTRACT INSTRUCTIONS TESTS PASSED")


def test_replacing_with_a_sound_from_the_sound_bank():
    """Test: the list shows the project's sound bank, Modified plays the sound
    picked there, and Replace uses it and shows the project's sounds again."""
    import io
    import sys
    import wave

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtWidgets import QApplication
    import wav_project as wp
    import wzspi_mainwindow as gui

    def wav(value):
        out = io.BytesIO()
        with wave.open(out, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(8000)
            handle.writeframes(struct.pack("<h", value) * 800)
        return out.getvalue()

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0; B at Index 5 audio 1
        project = os.path.join(root, "Projects", "Pack")
        files = {
            os.path.join(root, "Instructions", "Mine.yaml"): b"Index_0005:\n  - 0 - 1\n",
            os.path.join(project, "instructions.yaml"): b"- Mine\n",
            os.path.join(root, "ProgramData", "WZSoundSD", "WZSound.brsar"): b"",
            os.path.join(root, "Indexes", "Index_0005", "Audio_0000.wav"): wav(1),
            os.path.join(root, "pool", "Scream.wav"): wav(2),
            os.path.join(root, "pool", "other", "Scream.wav"): wav(3),
        }
        for path, data in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        scream, other_scream = list(files)[4:]

        # The sound bank: a file is kept once, a different sound of the same name beside it.
        added, errors = wp.add_to_sound_bank(project, [scream, scream, other_scream, os.path.join(root, "gone.wav")])
        assert [os.path.basename(path) for path in added] == ["Scream.wav", "Scream.wav", "Scream (2).wav"]
        assert len(errors) == 1 and errors[0].startswith("gone.wav")
        assert wp.sound_bank_contents(project) == ([added[2], added[0]], [])

        # Dropdowns are subfolders.  Sounds of the bank move into and out of them; deleting
        # one moves its sounds out instead of losing them.
        assert wp.create_sound_bank_group(project, "Zelda") and not wp.create_sound_bank_group(project, "zelda")
        bank = os.path.join(project, "SoundBank")
        zelda = os.path.join(bank, "Zelda")
        moved, errors = wp.move_sound_bank_sounds(project, [added[0], os.path.join(bank, "gone.wav")], "Zelda")
        assert moved == {added[0]: os.path.join(zelda, "Scream.wav")} and len(errors) == 1
        assert wp.move_sound_bank_sounds(project, [moved[added[0]]], "Zelda") == ({moved[added[0]]: moved[added[0]]}, [])
        assert wp.sound_bank_contents(project) == ([added[2]], [("Zelda", [os.path.join(zelda, "Scream.wav")])])
        # Outside the dropdown again there are: the same sound (kept once), another one of
        # the same name (numbered) and a new one.
        wp.add_to_sound_bank(project, [scream])
        for name, value in (("Scream (2).wav", 5), ("Laugh.wav", 4)):
            with open(os.path.join(zelda, name), "wb") as f:
                f.write(wav(value))
        moved = wp.delete_sound_bank_group(project, "Zelda")
        assert moved == {os.path.join(zelda, "Scream.wav"): added[0],
                         os.path.join(zelda, "Scream (2).wav"): os.path.join(bank, "Scream (2) (2).wav"),
                         os.path.join(zelda, "Laugh.wav"): os.path.join(bank, "Laugh.wav")}, moved
        assert sorted(os.listdir(bank)) == ["Laugh.wav", "Scream (2) (2).wav", "Scream (2).wav", "Scream.wav"]
        for name in ("Laugh.wav", "Scream (2) (2).wav"):
            os.remove(os.path.join(bank, name))

        window = gui.WZSPI_MainWindow(root)
        show_clips = gui.ClipsView.exec
        gui.ClipsView.exec = lambda view: view._use_clips() or view.result()
        try:
            window.audio_output.setVolume(0)
            window.settings["start_on_modified"] = False
            window._open_project("Pack")
            target = "Audio_0005_0000.wav"
            window.select_sound(target)
            source = lambda: os.path.normpath(window.media_player.source().toLocalFile())
            original = source()
            # On the project's sounds the panel has one button, "Replace": it shows the sound bank.
            buttons = window._panel_buttons
            shown = lambda: [button.text() for button in (buttons.itemAt(index).widget() for index in range(buttons.count()))
                             if button.isVisibleTo(window)]
            assert shown() == ["Replace"] and window.radio_original.isChecked()

            window.panel_test.click()
            assert window.panel_test.text() == "Back" and not window.count_label.isVisibleTo(window)
            assert shown() == ["Back", "Add Clip", "Edit Clips"]
            assert window.panel_add_clip.isVisibleTo(window) and not window.panel_add_clip.isEnabled()
            assert window.sound_bank_add.isVisibleTo(window) and not window.panel_replace.isEnabled()
            assert window.radio_modified.isChecked()        # whatever "Start on Modified" says
            window._select_bank_sound(added[2])
            assert source() == os.path.normpath(added[2]) and window.panel_replace.isEnabled()
            window.radio_original.click()                    # still the sound being replaced
            assert source() == original

            window.panel_replace.click()
            with open(os.path.join(project, wp.MODIFIED_DIR, target), "rb") as f:
                assert f.read() == wav(3)
            assert window.count_label.text() == "1/2 replaced" and shown() == ["Replace"]
            assert window.selected_filename == target and window.radio_modified.isChecked()

            # What was used where is kept, and the sound bank shows how often each sound is used.
            other = "Audio_0005_0001.wav"
            uses = lambda: wp.load_sound_bank_uses(project)
            counters = lambda: {os.path.basename(row.path): [label.text() for label in row.findChildren(gui.QLabel)
                                                             if label.text().startswith("Used")]
                                for row in window._bank_rows}
            assert uses() == {target: ["Scream (2).wav"]}
            window.select_sound(other)

            # Listing the sound bank opens no windows: a part of the list that is shown
            # before it has its place in it appears on screen as a window of its own.
            from PySide6.QtCore import QEvent, QObject

            class Windows(QObject):
                shown = []

                def eventFilter(self, source, event):
                    if event.type() == QEvent.Show and source.isWidgetType() and source.isWindow():
                        self.shown.append(source)
                    return False

            window.settings["start_expanded"] = True
            window.media_player.setSource(gui.QUrl())       # it lets go of the sound it had open
            app.processEvents()
            wp.create_sound_bank_group(project, "Open")
            assert wp.move_sound_bank_sounds(project, [added[2], added[0]], "Open")[1] == []
            watcher = Windows()
            app.installEventFilter(watcher)
            try:
                window.panel_test.click()
                window._select_bank_sound(os.path.join(project, "SoundBank", "Open", "Scream (2).wav"))
                window.panel_add_clip.click()
                app.processEvents()
            finally:
                app.removeEventFilter(watcher)
            assert not watcher.shown, watcher.shown
            row = next(row for row in window._bank_rows if row.clip_text())
            labels = row._labels            # as they are laid out: the clip before the counter
            assert [labels.itemAt(index).widget().text() for index in range(1, labels.count())] == ["Clip 1", "Used 1"]
            # The dropdown says how many of its sounds are clips, to be seen while it is closed.
            clips_in = window.sound_bank_list.widget().dropdowns[0][2].findChild(gui.QLabel)
            assert clips_in.text() == "1 Clip" and not clips_in.isHidden()
            window._select_bank_sound(os.path.join(project, "SoundBank", "Open", "Scream.wav"))
            window.panel_add_clip.click()
            assert clips_in.text() == "2 Clips"
            window.panel_add_clip.click()
            window._select_bank_sound(os.path.join(project, "SoundBank", "Open", "Scream (2).wav"))
            window.panel_add_clip.click()
            assert clips_in.isHidden() and not window._bank_clips
            window._delete_sound_bank_group("Open")
            window.settings["start_expanded"] = False
            assert counters() == {"Scream (2).wav": ["Used 1"], "Scream.wav": []}
            window._select_bank_sound(added[2])
            window.panel_replace.click()                     # the sound that is picked is the clip
            window.panel_test.click()
            assert uses() == {target: ["Scream (2).wav"], other: ["Scream (2).wav"]}
            assert counters() == {"Scream (2).wav": ["Used 2"], "Scream.wav": []}
            # The sound bank opened on a sound that was made there: what it was made of is a clip again.
            assert [clip.name for clip in window._bank_clips] == ["Scream (2).wav"]
            window._select_bank_sound(added[2])
            assert window.panel_add_clip.text() == "Remove Clip"
            window.panel_add_clip.click()
            # Replaced with another sound of the bank: one use moves over.
            window._select_bank_sound(added[0])
            window.panel_replace.click()
            window.panel_test.click()
            assert counters() == {"Scream (2).wav": ["Used 1"], "Scream.wav": ["Used 1"]}
            # A sound that is no longer made on the sound bank: that use ends.
            window.panel_test.click()
            wp.set_sound_bank_use(project, other)
            assert uses() == {target: ["Scream (2).wav"]}

            # Back leaves the sound bank without replacing anything.
            window.panel_test.click()
            window._select_bank_sound(added[0])

            # Marked sounds are dragged together; the one that is picked stays picked.
            wp.create_sound_bank_group(project, "Zelda")
            window._populate_sound_bank()
            rows = {os.path.basename(row.path): row for row in window._bank_rows}
            window._mark_bank_row(rows["Scream.wav"], False)
            window._mark_bank_row(rows["Scream (2).wav"], False)
            dropped = []
            start_drag = gui.QDrag.exec
            gui.QDrag.exec = lambda drag, *_: dropped.append(
                bytes(drag.mimeData().data(gui.SOUND_BANK_MIME)).decode().split("\n")) or setattr(
                    window, "_bank_drop", (dropped[-1], "Zelda"))
            try:
                window._drag_bank_rows(rows["Scream.wav"])
            finally:
                gui.QDrag.exec = start_drag
            assert dropped == [[added[2], added[0]]]
            window._finish_bank_drop()
            zelda = os.path.join(project, "SoundBank", "Zelda")
            assert sorted(os.listdir(zelda)) == ["Scream (2).wav", "Scream.wav"]
            assert window._bank_selected == os.path.join(zelda, "Scream.wav") and source() == window._bank_selected
            assert [row.isChecked() for row in window._bank_rows] == [False, True] and not window._bank_marked
            # The uses follow the sounds into the dropdown, and out again when it is deleted.
            assert uses() == {target: ["Zelda/Scream (2).wav"]} and counters()["Scream (2).wav"] == ["Used 1"]
            window._delete_sound_bank_group("Zelda")
            assert uses() == {target: ["Scream (2).wav"]} and counters()["Scream (2).wav"] == ["Used 1"]

            window.panel_test.click()
            assert window.selected_filename == other and window.count_label.text() == "2/2 replaced"
            assert window.count_label.isVisibleTo(window) and not window.sound_bank_add.isVisibleTo(window)

            # A replacement that is gone no longer counts; one renamed with its sound keeps its use.
            os.remove(os.path.join(project, wp.MODIFIED_DIR, target))
            assert wp.sound_bank_users(project) == {}
            with open(os.path.join(project, wp.MODIFIED_DIR, target), "wb") as f:
                f.write(wav(3))
            key = lambda index, audio: {"kind": "wz", "wzprogram_index": index, "rwav_audio_number": audio}
            wp.carry_replacements("SD", {target: [key(5, 0)]}, {"Audio_0200_0003.wav": [key(200, 3)]}, project)
            assert uses() == {"Audio_0200_0003.wav": ["Scream (2).wav"]}
            # A file written before clips could be joined names one sound for each project sound.
            with open(os.path.join(project, wp.SOUND_BANK_USES_NAME), "w") as f:
                f.write('{"Audio_0200_0003.wav": "Scream.wav"}')
            assert uses() == {"Audio_0200_0003.wav": ["Scream.wav"]}
        finally:
            gui.ClipsView.exec = show_clips
            window.project_state_timer.stop()
            window.media_player.setSource(gui.QUrl())
            window.close()
            app.processEvents()
        print("SOUND BANK TESTS PASSED")


def test_clips_are_joined_into_one_replacement():
    """Add Clip collects sounds of the sound bank; Replace then joins them, in
    the order and trimmed the way the clips view leaves them."""
    import io
    import sys
    import wave

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "GUI"))
    from PySide6.QtWidgets import QApplication
    import rwav_converter as rc
    import wav_project as wp
    import wzspi_mainwindow as gui

    def wav(values, rate=8000, channels=1):
        out = io.BytesIO()
        with wave.open(out, "wb") as handle:
            handle.setnchannels(channels)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(struct.pack(f"<{len(values)}h", *values))
        return out.getvalue()

    def samples(data):
        with wave.open(io.BytesIO(data)) as handle:
            count = handle.getnframes() * handle.getnchannels()
            return handle.getframerate(), handle.getnchannels(), list(struct.unpack(f"<{count}h", handle.readframes(count)))

    # Joining: the parts used, one after another, at the highest rate and with the most channels.
    low, high, stereo = wav([10, 20, 30, 40]), wav([1000, 2000], rate=16000), wav([1, -1, 2, -2], channels=2)
    assert samples(rc.join_wav_bytes([(low, 1, 2), (low, 0, 4)])) == (8000, 1, [20, 30, 10, 20, 30, 40])
    assert samples(rc.join_wav_bytes([(low, 0, 4), (high, 0, 2)])) == (
        16000, 1, [10, 15, 20, 25, 30, 35, 40, 40, 1000, 2000])
    assert samples(rc.join_wav_bytes([(low, 0, 2), (stereo, 0, 2)])) == (8000, 2, [10, 10, 20, 20, 1, -1, 2, -2])
    # A part without a sound is silence, so many seconds of it.
    assert samples(rc.join_wav_bytes([(low, 0, 2), (None, 0, 0.0005), (low, 2, 2)])) == (
        8000, 1, [10, 20, 0, 0, 0, 0, 30, 40])
    assert samples(rc.join_wav_bytes([(None, 0, 0.001)])) == (rc.SILENCE_SAMPLE_RATE, 1, [0] * 32)

    # Muffling: the low tones stay and the high ones go, and the sound is turned up
    # to be as loud as it was (as far as full scale allows); with numpy and without it.
    import math

    def tones(*parts):
        """A second of sine waves: ``(hertz, amplitude)`` each."""
        return wav([int(sum(amplitude * math.sin(2 * math.pi * hertz * index / 8000) for hertz, amplitude in parts))
                    for index in range(8000)])

    def amplitude(data, hertz):
        values = samples(data)[2]
        turn = [2 * math.pi * hertz * index / 8000 for index in range(len(values))]
        return 2 * math.hypot(sum(v * math.sin(t) for v, t in zip(values, turn)),
                              sum(v * math.cos(t) for v, t in zip(values, turn))) / len(values)

    peak = lambda data: max(abs(value) for value in samples(data)[2])
    numpy = rc._np
    echoes, limited = [], []
    for use_numpy in (True, False):
        rc._np = numpy if use_numpy else None
        try:
            assert samples(rc.muffle_wav_bytes(stereo))[:2] == (8000, 2)                 # same rate and channels
            assert samples(rc.muffle_wav_bytes(wav([0] * 100)))[2] == [0] * 100
            # Nothing but low tones: it is as it was.
            assert 9900 < amplitude(rc.muffle_wav_bytes(tones((100, 10000))), 100) < 10100
            # A low and a high tone: the high one is gone and the low one louder.
            two_tones = tones((300, 4000), (2400, 4000))
            muffled = rc.muffle_wav_bytes(two_tones)
            assert amplitude(muffled, 2400) < amplitude(muffled, 300) / 100
            if use_numpy:
                # As loud as it was to the ear, which hears 2400 Hz far better than 300 Hz.
                assert 11000 < amplitude(muffled, 300) < 13000 and peak(muffled) <= 32767
                # Never past full scale: here that is all the louder it can get.
                loud = rc.muffle_wav_bytes(tones((300, 16000), (2400, 16000)))
                assert 32700 < peak(loud) <= 32767 and amplitude(loud, 2400) < 400
            else:
                assert 7000 < peak(muffled) <= 8000                                       # the peak it had
            # How much of it: all of it unless said; the less, the more of the high tone is left.
            assert rc.muffle_wav_bytes(two_tones, 1.0) == muffled
            half, hardly = rc.muffle_wav_bytes(two_tones, 0.5), rc.muffle_wav_bytes(two_tones, 0.0)
            assert 0.5 < amplitude(half, 2400) / amplitude(half, 300) < 0.97
            assert 0.97 < amplitude(hardly, 2400) / amplitude(hardly, 300) < 1.03

            # Echo: the sound again every quarter of a second (2000 samples here), 0.3 times
            # as loud each time at half of it, until that is too quiet to matter.
            assert rc.echo_repeats(0.5) == (0.3, 3) and rc.echo_tail_seconds(0.5) == 0.75
            rate, channels, values = samples(rc.echo_wav_bytes(wav([1000, -2000, 3000]), 0.5))
            assert (rate, channels, len(values)) == (8000, 1, 3 + 3 * 2000)              # it goes past the end
            assert [values[at:at + 3] for at in (0, 2000, 4000, 6000)] == [
                [1000, -2000, 3000], [300, -600, 900], [90, -180, 270], [27, -54, 81]]
            assert not any(values[3:2000] + values[2003:4000] + values[4003:6000])
            assert samples(rc.echo_wav_bytes(stereo, 0.5))[:2] == (8000, 2)
            assert rc.echo_wav_bytes(low, 0) == low                                     # none of it
            # More of it is louder and longer.  Where the sound and its echo together
            # would go past full scale, all of it is turned down instead.
            long = rc.echo_wav_bytes(wav([30000] * 4000), 1.0)
            values = samples(long)[2]
            assert len(values) == 4000 + 7 * 2000 and peak(long) == 32767
            assert values[0] == round(30000 * 32767 / 48000) and values[2000] == 32767
            echoes.append(long)

            # Volume: how loud a sound is, on average (the root of the mean of the squares
            # of its samples) and at its peak...
            quiet, loud = wav([100, -300, 100, -300]), wav([3000, -1000, 3000, -1000, 0, 0, 0, 0])
            assert rc.wav_levels(quiet) == (math.sqrt(50000), 300) and rc.wav_levels(loud) == (math.sqrt(2500000), 3000)
            assert rc.wav_levels(wav([])) == (0.0, 0)
            # ...and a sound turned up or down to be as loud as another in one of those.
            as_loud = lambda sound, other, level: samples(rc.match_level_wav_bytes(sound, other, level))[2]
            assert as_loud(quiet, loud, rc.LEVEL_AVERAGE) == [707, -2121, 707, -2121]
            assert as_loud(quiet, loud, rc.LEVEL_PEAK) == [1000, -3000, 1000, -3000]
            assert as_loud(loud, quiet, rc.LEVEL_AVERAGE) == [424, -141, 424, -141, 0, 0, 0, 0]
            assert as_loud(loud, quiet, rc.LEVEL_PEAK) == [300, -100, 300, -100, 0, 0, 0, 0]
            assert abs(rc.wav_levels(rc.match_level_wav_bytes(loud, quiet, rc.LEVEL_AVERAGE))[0] - rc.wav_levels(quiet)[0]) < 1
            # All channels by the same amount.
            assert samples(rc.match_level_wav_bytes(wav([100, -50, 100, -50], channels=2), quiet, rc.LEVEL_PEAK)) == (
                8000, 2, [300, -150, 300, -150])
            # A sound whose peaks have no room for that is turned up all the same, to be as
            # loud on average, and its peaks are held under full scale: this one has a
            # single peak near full scale in a second of a quiet tone, and is to be eight
            # times as loud.
            tone = [1000, 1000, -1000, -1000] * 2000
            tone[4000] = 30000
            spiky, even = wav(tone), wav([8000, -8000] * 4000)
            louder = rc.match_level_wav_bytes(spiky, even, rc.LEVEL_AVERAGE)
            values = samples(louder)[2]
            average, highest = rc.wav_levels(louder)
            assert len(values) == 8000 and highest <= 32767
            assert 8000 * rc.LEVEL_TOLERANCE <= average <= 8000 / rc.LEVEL_TOLERANCE
            # Away from the peak it is all turned up alike, by more than eight times as
            # the peak takes some away; the volume comes down ahead of the peak (over a
            # fiftieth of a second: 160 samples here) and up again after it.
            assert set(map(abs, values[:3800] + values[4200:])) == {abs(values[0])} and abs(values[0]) > 8000
            assert abs(values[3900]) < abs(values[0]) and abs(values[4100]) < abs(values[0])
            assert abs(values[3999]) < abs(values[3900]) and abs(values[4001]) < abs(values[4100])
            assert values[4000] > 30000 and (values[3999] < 0) == (tone[3999] < 0)        # the wave is as it was
            # At its peak only it is as loud as it has room for, no more.
            assert max(map(abs, as_loud(spiky, even, rc.LEVEL_PEAK))) == 8000
            # It is turned up by so much at most: a sound that is next to nothing but a
            # peak stays quieter than what it is to be as loud as.
            click = rc.match_level_wav_bytes(wav([32000] + [1] * 7999), even, rc.LEVEL_AVERAGE)
            assert rc.wav_levels(click)[0] < 8000 * rc.LEVEL_TOLERANCE and rc.wav_levels(click)[1] <= 32767
            assert max(map(abs, samples(click)[2][400:])) == round(32767 / 32000 * rc.LIMITER_MAX_DRIVE)
            limited.append((louder, click))
            # Left as it is: when that is asked for, and when it or the other one is silent.
            silent = wav([0] * 4)
            assert rc.match_level_wav_bytes(quiet, loud, rc.LEVEL_NORMAL) == quiet
            assert rc.match_level_wav_bytes(silent, loud, rc.LEVEL_AVERAGE) == silent
            assert rc.match_level_wav_bytes(loud, silent, rc.LEVEL_PEAK) == loud

            # Fading: a fade among the parts is no sound.  It tells how far it reaches into
            # the sound ahead of it and into the sound after it.
            up, down = wav([1000] * 8), wav([-3000] * 8)
            fade = lambda before, after: (rc.FADE, before / 8000, after / 8000)
            joined = lambda *parts: samples(rc.join_wav_bytes(list(parts)))[2]
            # Ahead of the first sound that one fades in, as far as the fade reaches into
            # it; after the last sound that one fades out.
            assert joined(fade(9, 3), (up, 0, 8)) == [250, 500, 750] + [1000] * 5
            assert joined((up, 0, 8), fade(3, 9)) == [1000] * 5 + [750, 500, 250]
            # Between two sounds they overlap for as long as it reaches both ways together,
            # one fading out as the other fades in; without a fade one follows the other.
            assert joined((up, 0, 8), fade(2, 1), (down, 0, 8)) == [1000] * 5 + [0, -1000, -2000] + [-3000] * 5
            assert joined((up, 0, 8), fade(0, 3), (down, 0, 8)) == joined((up, 0, 8), fade(2, 1), (down, 0, 8))
            assert joined((up, 0, 8), (down, 0, 8)) == [1000] * 8 + [-3000] * 8
            # Fades next to each other add up; a silence fades like a sound.
            assert joined((up, 0, 8), fade(1, 0), fade(1, 1), (down, 0, 8)) == joined((up, 0, 8), fade(2, 1), (down, 0, 8))
            assert joined((up, 0, 8), fade(2, 1), (None, 0, 4 / 8000), (down, 0, 8)) == (
                [1000] * 5 + [750, 500, 250, 0] + [-3000] * 8)
            # A fade longer than a sound takes all of that sound: here it fades in and out at once.
            assert joined(fade(0, 100), (up, 0, 4), fade(100, 0)) == [160, 240, 240, 160]
            # A fade may be longer than the shorter of its two sounds, up to all of both.  They
            # overlap by no more than the shorter one, which is then inside the fade from its
            # start to its end, while the longer one fades for as long as the fade is.
            short = (down, 0, 4)
            assert joined((up, 0, 8), fade(4, 0), short) == [1000] * 4 + [200, -600, -1400, -2200]
            assert joined((up, 0, 8), fade(8, 0), short) == [889, 778, 667, 556, -156, -867, -1578, -2289]
            assert joined((up, 0, 8), fade(8, 4), short) == joined((up, 0, 8), fade(8, 0), short)
            assert joined(short, fade(4, 8), (up, 0, 8)) == [-2289, -1578, -867, -156, 556, 667, 778, 889]
            # For each sound and the next: how long they overlap, the first fades out and the second fades in.
            assert rc.fade_plan([(9, 3), 8, (2, 1), 8, (20, 5)]) == (3, [(3, 3, 3)], 8)
            assert rc.fade_plan([8, (2, 4), 4]) == (0, [(4, 6, 4)], 0) and rc.fade_plan([8, (8, 4), 4]) == (0, [(4, 8, 4)], 0)
            assert rc.fade_plan([8, 8]) == (0, [(0, 0, 0)], 0) and rc.fade_plan([(3, 3)]) == (0, [], 0)
        finally:
            rc._np = numpy
    assert echoes[0] == echoes[1] and limited[0] == limited[1]

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)     # A at Index 5 audio 0; B at Index 5 audio 1
        project = os.path.join(root, "Projects", "Pack")
        bank = os.path.join(project, "SoundBank")
        sounds = {"a.wav": wav([1] * 800), "b.wav": wav([2] * 1600), "c.wav": wav([3] * 2400)}
        files = {
            os.path.join(root, "Instructions", "Mine.yaml"): b"Index_0005:\n  - 0 - 1\n",
            os.path.join(project, "instructions.yaml"): b"- Mine\n",
            os.path.join(root, "ProgramData", "WZSoundSD", "WZSound.brsar"): b"",
            os.path.join(root, "Indexes", "Index_0005", "Audio_0000.wav"): wav([400, -400] * 25),
        }
        files.update({os.path.join(bank, name): data for name, data in sounds.items()})
        for path, data in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        a, b, c = (os.path.join(bank, name) for name in sounds)

        window = gui.WZSPI_MainWindow(root)
        show_clips = gui.ClipsView.exec
        try:
            window.audio_output.setVolume(0)
            window._open_project("Pack")
            target = "Audio_0005_0000.wav"
            window.select_sound(target)
            window.panel_test.click()
            replacement = os.path.join(project, wp.MODIFIED_DIR, target)
            clip_marks = lambda: {os.path.basename(row.path): row.clip_text() for row in window._bank_rows}
            assert window._replacement_tip(target) == "Sound not replaced"

            # Add Clip adds the sound that is picked; on a sound that is a clip it removes it.
            for path in (a, b, c):
                window._select_bank_sound(path)
                assert window.panel_add_clip.text() == "Add Clip"
                window.panel_add_clip.click()
                assert window.panel_add_clip.text() == "Remove Clip"
            assert clip_marks() == {"a.wav": "Clip 1", "b.wav": "Clip 2", "c.wav": "Clip 3"}
            window._select_bank_sound(b)
            window.panel_add_clip.click()
            assert clip_marks() == {"a.wav": "Clip 1", "b.wav": "", "c.wav": "Clip 2"}
            assert window.panel_add_clip.text() == "Add Clip" and window.panel_replace.isEnabled()
            window.panel_add_clip.click()       # back in, now the last one: a, c, b

            # The clips view: order, trimming and removing; "Add Clips" keeps what was done.
            def add_more(view):
                assert [os.path.basename(clip.path) for clip in view.clips()] == ["a.wav", "c.wav", "b.wav"]
                # The sound that is replaced can be played there too, as the game has it, in a
                # panel of its own above the one of the replacement.
                view.original_output.setVolume(0)
                view.audio_output.setVolume(0)
                assert view._original == window._original_wav(window._row_meta[target]["keys"])
                assert os.path.normcase(view.original_player.source().toLocalFile()) == os.path.normcase(view._original)
                assert view.original_play_btn.isEnabled() and view.original_seek.isEnabled()
                panels = [view.original_play_btn.parentWidget(), view.play_btn.parentWidget()]
                assert panels[0] is not panels[1] and all(isinstance(panel, gui.QFrame) for panel in panels)
                assert [panel.findChild(gui.QLabel).text() for panel in panels] == ["Original Sound", "Replacement Sound"]
                # Between the two is how loud the replacement is made, one of three: as it is to begin with.
                levels = list(view.level_buttons.values())
                assert [button.text() for button in levels] == ["Normal DB", "Match AVG DB", "Match Peak DB"]
                assert [button.isChecked() for button in levels] == [True, False, False]
                assert all(button.isEnabled() for button in levels)
                section = levels[0].parentWidget()
                assert isinstance(section, gui.QFrame) and all(button.parentWidget() is section for button in levels)
                order = [view.layout().indexOf(widget) for widget in (panels[0], section, panels[1])]
                assert order == sorted(order) and order[2] - order[0] == 2
                assert view.original_seek.clip_spans == []                # the colours are those of the clips
                # Only one of the two plays at a time (told here by what the players are asked
                # to do, which does not depend on a sound device).
                playing, paused = gui.QMediaPlayer.PlayingState, gui.QMediaPlayer.PausedState
                state = {}
                for name, player in (("original", view.original_player), ("replacement", view.player)):
                    player.play = lambda name=name: state.update({name: playing})
                    player.pause = lambda name=name: state.update({name: paused}) if state.get(name) == playing else None
                    player.playbackState = lambda name=name: state.get(name, gui.QMediaPlayer.StoppedState)
                view.original_play_btn.click()
                assert state == {"original": playing}
                view.play_btn.click()
                assert state == {"original": paused, "replacement": playing}
                view.original_play_btn.click()
                assert state == {"original": playing, "replacement": paused}
                view.original_play_btn.click()                            # and pauses
                assert state == {"original": paused, "replacement": paused}
                for player in (view.original_player, view.player):
                    del player.play, player.pause, player.playbackState
                # Playing the replacement, which is made anew for that, leaves the original as it is.
                assert os.path.normcase(view.original_player.source().toLocalFile()) == os.path.normcase(view._original)
                assert view.time_label.text() == "0.00s / 0.60s"         # 800 + 2400 + 1600 samples at 8000 Hz
                view.clip_list.setCurrentRow(2)
                view.up_btn.click()                                       # a, b, c
                view.clip_list.setCurrentRow(1)
                view.bar.selectionChanged.emit(960, 400)                  # b: 400 of its 1600 samples, from sample 960
                assert (view.trim_label.text(), view.kept_label.text()) == ("b.wav", "0.05s of 0.20s kept")
                view.clip_list.setCurrentRow(0)
                view.remove_btn.click()                                   # b, c
                assert samples(view._preview_wav()) == (8000, 1, [2] * 400 + [3] * 2400)
                assert view.time_label.text() == "0.00s / 0.35s"
                # Add Silence puts a silence after the clip that is clicked; the bar sets how long it is.
                view.silence_btn.click()                                  # b, silence, c
                assert [clip.name for clip in view.clips()] == ["b.wav", "Silence", "c.wav"]
                assert view.clip_list.currentRow() == 1 and view.bar.fixed_start
                assert (view.trim_label.text(), view.kept_label.text()) == ("Silence", "0.50s long")
                view.bar.selectionChanged.emit(0, 100)                    # a tenth of a second
                assert view.clip_list.item(1).text() == "2.  Silence   (0.10s)"
                assert samples(view._preview_wav()) == (8000, 1, [2] * 400 + [0] * 800 + [3] * 2400)
                assert view.time_label.text() == "0.00s / 0.45s"
                # The seek bar knows when each sound is heard (from, to, fading in for, fading
                # out for), to colour itself by; the silence between them has no colour.
                heard = lambda: [tuple(round(value, 3) for value in span) for span in view.seek_slider.clip_spans]
                assert heard() == [(0, 0.05, 0, 0), (0.15, 0.45, 0, 0)] and round(view.seek_slider.seconds, 3) == 0.45
                view.clip_list.setCurrentRow(0)
                assert not view.bar.fixed_start                           # a sound again
                # The effects are a slider each, with none of it to begin with.
                assert vars(view.effects()) == {"muffle": 0, "echo": 0, "level": "normal"}
                assert [slider.minimum() for slider in (view.muffle_slider, view.echo_slider)] == [0, 0]
                assert not view.findChildren(gui.QCheckBox)
                # The bar that trims has the colour its clip has in the seek bar: the first
                # sound purple, the second yellow; a silence has none.
                assert view.bar.colour == gui.CLIP_COLOURS[0]
                view.clip_list.setCurrentRow(2)
                assert view.bar.colour == gui.CLIP_COLOURS[1]
                view.clip_list.setCurrentRow(1)
                assert view.bar.colour == gui.SILENCE_COLOUR
                view.clip_list.setCurrentRow(0)
                # Add Fade puts a fade after the clip that is clicked.  It is no sound: between two
                # clips they fade into each other, overlapping for as far as it reaches into both.
                view.fade_btn.click()                                     # b, fade, silence, c
                fade = view.fade_bar
                assert not fade.isHidden() and view.bar.isHidden()        # it has a bar of its own
                # An eighth of a second into each to begin with, but no further than each is long:
                # here that is all of both, b (0.05s) and the silence (0.1s).
                assert view.clip_list.item(1).text() == "2.  Fade Between   (0.15s)"
                assert (view.trim_label.text(), view.kept_label.text()) == ("Fade Between", "0.15s")
                # Its bar is the two clips side by side, each as long as it is and in its colour.
                assert (fade.before, fade.after, fade.fade_out, fade.fade_in) == (50, 100, 50, 100)
                assert list(fade.colours) == [gui.CLIP_COLOURS[0], gui.SILENCE_COLOUR]
                # The two overlap by no more than the shorter one, b, which fades out from its start.
                assert view.time_label.text() == "0.00s / 0.40s"
                assert heard() == [(0, 0.05, 0, 0.05), (0.1, 0.4, 0, 0)]
                fade.fadesChanged.emit(12, 8)                             # as its grips are dragged
                assert view.clip_list.item(1).text() == "2.  Fade Between   (0.02s)"
                assert view.time_label.text() == "0.00s / 0.43s"
                assert heard() == [(0, 0.05, 0, 0.02), (0.13, 0.43, 0, 0)]
                # At the bottom of the list the last clip fades out, as far as the fade reaches
                # into it; at the top the first clip fades in.
                for _ in range(2):
                    view.down_btn.click()                                 # b, silence, c, fade
                assert view.clip_list.item(3).text() == "4.  Fade Out   (0.01s)"
                assert (fade.before, fade.after, fade.fade_out, fade.colours[0]) == (300, 0, 12, gui.CLIP_COLOURS[1])
                assert heard() == [(0, 0.05, 0, 0), (0.15, 0.45, 0, 0.012)]
                for _ in range(3):
                    view.up_btn.click()                                   # fade, b, silence, c
                assert view.clip_list.item(0).text() == "1.  Fade In   (0.01s)"
                assert (fade.before, fade.after, fade.fade_in, fade.colours[1]) == (0, 50, 8, gui.CLIP_COLOURS[0])
                assert view.time_label.text() == "0.00s / 0.45s"         # nothing overlaps
                faded = view._preview_wav()
                assert faded == rc.join_wav_bytes(
                    [(rc.FADE, 0.012, 0.008), (sounds["b.wav"], 960, 400), (None, 0, 0.1), (sounds["c.wav"], 0, 2400)])
                assert rc.wav_info(faded)[2] == 3600 and samples(faded)[2][:3] == [0, 0, 0]
                assert samples(faded)[2][63:65] == [2, 2]
                view.clip_list.setCurrentRow(1)
                assert fade.isHidden() and not view.bar.isHidden() and not view.bar.fixed_start   # a sound again
                # An echo makes the sound longer.
                view.muffle_slider.setValue(40)
                view.echo_slider.setValue(100)
                assert (view._muffle_label.text(), view._echo_label.text()) == ("40%", "100%")
                assert view.time_label.text() == "0.00s / 2.20s"         # seven repeats, 0.25s apart
                assert heard() == [(0, 0.05, 0.008, 0), (0.15, 0.45, 0, 0)] and round(view.seek_slider.seconds, 3) == 2.2
                assert view.more_btn.text() == "Add Clips"
                view.more_btn.click()                                     # back for more: kept with the clips
                return view.result()

            gui.ClipsView.exec = add_more
            window.panel_replace.click()
            assert not os.path.exists(replacement) and window.panel_test.text() == "Back"
            assert [clip.name for clip in window._bank_clips] == ["Fade", "b.wav", "Silence", "c.wav"]
            assert [(clip.start, clip.length) for clip in window._bank_clips[1:]] == [(960, 400), (0, 100), (0, 2400)]
            assert (window._bank_clips[0].fade_out, window._bank_clips[0].fade_in) == (12, 8)
            assert clip_marks() == {"a.wav": "", "b.wav": "Clip 1", "c.wav": "Clip 2"}      # the sounds among them
            # Taking a sound out of the clips on the sound bank leaves the fade and the silence where they are.
            window._select_bank_sound(b)
            assert window.panel_add_clip.text() == "Remove Clip"
            window.panel_add_clip.click()
            assert [clip.name for clip in window._bank_clips] == ["Fade", "Silence", "c.wav"]
            assert clip_marks() == {"a.wav": "", "b.wav": "", "c.wav": "Clip 1"}

            # Back, on the left of Use Clips, goes back to the sound bank with the clips and
            # the effects as they are, as Add Clips does.
            def back(view):
                ending = view.use_btn.parentWidget().layout().itemAt(view.use_btn.parentWidget().layout().count() - 1).layout()
                assert [ending.itemAt(index).widget().text() for index in range(ending.count())] == ["Back", "Use Clips"]
                view.muffle_slider.setValue(45)
                view.clip_list.setCurrentRow(2)
                view.bar.selectionChanged.emit(0, 2000)                   # c: 2000 of its samples
                view.back_btn.click()
                return view.result()

            gui.ClipsView.exec = back
            window.panel_replace.click()                                  # b is picked: it joins the clips
            assert [clip.name for clip in window._bank_clips] == ["Fade", "Silence", "c.wav", "b.wav"]
            assert window._bank_clips[2].length == 2000 and vars(window._bank_effects) == {"muffle": 45, "echo": 100, "level": "normal"}
            assert clip_marks() == {"a.wav": "", "b.wav": "Clip 2", "c.wav": "Clip 1"}
            assert not os.path.exists(replacement) and window.panel_test.text() == "Back"

            # A view that is given up (the sounds changed, the window was closed) drops the clips.
            effects = []
            gui.ClipsView.exec = lambda view: (
                effects.append(vars(view.effects())) or view.reject() or view.result())
            window.panel_replace.click()
            assert effects == [{"muffle": 45, "echo": 100, "level": "normal"}]
            assert window._bank_effects is None
            assert window._bank_clips == [] and set(clip_marks().values()) == {""}
            assert not os.path.exists(replacement) and window.panel_test.text() == "Back"

            # Used: the clips are joined, and how the sound was made is kept: its clips (each
            # one of the sound bank counts as used by the sound) and the effects.
            for path in (c, a):
                window._select_bank_sound(path)
                window.panel_add_clip.click()

            def use_with_silence(view):
                view.silence_btn.click()                                  # c, silence, a
                view.bar.selectionChanged.emit(0, 250)                    # a quarter of a second of it
                view.clip_list.setCurrentRow(0)
                view.bar.selectionChanged.emit(400, 1600)                 # c: 1600 of its samples, from sample 400
                view.clip_list.setCurrentRow(2)
                view.fade_btn.click()                                     # c, silence, a, fade: a fades out
                view.echo_slider.setValue(30)
                view._use_clips()
                return view.result()

            gui.ClipsView.exec = use_with_silence
            window.panel_replace.click()
            with open(replacement, "rb") as f:
                assert f.read() == rc.echo_wav_bytes(rc.join_wav_bytes(
                    [(sounds["c.wav"], 400, 1600), (None, 0, 0.25), (sounds["a.wav"], 0, 800), (rc.FADE, 0.125, 0.125)]), 0.3)
            assert window.panel_test.text() == "Replace" and window.count_label.text() == "1/2 replaced"
            assert wp.load_sound_bank_uses(project) == {target: ["c.wav", "a.wav"]}
            assert wp.sound_bank_users(project) == {os.path.normcase(c): [target], os.path.normcase(a): [target]}
            echo_only = {"muffle": 0, "echo": 30, "level": "normal"}
            assert wp.sound_bank_recipe(project, target) == ([
                {"path": c, "start": 400, "length": 1600, "total": 2400}, {"silence": 0.25},
                {"path": a, "start": 0, "length": 800, "total": 800}, {"fade": {"out": 0.125, "in": 0.125}}], echo_only)
            # Hovered, the sound tells what it was replaced with (a fade is no sound).
            assert window._replacement_tip(target) == "Replaced with:\nc.wav\nSilence (0.25s)\na.wav"

            # The sound bank opened on that sound again: its clips are back, kept as they
            # were and with the effects.  Replace adds the sound that is picked to them.
            window.panel_test.click()
            assert clip_marks() == {"a.wav": "Clip 2", "b.wav": "", "c.wav": "Clip 1"}
            assert window.panel_replace.isEnabled() and not window.panel_add_clip.isEnabled()
            window._select_bank_sound(b)
            assert window.panel_add_clip.text() == "Add Clip"

            def made_again(view):
                assert [clip.name for clip in view.clips()] == ["c.wav", "Silence", "a.wav", "Fade", "b.wav"]
                assert [(clip.start, clip.length) for clip in view.clips() if not clip.is_fade] == [
                    (400, 1600), (0, 250), (0, 800), (0, 1600)]
                assert (view.clips()[3].fade_out, view.clips()[3].fade_in) == (125, 125)
                assert vars(view.effects()) == echo_only and view._echo_label.text() == "30%"
                view.reject()
                return view.result()

            gui.ClipsView.exec = made_again
            window.panel_replace.click()
            assert window._bank_clips == [] and wp.sound_bank_recipe(project, target)[1] == echo_only

            # A sound made while one slider faded every clip into the next: a fade of that
            # length is between each two clips.
            window.panel_test.click()       # Back
            with open(os.path.join(project, wp.SOUND_BANK_USES_NAME), "w") as f:
                f.write('{"%s": {"clips": [{"sound": "b.wav"}, {"silence": 0.1}, {"sound": "a.wav"}], '
                        '"effects": {"fade_seconds": 0.3, "muffle": 35, "echo": 0}}}' % target)
            window.panel_test.click()
            assert [(clip.name, clip.is_fade and (clip.fade_out, clip.fade_in)) for clip in window._bank_clips] == [
                ("b.wav", False), ("Fade", (150, 150)), ("Silence", False), ("Fade", (150, 150)), ("a.wav", False)]
            # A fade kept while it had one length, for which its clips overlapped: it still does.
            kept = gui.Clip.from_record({"fade": 0.25})
            assert (kept.fade_out, kept.fade_in) == (125, 125)
            assert vars(window._bank_effects) == {"muffle": 35, "echo": 0, "level": None}      # none was chosen for it
            # Before that the slider was in percent of half a second, and had a checkbox.
            assert gui.Effects.fade_seconds_of({"fade": 50}) == 0.25
            assert gui.Effects.fade_seconds_of({"fade": True, "fade_amount": 16}) == 0.08
            assert gui.Effects.fade_seconds_of({"fade": False, "fade_amount": 16}) == 0

            # A sound made before this was kept only has its sounds named: they are clips
            # again, whole.  One that has left the sound bank since is left out.
            window.panel_test.click()       # Back
            with open(os.path.join(project, wp.SOUND_BANK_USES_NAME), "w") as f:
                f.write('{"%s": ["b.wav", "gone.wav", "a.wav"]}' % target)
            window.panel_test.click()
            assert [clip.name for clip in window._bank_clips] == ["b.wav", "a.wav"] and window._bank_effects is None
            assert clip_marks() == {"a.wav": "Clip 2", "b.wav": "Clip 1", "c.wav": ""}
            # One made while an effect had a checkbox next to its slider: none of an effect that was not ticked.
            assert vars(gui.Effects.from_record({"muffle": False, "muffle_amount": 100, "echo": True, "echo_amount": 30})) == {
                "muffle": 0, "echo": 30, "level": None}
            assert gui.Effects.from_record({"level": "peak"}).level == "peak"
            assert gui.Effects.from_record({"level": "loudest"}).level is None

            # Muffle applies to what is used: to all the clips joined...
            def use_muffled(view):
                assert view.muffle_slider.value() == 0
                view.play_btn.click()                                     # plays what would be used
                with open(view._temp, "rb") as f:
                    assert samples(f.read())[2] == [2] * 1600 + [1] * 800
                view.muffle_slider.setValue(100)
                assert view.player.playbackState() == gui.QMediaPlayer.StoppedState
                view._use_clips()
                return view.result()

            gui.ClipsView.exec = use_muffled
            window.panel_replace.click()
            joined = rc.join_wav_bytes([(sounds["b.wav"], 0, 1600), (sounds["a.wav"], 0, 800)])
            with open(replacement, "rb") as f:
                muffled = f.read()
            assert muffled == rc.muffle_wav_bytes(joined) and muffled != joined

            # ...and to a single sound, as much as the sliders say; the echo follows the
            # muffling and ends after the sound does.
            def one_with_effects(view):
                # What the sound was made of is back, the Muffle too; the sound that is picked joined it.
                assert [clip.name for clip in view.clips()] == ["b.wav", "a.wav", "c.wav"]
                assert view.muffle_slider.value() == 100
                for _ in range(2):
                    view.clip_list.setCurrentRow(0)
                    view.remove_btn.click()
                view.clip_list.setCurrentRow(0)
                view.bar.selectionChanged.emit(0, 1200)
                assert (view.trim_label.text(), view.kept_label.text()) == ("c.wav", "0.15s of 0.30s kept")
                view.muffle_slider.setValue(30)
                assert view.time_label.text() == "0.00s / 0.15s"
                view.echo_slider.setValue(50)
                assert view.time_label.text() == "0.00s / 0.90s"
                view.echo_slider.setValue(0)                              # none of it again
                assert view.time_label.text() == "0.00s / 0.15s"
                view.echo_slider.setValue(80)
                assert view.time_label.text() == "0.00s / 1.40s"
                view._use_clips()
                return view.result()

            gui.ClipsView.exec = one_with_effects
            window.panel_test.click()
            window._select_bank_sound(c)
            window.panel_replace.click()
            with open(replacement, "rb") as f:
                used = f.read()
            assert used == rc.echo_wav_bytes(rc.muffle_wav_bytes(rc.join_wav_bytes([(sounds["c.wav"], 0, 1200)]), 0.3), 0.8)
            assert rc.wav_info(used) == (8000, 1, 1200 + 5 * 2000)

            # The volume: last of all the replacement is made as loud as the original, which is
            # 400 all through here, at its peak or on average.
            def as_loud_as_the_original(view):
                assert [clip.name for clip in view.clips()] == ["c.wav", "a.wav"]
                view.muffle_slider.setValue(0)
                view.echo_slider.setValue(0)
                assert view.level_buttons["normal"].isChecked()
                assert samples(view._preview_wav())[2] == [3] * 1200 + [1] * 800
                view.play_btn.click()
                view.level_buttons["peak"].click()                        # what is played is made anew
                assert view._preview_stale and view.player.playbackState() == gui.QMediaPlayer.StoppedState
                assert samples(view._preview_wav())[2] == [400] * 1200 + [133] * 800
                view.level_buttons["average"].click()
                assert samples(view._preview_wav())[2] == [498] * 1200 + [166] * 800
                view.muffle_slider.setValue(100)                          # after the effects
                assert view._preview_wav() == rc.match_level_wav_bytes(
                    rc.muffle_wav_bytes(view._trimmed_wav()), view._original_wav, rc.LEVEL_AVERAGE)
                view.muffle_slider.setValue(0)
                assert vars(view.effects()) == {"muffle": 0, "echo": 0, "level": "average"}
                view._use_clips()
                return view.result()

            gui.ClipsView.exec = as_loud_as_the_original
            window.panel_test.click()
            window._select_bank_sound(a)
            window.panel_replace.click()
            with open(replacement, "rb") as f:
                assert samples(f.read()) == (8000, 1, [498] * 1200 + [166] * 800)
            # It is kept with how the sound was made, and is back with that.
            assert wp.sound_bank_recipe(project, target)[1] == {"muffle": 0, "echo": 0, "level": "average"}
            window.panel_test.click()
            assert window._bank_effects.level == "average"
            choices = []
            gui.ClipsView.exec = lambda view: choices.append(
                [(button.isChecked(), button.isEnabled()) for button in view.level_buttons.values()]) or view._back_to_bank()
            window.panel_replace.click()
            # Without the original there is nothing to be as loud as: the sound is left as it is.
            window._original_wav = lambda keys: None
            try:
                window.panel_replace.click()
            finally:
                del window._original_wav
            assert choices == [[(False, True), (True, True), (False, True)], [(True, True), (False, False), (False, False)]]
            window.panel_test.click()       # Back

            # A sound that was not made on the sound bank has nothing to bring back.
            wp.set_sound_bank_use(project, target)
            assert window._replacement_tip(target) == "Replaced with a sound that is not from the Sound Bank"
            window.panel_test.click()
            assert window._bank_clips == [] and not window.panel_replace.isEnabled()
            window.panel_test.click()       # Back

            # The bar that trims: either end of the kept part is dragged to cut the sound
            # shorter, and its middle to move it.  Here a pixel is a sample.
            from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer
            from PySide6.QtGui import QMouseEvent
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QLabel, QListWidget

            bar = gui.CropBar(1000)
            bar.resize(1000, 44)
            kept = []
            bar.selectionChanged.connect(lambda start, length: kept.append((start, length)))

            def mouse(kind, x, button=Qt.LeftButton, on=None):
                at = QPointF(x, 20)
                held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
                app.sendEvent(on or bar, QMouseEvent(kind, at, (on or bar).mapToGlobal(at), button, held, Qt.NoModifier))

            def drag(start, end, on=None):
                mouse(QEvent.MouseButtonPress, start, on=on)
                mouse(QEvent.MouseMove, end, on=on)
                mouse(QEvent.MouseButtonRelease, end, on=on)
                return (bar.start, bar.length) if on is None else (on.fade_out, on.fade_in)

            mouse(QEvent.MouseMove, 500, Qt.NoButton)       # only moving over it changes nothing
            assert drag(4, 304) == (300, 700)               # its start, by the grip there
            assert drag(996, 596) == (300, 300)             # its end
            assert drag(450, 350) == (200, 300)             # all of it, by its middle
            assert drag(800, 100) == (200, 300)             # the sound outside it holds nothing
            assert drag(350, 2000) == (700, 300) and drag(850, -2000) == (0, 300)       # never past the sound
            assert drag(2, 2000) == (299, 1) and drag(303, 2000) == (299, 701)          # nor to nothing
            assert kept == [(300, 700), (300, 300), (200, 300), (700, 300), (0, 300), (299, 1), (299, 701)]
            # A silence starts where the bar does: only its end is dragged.
            bar.set_total(1000, fixed_start=True)
            bar.set_selection(0, 400)
            assert drag(2, 300) == (0, 400) and drag(200, 600) == (0, 400)
            assert drag(398, 148) == (0, 150) and drag(149, 5000) == (0, 1000)
            bar.deleteLater()

            # The bar for a fade: the clip ahead of it and the clip after it side by side, with
            # a grip on each side of where they meet.  Here a pixel is a unit: the clips
            # meet at 600 and fade into each other from 500 to 650.
            fades = gui.FadeBar()
            fades.resize(1000, 44)
            fades.set_fade(600, 400, 100, 50, gui.CLIP_COLOURS)
            set_to = []
            fades.fadesChanged.connect(lambda out, into: set_to.append((out, into)))
            assert drag(495, 395, fades) == (200, 50)       # the grip on the left: where the fade begins
            assert drag(655, 705, fades) == (200, 100)      # the grip on the right: where it ends
            # Neither is dragged past where the clips meet; there, each is taken hold of on its side.
            assert drag(395, 900, fades) == (0, 100) and drag(705, 100, fades) == (0, 0)
            # Each is dragged as far as the end of its clip: the fade can be all of both.
            assert drag(595, -2000, fades) == (600, 0) and drag(605, 2000, fades) == (600, 400)
            assert drag(500, 300, fades) == (600, 400)      # between the grips nothing is held
            assert drag(5, 505, fades) == (100, 400) and drag(995, 895, fades) == (100, 300)
            assert set_to == [(200, 50), (200, 100), (0, 100), (0, 0), (600, 0), (600, 400), (100, 400), (100, 300)]
            # A fade at the top of the list has the clip after it only, and one grip (the bar
            # is that clip, so 2.5 pixels are a unit here).
            fades.set_fade(0, 400, 0, 100, (gui.SILENCE_COLOUR, gui.CLIP_COLOURS[0]))
            assert list(fades._grips()) == ["in"] and drag(255, 505, fades) == (0, 200)
            fades.deleteLater()

            # Trimming is done inside the window: it takes the place of the list of
            # sounds and of the player under it, which are back once it is done.
            import traceback

            class Windows(QObject):
                shown = []

                def eventFilter(self, source, event):
                    if event.type() == QEvent.Show and source.isWidgetType() and source.isWindow():
                        self.shown.append(source)
                    return False

            ui = window.ui
            around = (ui.stacked_pages, ui.frame, ui.frame_1_create_brwsd, ui.frame_4_create_wzsound_hd,
                      ui.button_load_project)
            usual = (window.count_label, ui.sound_effects_edit, window.sound_bank_bar, window.sound_bank_list,
                     window.player_panel)
            state = lambda: [widget.isVisible() for widget in usual]
            gui.ClipsView.exec = show_clips
            window.show()
            app.processEvents()
            assert state() == [True, True, False, False, True]

            def trim(act, *shown_before):
                """Replace; once the view is shown, tell what is there and ``act`` on it."""
                seen = {}

                def look():
                    view = window._trim_view
                    if view is None:
                        QTimer.singleShot(0, look)
                        return
                    try:
                        app.processEvents()
                        # The colour of the seek bar's groove at 30% and at 85% of its length.
                        bar = view.seek_slider.grab().toImage()
                        colour = lambda share: bar.pixelColor(int(bar.width() * share), bar.height() // 2).getRgb()[:3]
                        seen.update(
                            view=view, state=state(), colours=(colour(0.3), colour(0.85)),
                            around=all(widget.isVisibleTo(window) and widget.isEnabled() for widget in around),
                            inside=view.isVisible() and not view.isWindow() and ui.verticalLayout_2.indexOf(view) >= 0,
                            texts=[label.text() for label in view.findChildren(QLabel)
                                   if label is not view.original_time],     # that one is as long as the game's sound
                            clips=[lists.count() for lists in view.findChildren(QListWidget)])
                        act(view)
                    except Exception:
                        seen["error"] = traceback.format_exc()
                        view.reject()

                watcher = Windows()
                app.installEventFilter(watcher)
                try:
                    QTimer.singleShot(0, look)
                    window.panel_replace.click()
                finally:
                    app.removeEventFilter(watcher)
                assert "error" not in seen, seen["error"]
                assert not watcher.shown, watcher.shown                 # no window of its own
                assert seen["inside"] and seen["around"] and seen["state"] == [False] * 5, seen
                assert window._trim_view is None and ui.verticalLayout_2.indexOf(seen["view"]) < 0
                return seen

            bank_state = [False, False, True, True, True]
            window.panel_test.click()
            assert state() == bank_state
            for path in (b, a):
                window._select_bank_sound(path)
                window.panel_add_clip.click()
            seen = trim(lambda view: view.use_btn.click())
            # The seek bar shows which clip is heard when: b for two thirds of it in purple,
            # then a in yellow.
            assert seen["colours"] == gui.CLIP_COLOURS, seen["colours"]
            # Under what it is for come the clips, the original sound and the replacement with
            # its effects, each panel under its name: nothing explains it there.
            assert seen["clips"] == [2] and seen["texts"] == [
                "Replacing " + window._row_buttons[target][0].text(), "Original Sound", "Replacement Sound",
                "Muffle", "0%", "Echo", "0%", "b.wav", "0.20s of 0.20s kept", "0.00s / 0.30s"], seen["texts"]
            assert state() == [True, True, False, False, True]         # used: the project's sounds again
            with open(replacement, "rb") as f:
                used = f.read()
            assert samples(used) == (8000, 1, [2] * 1600 + [1] * 800)
            assert window.panel_test.text() == "Replace"
            # The row of the sound shows that as its tooltip, made up when it is asked for.
            from PySide6.QtGui import QHelpEvent
            row = window._row_buttons[target][0]
            app.sendEvent(row, QHelpEvent(QEvent.ToolTip, QPoint(5, 5), row.mapToGlobal(QPoint(5, 5))))
            assert gui.QToolTip.text() == "Replaced with:\nb.wav\na.wav" and not row.toolTip()
            gui.QToolTip.hideText()

            # Opened again, the sound bank has those clips back and the sound that is picked
            # joins them.  Escape goes back to the sound bank, as Back does: the clips are kept.
            window.panel_test.click()
            window._select_bank_sound(c)
            seen = trim(lambda view: QTest.keyClick(view, Qt.Key_Escape))
            assert seen["clips"] == [3] and seen["texts"][7:] == ["b.wav", "0.20s of 0.20s kept", "0.00s / 0.60s"]
            assert state() == bank_state and window.panel_test.text() == "Back"
            assert [clip.name for clip in window._bank_clips] == ["b.wav", "a.wav", "c.wav"]

            # The sounds are set up again while one is trimmed: that gives the trimming up.
            trim(lambda view: window.populate_sound_rows())
            assert state() == [True, True, False, False, True] and window.panel_test.text() == "Replace"

            # So does closing the window.
            window.select_sound(target)
            window.panel_test.click()
            window._select_bank_sound(c)
            trim(lambda view: window.close())
            with open(replacement, "rb") as f:
                assert f.read() == used
        finally:
            gui.ClipsView.exec = show_clips
            window.project_state_timer.stop()
            window.media_player.setSource(gui.QUrl())
            window.close()
            app.processEvents()
        print("CLIPS TESTS PASSED")


if __name__ == "__main__":
    test_hash_convert()
    test_hd_numbering_and_hd_only_sounds()
    test_convert_keeps_one_file_per_game_sound()
    test_instruction_editor()
    test_merged_instructions()
    test_long_tasks_run_behind_a_progress_window()
    test_edited_descriptions_are_saved_to_a_copy()
    test_manifest_is_reread_when_it_changes()
    test_setup_again_keeps_replacements_of_renamed_sounds()
    test_patch_encodes_replacements_from_wavs()
    test_sounds_shared_between_files()
    test_convert_scan_on_rebuilt_files()
    test_uploads_are_checked_sound_by_sound()
    test_project_info_after_the_archive()
    test_converted_project_takes_a_free_name()
    test_load_offers_the_project_opened_last()
    test_project_sounds_follow_its_instructions()
    test_arrow_keys_step_through_the_rows_shown()
    test_instruction_sounds_are_extracted_to_folders()
    test_replacing_with_a_sound_from_the_sound_bank()
    test_clips_are_joined_into_one_replacement()
    test_default_volume_of_replacements()
