# This Python file uses the following encoding: utf-8
import sys
import os
import io
import json
import wave
import array
import wzsound_data as wd
import wav_project as wp
import instruction_editor as ie
import project_info
import rwav_converter
import re
import tempfile
import yaml
import shutil
import subprocess

from PySide6.QtWidgets import QDialog, QFileDialog, QApplication, QMainWindow, QMessageBox, QInputDialog, QPushButton, QVBoxLayout, QHBoxLayout, QWidget, QLineEdit, QLabel, QListWidget, QListWidgetItem, QSlider, QRadioButton, QButtonGroup, QFrame, QAbstractItemView, QCheckBox, QScrollArea, QSizePolicy, QGridLayout, QToolTip, QStyle, QStyleOptionSlider, QComboBox
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter, QPalette, QPolygonF, QFontInfo, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QDrag, QPainterPath, QLinearGradient, QCursor, QHoverEvent
from PySide6.QtCore import QTimer, Signal, QEvent, Qt, QUrl, QPoint, QPointF, QRectF, QEventLoop, QThread, QSignalBlocker, QMimeData
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QAudioDecoder, QAudioFormat

# Try importing ui_form from current directory or GUI folder
try:
        from ui_form import Ui_WZSPI_MainWindow
except ImportError:
        try:
                from GUI.ui_form import Ui_WZSPI_MainWindow
        except ImportError as e:
                raise ImportError("Could not import Ui_WZSPI_MainWindow from ui_form or GUI.ui_form") from e

# Try importing hover_text from current directory or GUI folder
try:
        from hover_text import get_hover_descriptions
except ImportError:
        try:
                from GUI.hover_text import get_hover_descriptions
        except ImportError as e:
                raise ImportError("Could not import get_hover_descriptions from hover_text or GUI.hover_text") from e

# Try importing hover_editor from current directory or GUI folder
try:
        import hover_editor
except ImportError:
        try:
                from GUI import hover_editor
        except ImportError as e:
                raise ImportError("Could not import hover_editor or GUI.hover_editor") from e

# Try importing ui_success from current directory or GUI folder
try:
        from ui_success import Ui_Dialog_Success
except ImportError:
        try:
                from GUI.ui_success import Ui_Dialog_Success
        except ImportError as e:
                raise ImportError("Could not import Ui_Dialog_Success from ui_success or GUI.ui_success") from e

# Try importing ui_progress from current directory or GUI folder
try:
        from ui_progress import Ui_Dialog_Progress
except ImportError:
        try:
                from GUI.ui_progress import Ui_Dialog_Progress
        except ImportError as e:
                raise ImportError("Could not import Ui_Dialog_Progress from ui_progress or GUI.ui_progress") from e

# Widget property naming the widget's entry in hover_text.py.
HOVER_KEY = "hover_key"
# The property of a row of the project's sounds that names its sound (the WAV's file name).
SOUND_FILE_KEY = "sound_file"

# Settings stored in ProgramData/settings.json.
SETTINGS_DEFAULTS = {
        "hide_descriptions": False,
        "reduce_hd_output": False,
        "auto_play_on_click": False,
        "start_on_modified": True,
        "start_expanded": True,
        # How loud a replacement is made when it does not say itself: one of ``LEVELS``.
        "default_level": rwav_converter.LEVEL_NORMAL,
}

def is_valid_filename(name):
        # Only allow letters, numbers, spaces, underscores, and dashes
        return bool(re.fullmatch(r'[A-Za-z0-9 _-]+', name))


def format_name(name: str) -> str:
        parts = name.replace(" ", "_").split("_")
        formatted_parts = [part.capitalize() for part in parts if part]
        return "_".join(formatted_parts)

class ProgressDialog(QDialog):
        """The window shown while a long task runs.

        Closing it asks the task to stop (``cancelled``); the window stays until the
        task has stopped and ``finish`` is called.
        """

        cancelled = Signal()

        def __init__(self, parent=None, generated_text_message: str = ""):
                super().__init__(parent)
                self.ui = Ui_Dialog_Progress()
                self.ui.setupUi(self)
                self._finished = False

                self.ui.generated_text.setText(generated_text_message)
                self.ui.progressBar.setStyleSheet("""
                        QProgressBar {
                                height: 20px;
                                border: 1px solid #888;
                                border-radius: 5px;
                                background-color: #e0e0e0;
                                text-align: center;
                                font-weight: bold;
                                color: black;
                        }
                        QProgressBar::chunk {
                                background-color: #8950ba;
                                border-radius: 5px;
                        }
                """)

        def finish(self):
                self._finished = True
                self.accept()

        def reject(self):
                # Escape or the close button, while the task is still running.
                if self._finished:
                        super().reject()
                        return
                self.cancelled.emit()
                self.ui.generated_text.setText("Cancelling...")

        def closeEvent(self, event):
                if self._finished:
                        event.accept()
                else:
                        self.reject()
                        event.ignore()


class _TaskThread(QThread):
        """Runs ``task(self)`` away from the window's thread.

        The task reports with ``update`` and polls ``cancel``; neither touches a
        widget, so both are safe to use from the task.
        """

        def __init__(self, task):
                super().__init__()
                self._task = task
                self.cancel = {"cancelled": False}
                self.progress = (0, 0)
                self.result = None
                self.error = None

        def update(self, done, total, _name=""):
                self.progress = (done, total)

        def run(self):
                try:
                        self.result = self._task(self)
                except Exception as error:
                        self.error = error


def run_with_progress(parent, title, text, task, render=None):
        """Run ``task(run)`` on a background thread behind a progress window.

        The window is on screen before the task starts and stays responsive while
        it runs, because the task is not on the window's thread.  That also means
        the task must not touch any widget: it gets ``run.update(done, total)`` to
        use as its progress callback and ``run.cancel``, the ``{"cancelled": bool}``
        flag set when the user closes the window.

        ``render(dialog, done, total)`` replaces the default percentage display.
        Returns ``(what the task returned, whether the user cancelled)``; an error
        raised by the task is raised here.
        """
        dialog = ProgressDialog(QApplication.activeModalWidget() or parent, generated_text_message=text)
        dialog.setWindowTitle(title)
        dialog.setModal(True)       # nothing else can be started while the task runs
        worker = _TaskThread(task)
        worker.setStackSize(16 * 1024 * 1024)
        dialog.cancelled.connect(lambda: worker.cancel.update(cancelled=True))

        def refresh():
                if worker.cancel["cancelled"]:
                        return
                done, total = worker.progress
                if render is not None:
                        render(dialog, done, total)
                else:
                        dialog.ui.progressBar.setValue(int(done / total * 100) if total else 0)

        refresh()
        timer = QTimer(dialog)
        timer.timeout.connect(refresh)
        timer.start(50)
        loop = QEventLoop()
        worker.finished.connect(loop.quit)

        dialog.show()
        QApplication.processEvents()
        worker.start()
        loop.exec()
        worker.wait()

        timer.stop()
        cancelled = worker.cancel["cancelled"]
        dialog.finish()
        dialog.deleteLater()
        if worker.error is not None:
                raise worker.error
        return worker.result, cancelled


class SuccessDialog(QDialog):
        """Tells the user the project's sounds are ready."""

        def __init__(self, parent=None):
                super().__init__(parent)
                self.ui = Ui_Dialog_Success()
                self.ui.setupUi(self)
                self.ui.pushButton.clicked.connect(self.close)

                hook_hover = getattr(parent, "hook_hover", None)
                if hook_hover:
                        hook_hover(self.ui.pushButton, "success_close_button")


# The rows of the sound lists (by their entry of hover_text.py): the arrow keys
# step through them.
SOUND_ROW_HOVER_KEYS = {"sound_row_button", "sound_bank_row_button", "browser_sound_row"}

# While the sound bank is shown these inputs do something else, so they
# describe themselves with another entry of hover_text.py.
SOUND_BANK_HOVER_KEYS = {
        "panel_test": "panel_test_back",
        "radio_original": "radio_original_sound_bank",
        "radio_modified": "radio_modified_sound_bank",
}

# Sounds of the sound bank being dragged: their paths, one on each line.
SOUND_BANK_MIME = "application/x-wzspi-sound-bank-sounds"
# Set once on the list: a stylesheet for each of hundreds of rows is slow.  A
# row that is marked has the property "marked"; the one that is picked shows
# that it is marked too.
SOUND_BANK_LIST_STYLE = (
        "SoundBankRow { text-align: left; padding: 3px 6px; } "
        'SoundBankRow[marked="true"] { background-color: #2d1245; } '
        'SoundBankRow[marked="true"]:checked { background-color: #2d1245; border: 1px solid #a0a0a0; }')
SOUND_BANK_HEADER_STYLE = (
        "QPushButton { text-align: left; padding: 4px 6px; font-weight: bold; "
        "background-color: %s; border: none; }")
SOUND_BANK_HIGHLIGHT = "#2d1245"

SOUND_FILE_FILTER = (
        "Sound Files (*.wav *.mp3 *.ogg *.oga *.opus *.flac *.m4a *.aac *.wma *.aiff *.aif *.mp4 *.webm);;"
        "All Files (*)"
)

# Give up on a file whose decoder stops delivering audio for this long.
DECODE_STALL_MS = 30000


def _pcm16_bytes(raw, sample_format):
        """A decoded buffer's samples as little-endian 16-bit PCM."""
        formats = QAudioFormat.SampleFormat
        if sample_format == formats.Int16:
                return raw
        np = rwav_converter._np
        if sample_format == formats.UInt8:
                if np is not None:
                        return ((np.frombuffer(raw, np.uint8).astype("<i2") - 128) * 256).tobytes()
                return array.array("h", ((value - 128) * 256 for value in raw)).tobytes()
        if sample_format == formats.Int32:
                if np is not None:
                        return (np.frombuffer(raw, "<i4") >> 16).astype("<i2").tobytes()
                values = array.array("i", raw[:len(raw) // 4 * 4])
                return array.array("h", (value >> 16 for value in values)).tobytes()
        if sample_format == formats.Float:
                if np is not None:
                        scaled = np.nan_to_num(np.frombuffer(raw, "<f4")) * 32767.0
                        return np.clip(np.rint(scaled), -32768, 32767).astype("<i2").tobytes()
                values = array.array("f", raw[:len(raw) // 4 * 4])
                return array.array("h", (
                        max(-32768, min(32767, int(round(value * 32767.0)))) if value == value else 0
                        for value in values)).tobytes()
        raise ValueError("unsupported sample format")


def decode_sound_file(path):
        """Decode a sound file of any format Qt can read (MP3, OGG, FLAC, ...).

        Returns ``(wav_bytes, sample_rate, num_samples)`` as 16-bit PCM with the
        file's own sample rate and channels.
        """
        decoder = QAudioDecoder()
        decoder.setSource(QUrl.fromLocalFile(os.path.abspath(path)))
        loop = QEventLoop()
        stall = QTimer()
        stall.setSingleShot(True)
        chunks, layout, problems, done = [], {}, [], []

        def finish(problem=None):
                if problem:
                        problems.append(problem)
                done.append(True)
                loop.quit()

        def on_buffer():
                stall.start(DECODE_STALL_MS)
                while decoder.bufferAvailable():
                        buffer = decoder.read()
                        if not buffer.isValid():
                                continue
                        fmt = buffer.format()
                        if not layout:
                                layout.update(rate=fmt.sampleRate(), channels=fmt.channelCount())
                        try:
                                chunks.append(_pcm16_bytes(
                                        bytes(buffer.constData())[:buffer.byteCount()], fmt.sampleFormat()))
                        except ValueError as exc:
                                finish(str(exc))
                                return

        decoder.bufferReady.connect(on_buffer)
        decoder.finished.connect(lambda: finish())
        decoder.error.connect(lambda *_: finish(decoder.errorString() or "the file could not be decoded"))
        stall.timeout.connect(lambda: finish("the file took too long to decode"))
        decoder.start()
        if not done:
                stall.start(DECODE_STALL_MS)
                # Clicks are held back so nothing else can start while the file decodes.
                loop.exec(QEventLoop.ExcludeUserInputEvents)
        stall.stop()
        decoder.stop()

        if problems:
                raise ValueError(problems[0])
        channels, rate = layout.get("channels", 0), layout.get("rate", 0)
        pcm = b"".join(chunks)
        if not pcm or channels <= 0 or rate <= 0:
                raise ValueError("no audio was found in the file")

        frame = 2 * channels
        num_samples = len(pcm) // frame
        out = io.BytesIO()
        with wave.open(out, "wb") as wav:
                wav.setnchannels(channels)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(pcm[:num_samples * frame])
        return out.getvalue(), rate, num_samples


def read_sound_as_wav(path):
        """``(wav_bytes, sample_rate, num_samples)`` for any sound file.

        A WAV that is already 16-bit PCM is returned as it is; everything else
        is converted.
        """
        with open(path, "rb") as handle:
                data = handle.read()
        try:
                sample_rate, _channels, num_samples = rwav_converter.wav_info(data)
                return data, sample_rate, num_samples
        except Exception:
                return decode_sound_file(path)


class SettingsDialog(QDialog):
        """Program settings; every change applies and is saved straight away."""

        def __init__(self, window):
                super().__init__(window)
                self.window_ = window
                self.setWindowTitle("Settings")
                layout = QVBoxLayout(self)

                def checkbox(text, checked, hover_key, on_toggle):
                        box = QCheckBox(text)
                        box.setChecked(checked)
                        box.toggled.connect(on_toggle)
                        window.hook_hover(box, hover_key)
                        layout.addWidget(box)
                        return box

                settings = window.settings
                checkbox("Hide Descriptions", settings["hide_descriptions"], "settings_hide_descriptions",
                         lambda on: window._set_setting("hide_descriptions", on))
                self.check_reduce_hd = checkbox("Reduce HD Output", window.reduce_hd_active(),
                                                "settings_reduce_hd", self._on_reduce_hd_toggled)
                # Only makes sense once an HD WZSound exists.
                self.check_reduce_hd.setEnabled(window._has_wzsound("HD"))
                checkbox("Auto Play on Click", settings["auto_play_on_click"], "settings_auto_play",
                         lambda on: window._set_setting("auto_play_on_click", on))
                checkbox("Start on Modified", settings["start_on_modified"], "settings_start_on_modified",
                         lambda on: window._set_setting("start_on_modified", on))
                checkbox("Start Expanded", settings["start_expanded"], "settings_start_expanded",
                         lambda on: window._set_setting("start_expanded", on))

                # How loud a replacement is made to begin with, and those that do not say themselves.
                level_label = QLabel("Default DB")
                self.combo_default_level = QComboBox()
                for level, name, _hover_key in LEVELS:
                        self.combo_default_level.addItem(name, level)
                self.combo_default_level.setCurrentIndex(self.combo_default_level.findData(settings["default_level"]))
                self.combo_default_level.currentIndexChanged.connect(
                        lambda index: window.set_default_level(self.combo_default_level.itemData(index)))
                level_row = QHBoxLayout()
                level_row.addWidget(level_label)
                level_row.addWidget(self.combo_default_level, 1)
                layout.addLayout(level_row)
                for widget in (level_label, self.combo_default_level):
                        window.hook_hover(widget, "settings_default_level")

                close_button = QPushButton("Close")
                close_button.clicked.connect(self.accept)
                window.hook_hover(close_button, "settings_close_button")
                row = QHBoxLayout()
                row.addStretch(1)
                row.addWidget(close_button)
                layout.addLayout(row)

        def _on_reduce_hd_toggled(self, checked):
                # Turning it on can fail or be cancelled; show the state it ended up in.
                result = self.window_.set_reduce_hd(checked)
                self.check_reduce_hd.blockSignals(True)
                self.check_reduce_hd.setChecked(result)
                self.check_reduce_hd.blockSignals(False)


# The colours of the clips that a replacement is put together from, in turn:
# of the first sound, of the second, of the third (the first again) and so on.
# The seek bar shows them while they play and the bars that trim them have them.
CLIP_COLOURS = ((137, 80, 186), (232, 190, 64))
# A silence among them has no colour.
SILENCE_COLOUR = (150, 150, 150)


def paint_grip(painter, x, height, colour, held):
        """Paint a grip to take hold of, ``CropBar.GRIP`` wide from ``x``, on a bar
        that is ``height`` high and of ``colour``."""
        painter.setBrush(QColor(255, 255, 255) if held else colour.lighter(165))
        painter.drawRoundedRect(QRectF(x, 2, CropBar.GRIP, height - 4), 5, 5)
        painter.setBrush(colour.darker(170))
        for groove in (-2.5, 1.0):
                painter.drawRect(QRectF(x + CropBar.GRIP / 2 + groove, height / 2 - 7, 1.5, 14))


class CropBar(QWidget):
        """The whole sound as a grey bar, with the part of it that is kept in the
        colour of the clip.

        The kept part is cut shorter by dragging either of its ends, where a
        grip is drawn, and moved along the sound by dragging its middle.  With
        ``fixed_start`` it always starts where the bar does and only its end is
        dragged: that is how the length of a silence is set.
        """

        selectionChanged = Signal(int, int)     # where the kept part starts and how long it is, in samples
        GRIP = 12       # how wide the grip at each end is, in pixels
        REACH = 5       # how far outside the kept part an end can still be taken hold of

        def __init__(self, total_samples, parent=None):
                super().__init__(parent)
                self.total = max(1, total_samples)
                self.start = 0
                self.length = self.total
                self.fixed_start = False
                self.colour = CLIP_COLOURS[0]
                self._drag = None       # what the mouse holds: "left", "right" (an end) or "move"
                self._drag_dx = 0.0     # from what it holds to the mouse, in pixels
                self._hover = None      # what the mouse is over, in the same words
                self.setMinimumHeight(44)
                self.setMouseTracking(True)

        def set_total(self, total_samples, fixed_start=False, colour=CLIP_COLOURS[0]):
                """Show another sound; follow with ``set_selection``."""
                self.total = max(1, total_samples)
                self.fixed_start = fixed_start
                self.colour = colour

        def set_selection(self, start, length):
                self.start = start
                self.length = length
                self.update()

        def _edges(self):
                """Where the kept part begins and ends, in pixels."""
                width = self.width()
                left = self.start / self.total * width
                return left, max(left + 2.0, (self.start + self.length) / self.total * width)

        def _part_at(self, x):
                """What a press at ``x`` takes hold of: an end of the kept part ("left"
                or "right"), the part itself ("move") or nothing (``None``)."""
                left, right = self._edges()
                grip = self._grip(left, right)
                if not self.fixed_start and left - self.REACH <= x <= left + grip:
                        return "left"
                if right - grip <= x <= right + self.REACH:
                        return "right"
                if not self.fixed_start and left < x < right:
                        return "move"
                return None

        def _grip(self, left, right):
                """How wide the grip at an end of the kept part is, in pixels."""
                return min(self.GRIP, (right - left) / (1 if self.fixed_start else 3))

        def _point_out(self, part):
                """Show, by the cursor and the colour, what the mouse is over or holds."""
                self._hover = part
                if part in ("left", "right"):
                        self.setCursor(Qt.SizeHorCursor)
                elif part == "move":
                        self.setCursor(Qt.ClosedHandCursor if self._drag else Qt.OpenHandCursor)
                else:
                        self.unsetCursor()
                self.update()

        def paintEvent(self, event):
                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                width, height = self.width(), self.height()
                usable = self.isEnabled()
                # The whole sound.
                painter.setBrush(QColor(78, 78, 78) if usable else QColor(58, 58, 58))
                painter.drawRoundedRect(QRectF(0, 9, width, height - 18), 4, 4)
                # The part of it that is kept.
                left, right = self._edges()
                held = self._drag or self._hover
                kept = QColor(*self.colour) if usable else QColor(88, 84, 92)
                painter.setBrush(kept.lighter(115) if held == "move" else kept)
                painter.drawRoundedRect(QRectF(left, 2, right - left, height - 4), 5, 5)
                # Its ends: a grip each, to take hold of.
                grip = self._grip(left, right)
                if usable and grip >= 2:
                        for part, x in (("left", left), ("right", right - grip))[self.fixed_start:]:
                                if grip >= 8:
                                        paint_grip(painter, x, height, kept, held == part)
                                else:
                                        painter.setBrush(QColor(255, 255, 255) if held == part else kept.lighter(165))
                                        painter.drawRoundedRect(QRectF(x, 2, grip, height - 4), 5, 5)
                painter.end()

        def mousePressEvent(self, event):
                x = event.position().x()
                part = self._part_at(x)
                if event.button() != Qt.LeftButton or part is None:
                        return
                left, right = self._edges()
                self._drag = part
                self._drag_dx = x - (right if part == "right" else left)
                self._point_out(part)

        def mouseMoveEvent(self, event):
                x = event.position().x()
                if self._drag is None:
                        part = self._part_at(x)
                        if part != self._hover:
                                self._point_out(part)
                        return
                sample = int(round((x - self._drag_dx) / max(1, self.width()) * self.total))
                end = self.start + self.length
                if self._drag == "left":
                        start = max(0, min(sample, end - 1))
                        length = end - start
                elif self._drag == "right":
                        start = self.start
                        length = max(1, min(sample, self.total) - start)
                else:
                        start = max(0, min(sample, self.total - self.length))
                        length = self.length
                if (start, length) != (self.start, self.length):
                        self.set_selection(start, length)
                        self.selectionChanged.emit(start, length)

        def mouseReleaseEvent(self, event):
                if self._drag is not None:
                        self._drag = None
                        self._point_out(self._part_at(event.position().x()))

        def leaveEvent(self, event):
                if self._drag is None and self._hover is not None:
                        self._point_out(None)


class FadeBar(QWidget):
        """What a fade does, to see and to set.

        The bar is the clip ahead of the fade followed by the clip after it,
        each as long as it is and in its colour.  A line marks where the two
        meet.  On each side of the line is a grip: between the two grips the
        clips fade into each other, the first getting quieter while the second
        gets louder, which is drawn as one slope from the first grip to the
        second.  (For that long they are heard together, the end of the first
        over the start of the second: they overlap, though never for longer
        than the shorter clip is.)  Neither grip is dragged past the line; each
        can be dragged to the far end of its clip.

        A fade that has no clip ahead of it shows the clip after it only, which
        fades in up to its grip; one that has no clip after it shows the clip
        ahead of it, which fades out from its grip.
        """

        fadesChanged = Signal(int, int)         # how far the fade reaches into the first clip and into the second
        REACH = 5       # how far outside a grip it can still be taken hold of, in pixels

        def __init__(self, parent=None):
                super().__init__(parent)
                self.before = self.after = 0            # how long the two clips are (0: there is no such clip)
                self.fade_out = self.fade_in = 0        # how far the fade reaches into each, in the unit of those
                self.colours = (SILENCE_COLOUR, SILENCE_COLOUR)
                self._drag = None       # the grip the mouse holds: "out" or "in"
                self._drag_dx = 0.0     # from where that grip points to the mouse, in pixels
                self._hover = None      # the grip the mouse is over
                self.setMinimumHeight(44)
                self.setMouseTracking(True)

        def set_fade(self, before, after, fade_out, fade_in, colours):
                """Show a fade: between clips ``before`` and ``after`` long and of
                ``colours``, reaching ``fade_out`` into the first and ``fade_in``
                into the second."""
                self.before, self.after = max(0, before), max(0, after)
                self.fade_out, self.fade_in = min(max(0, fade_out), self.before), min(max(0, fade_in), self.after)
                self.colours = colours
                self.update()

        def _places(self):
                """In pixels: where the clips meet, where the fade begins and where it ends."""
                scale = self.width() / max(1, self.before + self.after)
                meet = self.before * scale
                return meet, meet - self.fade_out * scale, meet + self.fade_in * scale

        def _grips(self):
                """Where each grip is drawn: ``{"out" or "in": its left edge}``.  A grip
                lies outside the fade, so the two never cover each other."""
                _meet, fades_from, faded_at = self._places()
                grips = {}
                if self.before:
                        grips["out"] = max(0.0, fades_from - CropBar.GRIP)
                if self.after:
                        grips["in"] = min(self.width() - CropBar.GRIP, faded_at)
                return grips

        def _part_at(self, x):
                """The grip a press at ``x`` takes hold of: "out", "in" or ``None``."""
                meet = self._places()[0]
                near = [part for part, left in self._grips().items()
                        if left - self.REACH <= x <= left + CropBar.GRIP + self.REACH]
                if len(near) == 2:
                        return "out" if x < meet else "in"      # the side of the line it is on tells
                return near[0] if near else None

        def _point_out(self, part):
                self._hover = part
                if part:
                        self.setCursor(Qt.SizeHorCursor)
                else:
                        self.unsetCursor()
                self.update()

        def paintEvent(self, event):
                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                width, height = self.width(), self.height()
                top, bottom = 2.0, height - 2.0
                usable = self.isEnabled()
                colours = [QColor(*colour) if usable else QColor(88, 84, 92) for colour in self.colours]
                meet, fades_from, faded_at = self._places()

                # How loud each clip is over the time of the two, on a dark ground.
                ground = QPainterPath()
                ground.addRoundedRect(QRectF(0, top, width, bottom - top), 5, 5)
                painter.setBrush(QColor(52, 52, 52))
                painter.drawPath(ground)
                painter.setClipPath(ground)
                # Between the grips one slope: the clip ahead above it, getting less, and
                # the clip after under it, getting more.  A clip alone fades to or from nothing.
                if self.before:
                        slope = ([QPointF(faded_at, top), QPointF(fades_from, bottom)] if self.after
                                 else [QPointF(fades_from, top), QPointF(width, bottom)])
                        painter.setBrush(colours[0])
                        painter.drawPolygon(QPolygonF([QPointF(0, top), *slope, QPointF(0, bottom)]))
                if self.after:
                        painter.setBrush(colours[1])
                        painter.drawPolygon(QPolygonF([QPointF(fades_from, bottom), QPointF(faded_at, top),
                                                       QPointF(width, top), QPointF(width, bottom)]))
                painter.setClipping(False)
                if self.before and self.after:
                        # Where the two clips meet.
                        painter.setBrush(QColor(255, 255, 255))
                        painter.drawRect(QRectF(meet - 1, 0, 2, height))
                if usable:
                        held = self._drag or self._hover
                        for part, left in self._grips().items():
                                paint_grip(painter, left, height, colours[part == "in"], held == part)
                painter.end()

        def mousePressEvent(self, event):
                x = event.position().x()
                part = self._part_at(x)
                if event.button() != Qt.LeftButton or part is None:
                        return
                _meet, fades_from, faded_at = self._places()
                self._drag = part
                self._drag_dx = x - (fades_from if part == "out" else faded_at)
                self._point_out(part)

        def mouseMoveEvent(self, event):
                x = event.position().x()
                if self._drag is None:
                        part = self._part_at(x)
                        if part != self._hover:
                                self._point_out(part)
                        return
                scale = max(1, self.before + self.after) / max(1, self.width())
                away = (x - self._drag_dx - self._places()[0]) * scale      # from where the clips meet
                fade_out, fade_in = self.fade_out, self.fade_in
                if self._drag == "out":
                        fade_out = max(0, min(int(round(-away)), self.before))
                else:
                        fade_in = max(0, min(int(round(away)), self.after))
                if (fade_out, fade_in) != (self.fade_out, self.fade_in):
                        self.fade_out, self.fade_in = fade_out, fade_in
                        self.update()
                        self.fadesChanged.emit(fade_out, fade_in)

        def mouseReleaseEvent(self, event):
                if self._drag is not None:
                        self._drag = None
                        self._point_out(self._part_at(event.position().x()))

        def leaveEvent(self, event):
                if self._drag is None and self._hover is not None:
                        self._point_out(None)


def playback_icon(button, playing):
        """The play triangle, or the two pause bars, drawn alike in ``button``'s text colour."""
        button.ensurePolished()
        scale = button.devicePixelRatioF()
        pix = QPixmap(int(14 * scale), int(14 * scale))
        pix.setDevicePixelRatio(scale)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(button.palette().color(QPalette.ButtonText))
        if playing:
                painter.drawRect(QRectF(2.5, 2, 3.5, 10))
                painter.drawRect(QRectF(8, 2, 3.5, 10))
        else:
                painter.drawPolygon(QPolygonF([QPointF(3, 2), QPointF(12, 7), QPointF(3, 12)]))
        painter.end()
        return QIcon(pix)


class ClipSeekBar(QSlider):
        """The seek bar of the player that plays clips put together.  Its groove
        shows which clip is heard when, by their colours (``CLIP_COLOURS``): the
        first one in purple, the next one in yellow, and so on in turn.  Where a
        clip fades its colour does; a silence has no colour."""

        THICKNESS = 6

        def __init__(self, parent=None):
                super().__init__(Qt.Horizontal, parent)
                self.clip_spans = []        # (start, end, fade in, fade out) of each clip, in seconds
                self.seconds = 0.0          # how long all of what is played is

        def set_clip_spans(self, spans):
                self.clip_spans = spans
                self.update()

        def set_seconds(self, seconds):
                self.seconds = seconds
                self.update()

        def paintEvent(self, event):
                option = QStyleOptionSlider()
                self.initStyleOption(option)
                style = self.style()
                groove = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, self)
                handle = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, self)
                # Time lies along what the middle of the handle travels.
                left = groove.left() + handle.width() / 2
                span = max(1.0, groove.width() - handle.width())
                top = groove.center().y() - self.THICKNESS / 2 + 0.5

                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                track = QRectF(groove.left(), top, groove.width(), self.THICKNESS)
                painter.setBrush(QColor(110, 110, 110) if self.isEnabled() else QColor(70, 70, 70))
                painter.drawRoundedRect(track, self.THICKNESS / 2, self.THICKNESS / 2)
                if self.isEnabled() and self.seconds > 0:
                        rounded = QPainterPath()
                        rounded.addRoundedRect(track, self.THICKNESS / 2, self.THICKNESS / 2)
                        painter.setClipPath(rounded)
                        for number, (start, end, fade_in, fade_out) in enumerate(self.clip_spans):
                                if end <= start:
                                        continue
                                # The ends of the bar belong to the first and the last thing heard.
                                x0 = left + start / self.seconds * span
                                x1 = left + end / self.seconds * span
                                shown = QRectF(track.left() if start <= 0 else x0, top, 0, self.THICKNESS)
                                shown.setRight(track.right() if end >= self.seconds else x1)
                                colour = QColor(*CLIP_COLOURS[number % len(CLIP_COLOURS)])
                                clear = QColor(colour)
                                clear.setAlpha(0)
                                rise = min(1.0, fade_in / (end - start))
                                fall = max(0.0, 1.0 - fade_out / (end - start))
                                if rise > fall:
                                        rise = fall = (rise + fall) / 2
                                shade = QLinearGradient(x0, 0, x1, 0)
                                shade.setColorAt(0, clear if fade_in else colour)
                                shade.setColorAt(rise, colour)
                                shade.setColorAt(fall, colour)
                                shade.setColorAt(1, clear if fade_out else colour)
                                painter.setBrush(shade)
                                painter.drawRect(shown)
                        painter.setClipping(False)
                option.subControls = QStyle.SC_SliderHandle
                style.drawComplexControl(QStyle.CC_Slider, option, painter, self)
                painter.end()


# How loud a replacement is made compared with the sound it replaces: what that is
# kept as, what its button says and the description of that button.
LEVELS = (
        (rwav_converter.LEVEL_NORMAL, "Normal DB", "trim_level_normal"),
        (rwav_converter.LEVEL_AVERAGE, "Match AVG DB", "trim_level_average"),
        (rwav_converter.LEVEL_PEAK, "Match Peak DB", "trim_level_peak"),
)


class Effects:
        """How the effects are set where a replacement is trimmed.  ``muffle`` and
        ``echo`` are how much of "Muffle" and "Echo" there is, as its slider says,
        in percent: at 0 there is none of it.  ``level`` is how loud the
        replacement is made compared with the sound it replaces: one of ``LEVELS``,
        or ``None`` when that was never chosen for it (the setting tells then)."""

        def __init__(self, muffle=0, echo=0, level=None):
                self.muffle = muffle
                self.echo = echo
                self.level = level

        @classmethod
        def from_record(cls, record):
                """The effects that ``record`` (``vars`` of them) was kept of."""
                level = record.get("level")
                if level not in rwav_converter.LEVELS:
                        level = None        # kept before there was such a thing, or not one of them
                return cls(cls._percent(record, "muffle"), cls._percent(record, "echo"), level)

        @staticmethod
        def _percent(record, name):
                amount = record.get(name)
                if isinstance(amount, bool):
                        # Kept while an effect had a checkbox next to its slider.
                        amount = record.get(name + "_amount") if amount else 0
                return max(0, min(amount, 100)) if type(amount) is int else 0

        @classmethod
        def fade_seconds_of(cls, record):
                """For how long every clip faded into the next one, in a ``record`` kept
                while that was an effect: a slider for all of the clips, in seconds or,
                before that, in percent of half a second."""
                seconds = record.get("fade_seconds")
                if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
                        seconds = cls._percent(record, "fade") / 200
                return max(0.0, float(seconds))


class _TrimView(QWidget):
        """How a view that trims a replacement is shown and plays (see
        ``ClipsView``).  It is shown inside the main window, in place of the
        list of sounds and the player under it, by ``exec``; that returns once
        the user is done, as a dialog's would.

        From top to bottom it has what it is for (``title``), the clips the
        replacement is made of, and two panels where the player was, each with
        its name: "Original Sound", which plays the sound that is replaced as
        the game has it (``original``, the path of its WAV), and "Replacement
        Sound": the effects (a slider each), the bar that trims the sound, the
        row that plays it and the buttons that end the trimming.  Only one of
        the two plays at a time.  Between the two panels is how loud the
        replacement is made, one of three (``LEVELS``): as it is, or as loud as
        the original on average or at its peak.  A replacement that never had
        one starts with the one the settings name ("Default DB").

        The replacement is played as it would be used (``_preview_wav``), from
        a temporary file.  ``result_wav`` holds the chosen audio once the view
        is accepted.  ``effects`` is how the sliders and that choice start."""

        def __init__(self, parent=None, effects=None, title="", original=None):
                super().__init__(parent)
                self._window = parent       # the layout it is shown in gives it another parent
                self._title = title
                self.result_wav = None
                self._result = QDialog.Rejected
                self._loop = None           # runs while the view is shown
                self._temp = None
                self._preview_stale = True
                self._seconds = 0.0         # how long what would be used is, before any echo

                # Each applies to everything that would be used: all of the clips, if there are several.
                effects = effects or Effects()
                self._hook_hover = getattr(parent, "hook_hover", None) or (lambda widget, key: None)
                self._effect_rows = []      # the rows of effects, from the top
                self.muffle_slider, self._muffle_label = self._effect_row("Muffle", effects.muffle, "trim_muffle_slider")
                self.echo_slider, self._echo_label = self._effect_row("Echo", effects.echo, "trim_echo_slider")

                self.audio_output = QAudioOutput()
                self.player = QMediaPlayer()
                self.player.setAudioOutput(self.audio_output)
                # The sound that is replaced, to compare with.
                self._original = original if original and os.path.isfile(original) else None
                self.original_output = QAudioOutput()
                self.original_player = QMediaPlayer()
                self.original_player.setAudioOutput(self.original_output)
                self._original_wav = None       # its WAV (bytes), when it can be read
                if self._original:
                        try:
                                with open(self._original, "rb") as f:
                                        data = f.read()
                                rwav_converter.wav_levels(data)
                                self._original_wav = data
                        except Exception as e:
                                print(f"[WARN] Could not read the original sound: {e}")

                # How loud what would be used is made: as it is, or as loud as the original,
                # which takes having that one.
                normal = rwav_converter.LEVEL_NORMAL
                default = (getattr(parent, "settings", None) or {}).get("default_level", normal)
                wanted = (effects.level or default) if self._original_wav is not None else normal
                self.level_buttons = {}     # by what they are kept as
                self._level_group = QButtonGroup(self)
                for level, name, hover_key in LEVELS:
                        button = QRadioButton(name, self)
                        button.setChecked(level == wanted)
                        button.setEnabled(level == normal or self._original_wav is not None)
                        self._hook_hover(button, hover_key)
                        self._level_group.addButton(button)
                        self.level_buttons[level] = button
                for button in self.level_buttons.values():
                        button.toggled.connect(lambda on: self._preview_changed(self._seconds) if on else None)

        def _effect_row(self, name, amount, hover_key):
                """A row of the effects: the name of an effect, the slider for how much of
                it (in percent, from none) and the label showing that.  Returns the
                slider and that label."""
                title = QLabel(name, self)
                slider = QSlider(Qt.Horizontal, self)
                slider.setRange(0, 100)
                slider.setValue(amount)
                label = QLabel(f"{slider.value()}%", self)
                label.setMinimumWidth(label.fontMetrics().horizontalAdvance("100%"))
                label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

                def moved(value):
                        label.setText(f"{value}%")
                        self._preview_changed(self._seconds)

                slider.valueChanged.connect(moved)
                self._hook_hover(title, hover_key)
                self._hook_hover(slider, hover_key)
                self._effect_rows.append((title, slider, label))
                return slider, label

        def _lay_out(self, buttons, clips):
                """Put the view together.  ``clips`` is the layout that lists the clips
                and ``buttons`` are what ends the trimming."""
                layout = QVBoxLayout(self)
                layout.setContentsMargins(0, 0, 0, 0)
                heading = QLabel(self._title, self)
                heading.setStyleSheet("padding: 2px 4px; font-weight: bold;")
                layout.addWidget(heading)
                layout.addLayout(clips, 1)

                # Where the player was, and like it: one panel for the sound as the game has
                # it and one for what replaces it, each under its name.
                original = QFrame(self)
                original.setFrameShape(QFrame.StyledPanel)
                box = QVBoxLayout(original)
                box.setContentsMargins(6, 4, 6, 4)
                box.setSpacing(4)
                box.addWidget(self._panel_name("Original Sound", original))
                row, self.original_play_btn, self.original_seek, self.original_time = self._player_row(
                        self.original_player, self._toggle_original, "Play the original")
                box.addLayout(row)
                layout.addWidget(original)
                if self._original:
                        self.original_player.setSource(QUrl.fromLocalFile(os.path.abspath(self._original)))
                else:
                        self.original_time.setText("Not available")
                        for widget in (self.original_play_btn, self.original_seek):
                                widget.setEnabled(False)

                # Between the two: how loud the replacement is made, compared with the original.
                levels = QFrame(self)
                levels.setFrameShape(QFrame.StyledPanel)
                choice = QHBoxLayout(levels)
                choice.setContentsMargins(6, 4, 6, 4)
                for button in self.level_buttons.values():
                        choice.addWidget(button, 1)
                layout.addWidget(levels)

                panel = QFrame(self)
                panel.setFrameShape(QFrame.StyledPanel)
                box = QVBoxLayout(panel)
                box.setContentsMargins(6, 4, 6, 4)
                box.setSpacing(4)
                box.addWidget(self._panel_name("Replacement Sound", panel))

                effects = QGridLayout()
                effects.setHorizontalSpacing(10)
                for row, widgets in enumerate(self._effect_rows):
                        for column, widget in enumerate(widgets):
                                effects.addWidget(widget, row, column)
                effects.setColumnStretch(1, 1)
                box.addLayout(effects)

                # The sound the bar trims, and how much of it is kept.
                self.trim_label = QLabel(panel)
                self.kept_label = QLabel(panel)
                names = QHBoxLayout()
                names.addWidget(self.trim_label, 1)
                names.addWidget(self.kept_label)
                box.addLayout(names)
                self.bar = CropBar(1, panel)
                box.addWidget(self.bar)
                # In its place while a fade is clicked.
                self.fade_bar = FadeBar(panel)
                self.fade_bar.hide()
                box.addWidget(self.fade_bar)
                row, self.play_btn, self.seek_slider, self.time_label = self._player_row(
                        self.player, self._toggle_playback, "Play the replacement")
                box.addLayout(row)

                ending = QHBoxLayout()
                for button in buttons:
                        ending.addWidget(button, 1)
                box.addLayout(ending)
                layout.addWidget(panel)

                # A long name is cut short rather than making the window wider.
                for label in (heading, self.trim_label):
                        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                self._hook_hover(self.bar, "trim_bar")
                self._hook_hover(self.fade_bar, "trim_fade_bar")
                self._hook_hover(self.seek_slider, "trim_seek_slider")
                self._hook_hover(self.original_play_btn, "trim_original_play_pause")
                self._hook_hover(self.original_seek, "trim_original_seek_slider")

        @staticmethod
        def _panel_name(name, panel):
                """The name a panel has at its top."""
                label = QLabel(name, panel)
                label.setStyleSheet("font-weight: bold;")
                return label

        def _show_kept(self, name, length, total, rate):
                """Tell which sound the bar trims and how much of it is kept."""
                self.trim_label.setText(name)
                self.kept_label.setText(f"{length / rate:.2f}s of {total / rate:.2f}s kept")

        def exec(self):
                """Show the view in the main window, where its sounds are, until the user
                is done.  Returns ``QDialog.Accepted`` when ``result_wav`` is to be used."""
                self._result = QDialog.Rejected
                self._window.show_trim_view(self)
                self._loop = QEventLoop()
                self._loop.exec()
                self._loop = None
                return self._result

        def done(self, result):
                self._let_go()
                self._result = result
                # The sounds are back at once: what ends the trimming may go on to change them.
                hide = getattr(self._window, "hide_trim_view", None)
                if hide:
                        hide(self)
                if self._loop is not None:
                        self._loop.quit()

        def accept(self):
                self.done(QDialog.Accepted)

        def reject(self):
                self.done(QDialog.Rejected)

        def result(self):
                return self._result

        def keyPressEvent(self, event):
                if event.key() == Qt.Key_Escape:
                        self.reject()
                else:
                        super().keyPressEvent(event)

        def effects(self):
                """How the effects are set now."""
                level = next(level for level, button in self.level_buttons.items() if button.isChecked())
                return Effects(self.muffle_slider.value(), self.echo_slider.value(), level)

        def _player_row(self, player, toggle, tip):
                """A row that plays what ``player`` holds: the play button (which calls
                ``toggle``; ``tip`` tells what it plays), the seek bar and the time, as
                in the main player's bottom row.  Returns the row and those three."""
                row = QHBoxLayout()
                button = QPushButton()
                button.setFixedWidth(32)
                button.setToolTip(tip)
                icons = {False: playback_icon(button, playing=False), True: playback_icon(button, playing=True)}
                button.setIcon(icons[False])
                seek = ClipSeekBar()
                seek.setRange(0, 0)
                time = QLabel("0.00s / 0.00s")
                row.addWidget(button)
                row.addWidget(seek, 1)
                row.addWidget(time)

                def at(position):
                        if not seek.isSliderDown():
                                seek.setValue(position)
                        time.setText(f"{self._fmt(position)} / {self._fmt(player.duration())}")

                def lasts(duration):
                        seek.setRange(0, duration)
                        time.setText(f"{self._fmt(player.position())} / {self._fmt(duration)}")

                def state(now):
                        playing = now == QMediaPlayer.PlayingState
                        button.setIcon(icons[playing])
                        button.setToolTip("Pause" if playing else tip)

                button.clicked.connect(toggle)
                seek.sliderMoved.connect(player.setPosition)
                player.positionChanged.connect(at)
                player.durationChanged.connect(lasts)
                player.playbackStateChanged.connect(state)
                return row, button, seek, time

        def _trimmed_wav(self):
                """The sound as it is trimmed now, as a WAV (bytes)."""
                raise NotImplementedError

        def _preview_wav(self):
                """The sound as it would be used now, as a WAV (bytes): trimmed, then
                muffled and given an echo as much as their sliders say and, last of
                all, made as loud as the original if that is chosen."""
                wav = self._trimmed_wav()
                effects = self.effects()
                matched = effects.level != rwav_converter.LEVEL_NORMAL and self._original_wav is not None
                if not (effects.muffle or effects.echo or matched):
                        return wav
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                        if effects.muffle:
                                wav = rwav_converter.muffle_wav_bytes(wav, effects.muffle / 100)
                        if effects.echo:
                                wav = rwav_converter.echo_wav_bytes(wav, effects.echo / 100)
                        if matched:
                                wav = rwav_converter.match_level_wav_bytes(wav, self._original_wav, effects.level)
                        return wav
                finally:
                        QApplication.restoreOverrideCursor()

        def _preview_changed(self, seconds):
                """What would be used changed (it is ``seconds`` long as trimmed): stop
                playing and show its new length, which an echo adds to."""
                self._seconds = seconds
                if seconds > 0:
                        seconds += rwav_converter.echo_tail_seconds(self.echo_slider.value() / 100)
                self.player.stop()
                self._preview_stale = True
                self.seek_slider.setValue(0)
                self.seek_slider.set_seconds(seconds)
                self.time_label.setText(f"0.00s / {seconds:.2f}s")

        @staticmethod
        def _fmt(ms):
                if ms < 0:
                        ms = 0
                return f"{ms / 1000:.2f}s"

        def _toggle_playback(self):
                if self.player.playbackState() == QMediaPlayer.PlayingState:
                        self.player.pause()
                        return
                if self._preview_stale:
                        try:
                                selected = self._preview_wav()
                        except Exception:
                                return
                        self._cleanup_temp()
                        fd, self._temp = tempfile.mkstemp(suffix=".wav")
                        os.close(fd)
                        with open(self._temp, "wb") as f:
                                f.write(selected)
                        self.player.setSource(QUrl.fromLocalFile(self._temp))
                        self._preview_stale = False
                if self.original_player.playbackState() == QMediaPlayer.PlayingState:
                        self.original_player.pause()        # one at a time
                self.player.play()

        def _toggle_original(self):
                """Play or pause the sound that is replaced, as the game has it."""
                if self.original_player.playbackState() == QMediaPlayer.PlayingState:
                        self.original_player.pause()
                        return
                if self.player.playbackState() == QMediaPlayer.PlayingState:
                        self.player.pause()                 # one at a time
                self.original_player.play()

        def _let_go(self):
                """Stop playing and let go of the files that were played."""
                self.original_player.stop()
                self.original_player.setSource(QUrl())
                self._cleanup_temp()

        def _cleanup_temp(self):
                # Release the preview file before deleting it.
                self.player.stop()
                self.player.setSource(QUrl())
                if self._temp and os.path.isfile(self._temp):
                        try:
                                os.remove(self._temp)
                        except OSError:
                                pass
                self._temp = None


class Clip:
        """An entry of the list a replacement is put together from: a sound of the
        sound bank (the file, and the part of it to use, in samples), a silence
        or a fade.  The last two have no file (``path`` is ``None``) and are
        measured in milliseconds.  A fade is no sound: it tells how far it reaches
        into the clip ahead of it (``fade_out``) and into the clip after it
        (``fade_in``).  Between two clips they fade into each other for the two
        together (see ``rwav_converter.fade_plan``)."""

        TIMED_RATE = 1000           # a silence and a fade are measured in milliseconds
        SILENCE_LONGEST = 5000
        SILENCE_LENGTH = 500        # to begin with
        FADE_LENGTH = 125           # into each of the clips on its sides

        def __init__(self, path, kept=None):
                self.path = path
                self.is_fade = False
                self.fade_out = self.fade_in = 0
                self.wav = None         # the sound as a 16-bit WAV, once it was read
                self.rate = 1
                self.total = 1
                self.start = 0
                self.length = 1
                self._kept = kept       # ``(start, length, total)`` to go back to once it is read

        @classmethod
        def of_silence(cls, seconds=SILENCE_LENGTH / TIMED_RATE):
                """A silence: of the length silences have to begin with, unless told."""
                clip = cls(None)
                clip.rate, clip.total = cls.TIMED_RATE, cls.SILENCE_LONGEST
                clip.length = max(1, min(int(round(float(seconds) * cls.TIMED_RATE)), clip.total))
                return clip

        @classmethod
        def of_fade(cls, fade_out=FADE_LENGTH / TIMED_RATE, fade_in=FADE_LENGTH / TIMED_RATE):
                """A fade: reaching as far into the clips on its sides as fades do to
                begin with, unless told (in seconds)."""
                clip = cls(None)
                clip.is_fade = True
                clip.rate = cls.TIMED_RATE
                clip.fade_out, clip.fade_in = (max(0, int(round(float(seconds) * cls.TIMED_RATE)))
                                               for seconds in (fade_out, fade_in))
                return clip

        @property
        def is_sound(self):
                return self.path is not None

        @property
        def name(self):
                return os.path.basename(self.path) if self.is_sound else "Fade" if self.is_fade else "Silence"

        def load(self):
                """Read the sound, the first time; all of it is used to begin with."""
                if self.wav is None and self.is_sound:
                        self.wav, rate, total = read_sound_as_wav(self.path)
                        self.rate, self.total = max(1, rate), max(1, total)
                        self.start, self.length = 0, self.total
                        # The part that was kept of it before, unless the file is another sound by now.
                        if self._kept and self._kept[2] == self.total:
                                self.length = max(1, min(self._kept[1], self.total))
                                self.start = max(0, min(self._kept[0], self.total - self.length))

        @property
        def seconds(self):
                """How long it is as it is used; a fade is no sound and has no length of its own."""
                return 0.0 if self.is_fade else self.length / self.rate

        def part(self):
                """What of it is used, the way ``rwav_converter.join_wav_bytes`` is told."""
                if self.is_sound:
                        return self.wav, self.start, self.length
                if self.is_fade:
                        return rwav_converter.FADE, self.fade_out / self.rate, self.fade_in / self.rate
                return None, 0, self.seconds

        def record(self):
                """What a replacement keeps of it, to have it again (see ``from_record``
                and ``wav_project.set_sound_bank_use``)."""
                if self.is_sound:
                        return {"path": self.path, "start": self.start, "length": self.length, "total": self.total}
                if self.is_fade:
                        return {"fade": {"out": self.fade_out / self.rate, "in": self.fade_in / self.rate}}
                return {"silence": self.seconds}

        @classmethod
        def from_record(cls, record):
                """The entry that ``record`` was kept of."""
                if "fade" in record:
                        fade = record["fade"]
                        if isinstance(fade, dict):
                                return cls.of_fade(fade.get("out", 0), fade.get("in", 0))
                        # Kept while a fade had one length, for which the clips on its sides overlapped.
                        return cls.of_fade(float(fade) / 2, float(fade) / 2)
                if "silence" in record:
                        return cls.of_silence(record["silence"])
                kept = tuple(record.get(name) for name in ("start", "length", "total"))
                return cls(record["path"], kept if all(type(value) is int for value in kept) else None)


class ClipsView(_TrimView):
        """Put clips together as one replacement sound: one clip or several.

        The list holds the clips in the order they play, and the silences and
        fades added between them; the one that is clicked is trimmed with the
        bar (a silence is made longer or shorter) or, a fade, set with the bar
        for fades.  Play plays all of them, in order and as trimmed.  A fade
        is no sound: between two clips they fade into each other, overlapping
        for as long as it reaches into the two; at the top of the list the
        first clip fades in and at the bottom the last one fades out.  The
        clips have a colour each, in turn, which the bars and the seek bar show.

        When the view is not accepted, ``keep_clips`` tells whether the clips
        are to be kept ("Back" and "Add Clips", which go back to the sound bank
        with them, as does Escape) or not (the view was given up: the sounds
        changed or the window was closed); ``clips()`` is what is left of them,
        in their order.
        ``effects`` is how the effects start and ``original`` is the WAV of the
        sound that is replaced, to play next to the replacement.
        """

        def __init__(self, clips, parent=None, effects=None, title="", original=None):
                super().__init__(parent, effects, title, original)
                self.keep_clips = False
                self._clips = dict(enumerate(clips))    # by the number their list item holds

                self.clip_list = QListWidget(self)
                self.clip_list.setDragDropMode(QAbstractItemView.InternalMove)
                self.clip_list.setDefaultDropAction(Qt.MoveAction)
                for number in self._clips:
                        self.clip_list.addItem(self._list_item(number))
                self.up_btn = QPushButton("Move Up")
                self.down_btn = QPushButton("Move Down")
                self.silence_btn = QPushButton("Add Silence")
                self.fade_btn = QPushButton("Add Fade")
                self.more_btn = QPushButton("Add Clips")
                self.remove_btn = QPushButton("Remove Clip")
                side = QVBoxLayout()
                # Three kinds of buttons, with a line between them: what orders the list, what
                # adds something that is no sound, and what adds and removes clips.
                for group in ((self.up_btn, self.down_btn), (self.silence_btn, self.fade_btn),
                              (self.more_btn, self.remove_btn)):
                        if side.count():
                                line = QFrame(self)
                                line.setFrameShape(QFrame.HLine)
                                line.setFrameShadow(QFrame.Sunken)
                                side.addWidget(line)
                        for button in group:
                                side.addWidget(button)
                side.addStretch(1)
                list_row = QHBoxLayout()
                list_row.addWidget(self.clip_list, 1)
                list_row.addLayout(side)

                self.use_btn = QPushButton("Use Clips")
                self.use_btn.setDefault(True)
                self.back_btn = QPushButton("Back")
                self._lay_out((self.back_btn, self.use_btn), list_row)

                self._hook_hover(self.clip_list, "clips_list")
                self._hook_hover(self.up_btn, "clips_move_up")
                self._hook_hover(self.down_btn, "clips_move_down")
                self._hook_hover(self.silence_btn, "clips_add_silence")
                self._hook_hover(self.fade_btn, "clips_add_fade")
                self._hook_hover(self.more_btn, "clips_add_more_button")
                self._hook_hover(self.remove_btn, "clips_remove")
                self._hook_hover(self.play_btn, "clips_play_pause")
                self._hook_hover(self.use_btn, "clips_use_button")
                self._hook_hover(self.back_btn, "clips_back_button")

                # A clip dragged to another place: the list is read again once the drop is over.
                self._reorder_timer = QTimer(self)
                self._reorder_timer.setSingleShot(True)
                self._reorder_timer.setInterval(0)
                self._reorder_timer.timeout.connect(self._list_changed)
                model = self.clip_list.model()
                for signal in (model.rowsMoved, model.rowsInserted, model.rowsRemoved):
                        signal.connect(lambda *_: self._reorder_timer.start())

                self.clip_list.currentItemChanged.connect(lambda *_: self._show_clip())
                self.bar.selectionChanged.connect(self._select)
                self.fade_bar.fadesChanged.connect(self._set_fades)
                self.up_btn.clicked.connect(lambda: self._move(-1))
                self.down_btn.clicked.connect(lambda: self._move(1))
                self.silence_btn.clicked.connect(lambda: self._add(Clip.of_silence()))
                self.fade_btn.clicked.connect(lambda: self._add(Clip.of_fade()))
                self.more_btn.clicked.connect(self._back_to_bank)
                self.remove_btn.clicked.connect(self._remove)
                self.use_btn.clicked.connect(self._use_clips)
                self.back_btn.clicked.connect(self._back_to_bank)

                self.clip_list.setCurrentRow(0)
                self._list_changed()

        def clips(self):
                """The clips, in the order of the list."""
                return [self._clips[self.clip_list.item(row).data(Qt.UserRole)]
                        for row in range(self.clip_list.count())]

        def _current(self):
                item = self.clip_list.currentItem()
                return self._clips[item.data(Qt.UserRole)] if item is not None else None

        @staticmethod
        def _list_item(number):
                """The item of the list for the clip that is kept under ``number``."""
                item = QListWidgetItem()
                item.setData(Qt.UserRole, number)
                return item

        def _fade_kind(self, fade):
                """What the fade ``fade`` of the list does, by its place: "in" (it has
                clips only after it), "out" (only before it) or "between"."""
                before, after = self._faded(fade)
                return "in" if after and not before else "out" if before and not after else "between"

        def _faded(self, fade):
                """The clips the fade ``fade`` of the list fades: ``(the one ahead of it,
                the one after it)``, each ``None`` when there is no such clip."""
                clips = self.clips()
                row = clips.index(fade)
                return (next((clip for clip in reversed(clips[:row]) if not clip.is_fade), None),
                        next((clip for clip in clips[row + 1:] if not clip.is_fade), None))

        def _fades(self, fade):
                """``(lengths, reach)`` for the fade ``fade``, in its milliseconds: how
                long the clips on its sides are (0 for one that is not there) and how
                far it reaches into each: no further than that clip is long."""
                lengths = [int(round(clip.seconds * Clip.TIMED_RATE)) if clip is not None else 0
                           for clip in self._faded(fade)]
                return lengths, [min(fade.fade_out, lengths[0]), min(fade.fade_in, lengths[1])]

        def _colour(self, clip):
                """The colour ``clip`` has in the seek bar and in the bars that trim: its
                turn among the sounds of the list tells; a silence has none."""
                if clip is None or not clip.is_sound:
                        return SILENCE_COLOUR
                sounds = [other for other in self.clips() if other.is_sound]
                return CLIP_COLOURS[sounds.index(clip) % len(CLIP_COLOURS)]

        def _name(self, clip):
                """What the list calls ``clip``: a fade by what it does."""
                if not clip.is_fade:
                        return clip.name
                return {"in": "Fade In", "out": "Fade Out", "between": "Fade Between"}[self._fade_kind(clip)]

        def _how_long(self, clip):
                """How long ``clip`` is, as the list tells it: a fade for how long it fades."""
                if not clip.is_fade:
                        return f"{clip.seconds:.2f}s"
                kind = self._fade_kind(clip)
                fade_out, fade_in = (fade / clip.rate for fade in self._fades(clip)[1])
                return f"{fade_in if kind == 'in' else fade_out if kind == 'out' else fade_out + fade_in:.2f}s"

        def _list_changed(self):
                """The clips or their order changed."""
                for row, clip in enumerate(self.clips()):
                        self.clip_list.item(row).setText(f"{row + 1}.  {self._name(clip)}   ({self._how_long(clip)})")
                self._show_clip()
                self._changed()

        def _changed(self):
                """What would be used changed."""
                clips = self.clips()
                heard = [clip for clip in clips if not clip.is_fade]
                fade_in, joins, fade_out = rwav_converter.fade_plan(
                        [(clip.fade_out / clip.rate, clip.fade_in / clip.rate) if clip.is_fade else clip.seconds
                         for clip in clips])
                # When each sound among them is heard, for the seek bar to show.
                spans = []
                starts = 0.0
                for index, clip in enumerate(heard):
                        overlap, falling, _rising = (0, fade_out, 0) if index == len(heard) - 1 else joins[index]
                        if clip.is_sound:
                                spans.append((starts, starts + clip.seconds, joins[index - 1][2] if index else fade_in, falling))
                        starts += clip.seconds - overlap        # clips that fade into each other overlap
                self.seek_slider.set_clip_spans(spans)
                self._preview_changed(starts)
                for widget in (self.play_btn, self.seek_slider, self.use_btn):
                        widget.setEnabled(bool(heard))

        def _show_clip(self):
                """Show the clip that is clicked in the bar; a fade in the bar for fades."""
                clip = self._current()
                row = self.clip_list.currentRow()
                is_fade = clip is not None and clip.is_fade
                self.bar.setVisible(not is_fade)
                self.fade_bar.setVisible(is_fade)
                for widget in (self.bar, self.remove_btn):
                        widget.setEnabled(clip is not None)
                self.up_btn.setEnabled(clip is not None and row > 0)
                self.down_btn.setEnabled(clip is not None and row < self.clip_list.count() - 1)
                if clip is None:
                        self.trim_label.setText("There are no clips left. Add Clips takes you back to add some.")
                        self.kept_label.setText("")
                elif clip.is_sound:
                        self.bar.set_total(clip.total, colour=self._colour(clip))
                        self.bar.set_selection(clip.start, clip.length)
                        self._show_kept(clip.name, clip.length, clip.total, clip.rate)
                else:
                        if is_fade:
                                lengths, fades = self._fades(clip)
                                self.fade_bar.set_fade(*lengths, *fades, [self._colour(faded) for faded in self._faded(clip)])
                        else:
                                # A silence has no part to pick: the bar sets how long it is.
                                self.bar.set_total(clip.total, fixed_start=True, colour=SILENCE_COLOUR)
                                self.bar.set_selection(0, clip.length)
                        self.trim_label.setText(self._name(clip))
                        self.kept_label.setText(self._how_long(clip) + ("" if is_fade else " long"))

        def _select(self, start, length):
                """Keep ``length`` samples of the clip that is clicked, from ``start``; a
                silence is made that long."""
                clip = self._current()
                if clip is not None and not clip.is_fade:
                        clip.length = max(1, min(length, clip.total))
                        clip.start = max(0, min(start, clip.total - clip.length)) if clip.is_sound else 0
                        self._list_changed()

        def _set_fades(self, fade_out, fade_in):
                """The fade that is clicked fades the clip ahead of it out for ``fade_out``
                and the clip after it in for ``fade_in`` (its milliseconds)."""
                clip = self._current()
                if clip is not None and clip.is_fade:
                        clip.fade_out, clip.fade_in = fade_out, fade_in
                        self._list_changed()

        def _add(self, clip):
                """Add ``clip`` (a silence or a fade) after the clip that is clicked
                (after all of them when none is) and click it."""
                number = max(self._clips, default=-1) + 1
                self._clips[number] = clip
                item = self._list_item(number)
                row = self.clip_list.currentRow()
                self.clip_list.insertItem(row + 1 if row >= 0 else self.clip_list.count(), item)
                self.clip_list.setCurrentItem(item)
                self._list_changed()

        def _move(self, step):
                row = self.clip_list.currentRow()
                target = row + step
                if row < 0 or not 0 <= target < self.clip_list.count():
                        return
                item = self.clip_list.takeItem(row)
                self.clip_list.insertItem(target, item)
                self.clip_list.setCurrentItem(item)
                self._list_changed()

        def _remove(self):
                row = self.clip_list.currentRow()
                if row >= 0:
                        self.clip_list.takeItem(row)
                        self._list_changed()

        def _trimmed_wav(self):
                clips = self.clips()
                only = clips[0] if len(clips) == 1 else None
                if only is not None and only.is_sound and only.start == 0 and only.length >= only.total:
                        return only.wav
                return rwav_converter.join_wav_bytes([clip.part() for clip in clips])

        def _use_clips(self):
                try:
                        self.result_wav = self._preview_wav()
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Could not join the clips:\n{e}")
                        return
                self.accept()

        def _back_to_bank(self):
                """Go back to the sound bank with the clips as they are now."""
                self.keep_clips = True
                self.reject()

        def keyPressEvent(self, event):
                if event.key() == Qt.Key_Escape:
                        self._back_to_bank()
                else:
                        super().keyPressEvent(event)


class DescriptionStyle(QSyntaxHighlighter):
        """Shows the first paragraph of an editable description as its title and
        the rest as ordinary text, however they were typed: it is how they are saved."""

        def highlightBlock(self, text):
                style = QTextCharFormat()
                if self.currentBlock().blockNumber() == 0:
                        style.setFontPointSize(hover_editor.TITLE_POINT_SIZE)
                else:
                        style.setFontPointSize(QFontInfo(self.document().defaultFont()).pointSizeF())
                self.setFormat(0, len(text), style)


class InstructionPickerDialog(QDialog):
        """Pick one of the instruction files; ``selected_path`` is set on accept."""

        def __init__(self, files, parent=None):
                super().__init__(parent)
                self.setWindowTitle("Edit Instructions")
                self.resize(340, 420)
                self.selected_path = None
                self.selected_name = None

                layout = QVBoxLayout(self)
                layout.addWidget(QLabel("Pick the instructions to edit:"))
                self.list_widget = QListWidget()
                for display, path in files:
                        item = QListWidgetItem(display)
                        item.setData(Qt.UserRole, path)
                        self.list_widget.addItem(item)
                self.list_widget.setCurrentRow(0)
                self.list_widget.itemDoubleClicked.connect(lambda _item: self._choose())
                layout.addWidget(self.list_widget, 1)

                edit_button = QPushButton("Edit")
                edit_button.setDefault(True)
                edit_button.clicked.connect(self._choose)
                cancel_button = QPushButton("Cancel")
                cancel_button.clicked.connect(self.reject)
                row = QHBoxLayout()
                row.addStretch(1)
                row.addWidget(edit_button)
                row.addWidget(cancel_button)
                layout.addLayout(row)

                hook_hover = getattr(parent, "hook_hover", None)
                if hook_hover:
                        hook_hover(self.list_widget, "picker_instruction_list")
                        hook_hover(edit_button, "picker_edit_button")
                        hook_hover(cancel_button, "picker_cancel_button")

        def _choose(self):
                item = self.list_widget.currentItem()
                if item is None:
                        return
                self.selected_path = item.data(Qt.UserRole)
                self.selected_name = item.text()
                self.accept()


class SoundBrowser(QWidget):
        """The extracted sounds, grouped by index or by cutscene file, with a player.

        Opened with an instruction, every sound has a checkbox saying whether
        the instruction includes it; opened without one it is only for listening.
        """

        NO_SOUNDS = {
                "index": "No extracted index sounds were found. Upload a WZSound to create them.",
                "demo": "No extracted cutscene sounds were found. Upload a cutscene folder to create them.",
        }

        AUTO_OPEN_ROWS = 400

        def __init__(self, window):
                super().__init__()
                self.window_ = window
                self.instruction = None
                self._sources = {}      # "index" / "demo" -> [ie.SoundGroup]
                self._records = []
                self._rows_opened = 0
                self._row_group = None
                self._not_extracted = 0

                self.audio_output = QAudioOutput()
                self.player = QMediaPlayer()
                self.player.setAudioOutput(self.audio_output)
                self.player.positionChanged.connect(self._on_position_changed)
                self.player.durationChanged.connect(self._on_duration_changed)
                self.player.playbackStateChanged.connect(self._on_playback_state_changed)

                layout = QVBoxLayout(self)
                layout.setContentsMargins(0, 0, 0, 0)

                self.title_label = QLabel()
                self.title_label.setStyleSheet("padding: 2px 4px; font-weight: bold;")
                layout.addWidget(self.title_label)

                source_row = QHBoxLayout()
                self.radio_indexes = QRadioButton("Indexes")
                self.radio_cutscenes = QRadioButton("Cutscenes")
                self.radio_indexes.setChecked(True)
                self.radio_indexes.toggled.connect(lambda _on: self._show_groups())
                self.summary_label = QLabel()
                source_row.addWidget(self.radio_indexes)
                source_row.addWidget(self.radio_cutscenes)
                source_row.addStretch(1)
                source_row.addWidget(self.summary_label)
                layout.addLayout(source_row)

                self.scroll = QScrollArea()
                self.scroll.setWidgetResizable(True)
                self._list = QWidget()
                self._list_layout = QVBoxLayout(self._list)
                self._list_layout.setContentsMargins(4, 4, 4, 4)
                self._list_layout.setSpacing(1)
                self.scroll.setWidget(self._list)
                layout.addWidget(self.scroll, 1)

                player_row = QHBoxLayout()
                self.play_button = QPushButton()
                self.play_button.setFixedWidth(32)
                self.play_button.setToolTip("Play")
                self._play_icon = playback_icon(self.play_button, playing=False)
                self._pause_icon = playback_icon(self.play_button, playing=True)
                self.play_button.setIcon(self._play_icon)
                self.play_button.clicked.connect(self._toggle_playback)
                self.seek_slider = QSlider(Qt.Horizontal)
                self.seek_slider.setRange(0, 0)
                self.seek_slider.sliderMoved.connect(self.player.setPosition)
                self.time_label = QLabel()
                player_row.addWidget(self.play_button)
                player_row.addWidget(self.seek_slider, 1)
                player_row.addWidget(self.time_label)
                layout.addLayout(player_row)

                window.hook_hover(self.radio_indexes, "browser_radio_indexes")
                window.hook_hover(self.radio_cutscenes, "browser_radio_cutscenes")
                window.hook_hover(self.play_button, "browser_play_pause")
                window.hook_hover(self.seek_slider, "browser_seek_slider")
                self._reset_player()

        # ---- Opening and leaving ---------------------------------------------- #

        def open(self, title, instruction=None):
                self.instruction = instruction
                self.title_label.setText(title)

                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                        directory = self.window_.working_directory
                        self._sources = ie.sound_groups(directory)
                finally:
                        QApplication.restoreOverrideCursor()

                # Entries naming sounds that were not extracted cannot be shown;
                # they stay in the file as they are.
                self._not_extracted = 0
                if instruction is not None:
                        extracted = {key for groups in self._sources.values() for group in groups
                                     for sound in group.sounds for key in sound.keys}
                        self._not_extracted = len(instruction.positions() - extracted)

                self.radio_indexes.blockSignals(True)
                self.radio_indexes.setChecked(True)
                self.radio_indexes.blockSignals(False)
                self._show_groups()

        def leave(self):
                self._reset_player()

        # ---- The list ---------------------------------------------------------- #

        def _show_groups(self):
                self._reset_player()
                while self._list_layout.count():
                        item = self._list_layout.takeAt(0)
                        if item.widget() is not None:
                                item.widget().deleteLater()
                if self._row_group is not None:
                        self._row_group.deleteLater()
                self._row_group = QButtonGroup(self)
                self._row_group.setExclusive(True)
                self._records = []
                self._rows_opened = 0

                source = "index" if self.radio_indexes.isChecked() else "demo"
                groups = self._sources.get(source, [])
                if not groups:
                        message = QLabel(self.NO_SOUNDS[source])
                        message.setWordWrap(True)
                        self._list_layout.addWidget(message)
                for group in groups:
                        self._add_group(group)
                self._list_layout.addStretch(1)
                self._update_summary()
                self.scroll.verticalScrollBar().setValue(0)

        def _add_group(self, group):
                editing = self.instruction is not None
                record = {
                        "group": group,
                        "selectable": [sound for sound in group.sounds if sound.key is not None],
                        "checks": {},
                        "built": False,
                        "box": None,
                }

                head = QWidget()
                head_row = QHBoxLayout(head)
                head_row.setContentsMargins(0, 0, 0, 0)
                head_row.setSpacing(4)
                if editing and record["selectable"]:
                        box = QCheckBox()
                        box.setTristate(True)
                        box.clicked.connect(lambda _=False, rec=record: self._toggle_group(rec))
                        self.window_.hook_hover(box, "browser_group_checkbox")
                        head_row.addWidget(box)
                        record["box"] = box
                header = QPushButton()
                header.setCheckable(True)
                header.setStyleSheet(
                        "QPushButton { text-align: left; padding: 4px 6px; font-weight: bold; "
                        "background-color: #2a2a2a; border: none; }"
                )
                self.window_.hook_hover(header, "browser_group_header")
                head_row.addWidget(header, 1)

                container = QWidget()
                container.setStyleSheet("QPushButton { text-align: left; padding: 3px 6px; }")
                rows = QVBoxLayout(container)
                rows.setContentsMargins(14, 0, 0, 4)
                rows.setSpacing(1)
                container.setVisible(False)

                record["header"] = header
                record["container"] = container
                self._records.append(record)
                self._list_layout.addWidget(head)
                self._list_layout.addWidget(container)
                header.toggled.connect(lambda on, rec=record: self._set_expanded(rec, on))

                # With "Start Expanded", a group holding included sounds starts open
                # so they can be found, until enough rows are open (building
                # thousands of rows is slow).
                if (editing and self.window_.settings["start_expanded"] and self._included(record)
                                and self._rows_opened < self.AUTO_OPEN_ROWS):
                        self._rows_opened += len(group.sounds)
                        header.setChecked(True)
                else:
                        self._refresh_group(record)

        def _set_expanded(self, record, expanded):
                # Rows are only built the first time a group is opened.
                if expanded and not record["built"]:
                        self._build_rows(record)
                record["container"].setVisible(expanded)
                self._refresh_group(record)

        def _build_rows(self, record):
                layout = record["container"].layout()
                editing = self.instruction is not None
                for sound in record["group"].sounds:
                        row = QWidget()
                        row_layout = QHBoxLayout(row)
                        row_layout.setContentsMargins(0, 0, 0, 0)
                        row_layout.setSpacing(4)
                        if editing and sound.key is not None:
                                box = QCheckBox()
                                box.setChecked(self.instruction.includes(sound))
                                box.toggled.connect(
                                        lambda on, rec=record, snd=sound: self._on_sound_toggled(rec, snd, on))
                                self.window_.hook_hover(box, "browser_sound_checkbox")
                                row_layout.addWidget(box)
                                record["checks"][sound] = box
                        button = QPushButton(sound.label)
                        button.setCheckable(True)
                        button.clicked.connect(lambda _=False, snd=sound: self._select(snd))
                        self.window_.hook_hover(button, "browser_sound_row")
                        self._row_group.addButton(button)
                        row_layout.addWidget(button, 1)
                        layout.addWidget(row)
                record["built"] = True

        def _included(self, record):
                return sum(1 for sound in record["selectable"] if self.instruction.includes(sound))

        def _refresh_group(self, record):
                header = record["header"]
                arrow = "\u25BC" if header.isChecked() else "\u25B6"
                title = record["group"].title
                total = len(record["group"].sounds)
                if self.instruction is None:
                        header.setText(f"{arrow} {title} - {total}")
                        return
                included = self._included(record)
                header.setText(f"{arrow} {title} - {included}/{total}")
                if record["box"] is not None:
                        record["box"].setCheckState(
                                Qt.Unchecked if not included
                                else Qt.Checked if included == len(record["selectable"])
                                else Qt.PartiallyChecked)

        def _toggle_group(self, record):
                """Include the whole group, or take all of it out if it is fully included."""
                include = self._included(record) < len(record["selectable"])
                for sound in record["selectable"]:
                        self.instruction.set_included(sound, include)
                        box = record["checks"].get(sound)
                        if box is not None:
                                box.blockSignals(True)
                                box.setChecked(include)
                                box.blockSignals(False)
                self._refresh_group(record)
                self._update_summary()

        def _on_sound_toggled(self, record, sound, included):
                self.instruction.set_included(sound, included)
                self._refresh_group(record)
                self._update_summary()

        def _update_summary(self):
                if self.instruction is None:
                        self.summary_label.setText("")
                        return
                count = {source: sum(1 for group in groups for sound in group.sounds
                                     if self.instruction.includes(sound))
                         for source, groups in self._sources.items()}
                text = f"Included: {count['index']} index sounds, {count['demo']} cutscene sounds"
                if self._not_extracted:
                        text += f", {self._not_extracted} entries without an extracted sound"
                self.summary_label.setText(text)

        # ---- Player ------------------------------------------------------------ #

        def _select(self, sound):
                self.player.stop()
                self.player.setSource(QUrl.fromLocalFile(os.path.abspath(sound.path)))
                self.play_button.setEnabled(True)
                self.seek_slider.setEnabled(True)
                if self.window_.settings["auto_play_on_click"]:
                        self.player.play()

        def _reset_player(self):
                self.player.stop()
                self.player.setSource(QUrl())
                self.seek_slider.setRange(0, 0)
                self.time_label.setText("0.00s / 0.00s")
                self.play_button.setEnabled(False)
                self.seek_slider.setEnabled(False)

        def _toggle_playback(self):
                if self.player.playbackState() == QMediaPlayer.PlayingState:
                        self.player.pause()
                else:
                        self.player.play()

        def _on_playback_state_changed(self, state):
                playing = state == QMediaPlayer.PlayingState
                self.play_button.setIcon(self._pause_icon if playing else self._play_icon)
                self.play_button.setToolTip("Pause" if playing else "Play")

        def _show_time(self):
                self.time_label.setText(
                        f"{max(0, self.player.position()) / 1000:.2f}s / {max(0, self.player.duration()) / 1000:.2f}s")

        def _on_position_changed(self, position):
                if not self.seek_slider.isSliderDown():
                        self.seek_slider.setValue(position)
                self._show_time()

        def _on_duration_changed(self, duration):
                self.seek_slider.setRange(0, duration)
                self._show_time()


class SoundBankRow(QPushButton):
        """A sound in the sound bank's list.

        A click picks it.  Ctrl or Shift with the click marks it instead, as in a
        file list, and dragging a row takes it (or every marked row, when it is
        one of them) into or out of a dropdown.
        """

        def __init__(self, path, window, used=0):
                super().__init__(os.path.basename(path))
                self.path = path
                self._window = window
                self._pressed_at = None
                self.setCheckable(True)
                # On the right, only for the rows that have something to say: which clip
                # of the replacement being put together the sound is, and how many of
                # the project's sounds were made from it.
                self._labels = None
                self._clip_label = None
                if used:
                        self._add_label(f"Used {used}")

        def _add_label(self, text, first=False):
                """A label on the right of the row.  It is the row's child from the start:
                a label shown before it had a parent would open as a window of its own."""
                if self._labels is None:
                        self._labels = QHBoxLayout(self)
                        self._labels.setContentsMargins(6, 0, 8, 0)
                        self._labels.setSpacing(12)
                        self._labels.addStretch(1)
                label = QLabel(text, self)
                label.setAttribute(Qt.WA_TransparentForMouseEvents)       # clicks and drags are the row's
                self._labels.insertWidget(1 if first else -1, label)
                return label

        def clip_text(self):
                """What the row says about being a clip ("Clip 2"), or nothing."""
                return self._clip_label.text() if self._clip_label is not None else ""

        def set_clip(self, number):
                """Show that the sound is clip ``number`` (0: it is not a clip)."""
                if self._clip_label is None:
                        if not number:
                                return
                        self._clip_label = self._add_label("", first=True)
                        font = self._clip_label.font()
                        font.setBold(True)
                        self._clip_label.setFont(font)
                self._clip_label.setText(f"Clip {number}" if number else "")
                self._clip_label.setVisible(bool(number))

        def set_marked(self, marked):
                if bool(self.property("marked")) != marked:
                        self.setProperty("marked", marked)
                        # The stylesheet is applied again for the changed property.
                        self.style().unpolish(self)
                        self.style().polish(self)

        def mousePressEvent(self, event):
                if event.button() == Qt.LeftButton:
                        self._pressed_at = event.position().toPoint()
                        if event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
                                self._window._mark_bank_row(self, bool(event.modifiers() & Qt.ShiftModifier))
                                return
                super().mousePressEvent(event)

        def mouseMoveEvent(self, event):
                if (event.buttons() & Qt.LeftButton and self._pressed_at is not None
                                and (event.position().toPoint() - self._pressed_at).manhattanLength()
                                >= QApplication.startDragDistance()):
                        self._pressed_at = None
                        self.setDown(False)
                        self._window._drag_bank_rows(self)
                        return
                super().mouseMoveEvent(event)


class SoundBankArea(QWidget):
        """The contents of the sound bank's list.  Sounds dropped on a dropdown go
        into it; dropped anywhere else they go out of the dropdowns."""

        def __init__(self, window):
                super().__init__()
                self._window = window
                self.dropdowns = []     # (name, the widget that holds the dropdown, its header)
                self.setAcceptDrops(True)
                self.setStyleSheet(SOUND_BANK_LIST_STYLE)

        def group_at(self, position):
                """The dropdown at ``position``, or ``None`` outside the dropdowns."""
                for name, section, _header in self.dropdowns:
                        if section.geometry().contains(position):
                                return name
                return None

        def _highlight(self, group):
                for name, _section, header in self.dropdowns:
                        header.setStyleSheet(SOUND_BANK_HEADER_STYLE % (SOUND_BANK_HIGHLIGHT if name == group else "#2a2a2a"))

        def dragEnterEvent(self, event):
                if event.mimeData().hasFormat(SOUND_BANK_MIME):
                        event.acceptProposedAction()

        def dragMoveEvent(self, event):
                position = event.position().toPoint()
                self._highlight(self.group_at(position))
                # Near the top or bottom edge the list scrolls on.
                scroll = self._window.sound_bank_list
                y = self.mapToParent(position).y()
                bar = scroll.verticalScrollBar()
                if y < 24:
                        bar.setValue(bar.value() - 24)
                elif y > scroll.viewport().height() - 24:
                        bar.setValue(bar.value() + 24)
                event.acceptProposedAction()

        def dragLeaveEvent(self, event):
                self._highlight(None)

        def dropEvent(self, event):
                paths = bytes(event.mimeData().data(SOUND_BANK_MIME)).decode("utf-8").split("\n")
                self._highlight(None)
                self._window._bank_drop = (paths, self.group_at(event.position().toPoint()))
                event.acceptProposedAction()


class WZSPI_MainWindow(QMainWindow):
        def __init__(self, working_directory, parent=None, edit_descriptions=False):
                super().__init__(parent)
                self.working_directory = working_directory  # Store for later use
                self.ui = Ui_WZSPI_MainWindow()
                self.ui.setupUi(self)
                self.hover_descriptions = get_hover_descriptions()
                self._description_file = None       # local builds: where edited descriptions are saved
                self._described_key = None          # the input whose description the box shows
                self.settings = self._load_settings()

                # Connect all buttons to functions
                self.ui.button_load_project.clicked.connect(self.load_project)
                self.ui.button_create_project.clicked.connect(self.create_project)
                self.ui.button_create_instructions.clicked.connect(self.create_instructions)
                self.ui.button_edit_instructions.clicked.connect(self.edit_instructions)
                self.ui.button_explore_sounds.clicked.connect(self.explore_sounds)
                self.ui.button_extract_instructions.clicked.connect(self.extract_instructions)
                self.ui.button_move.clicked.connect(self.move)
                self.ui.button_cancel_changes.clicked.connect(self.cancel_changes)
                self.ui.button_back.clicked.connect(self.cancel_changes)
                self.ui.button_save_changes.clicked.connect(self.save_changes)
                self.ui.button_upload_sd_cutscene.clicked.connect(lambda: self._upload_wzsound("SD"))
                self.ui.button_upload_hd_cutscene.clicked.connect(lambda: self._upload_wzsound("HD"))
                self.ui.button_upload_sd_cutscene_folder.clicked.connect(lambda: self.upload_cutscene_folder("SD"))
                self.ui.button_upload_hd_cutscene_folder.clicked.connect(lambda: self.upload_cutscene_folder("HD"))

                self.ui.patch_sd.clicked.connect(lambda: self.patch_wzsound("SD"))
                self.ui.patch_hd.clicked.connect(lambda: self.patch_wzsound("HD"))
                self.ui.button_settings.clicked.connect(self.open_settings)
                # Its glyph uses a larger font; keep it level with the rest of the row.
                self.ui.button_settings.setFixedHeight(self.ui.button_convert_project.sizeHint().height())
                self.ui.button_convert_project.clicked.connect(self.open_modified_input_dialog)

                self.ui.list_options.itemSelectionChanged.connect(lambda: self.ui.list_project.clearSelection())
                self.ui.list_project.itemSelectionChanged.connect(lambda: self.ui.list_options.clearSelection())

                # Let the user drag to reorder the project instructions (= priority),
                # saving the new order and refreshing the grouped sound list.
                self.ui.list_project.setDragEnabled(True)
                self.ui.list_project.setAcceptDrops(True)
                self.ui.list_project.setDragDropMode(QAbstractItemView.InternalMove)
                self.ui.list_project.setDefaultDropAction(Qt.MoveAction)
                self.ui.list_project.model().rowsMoved.connect(self._on_project_list_reordered)

                self.ui.load_sd.clicked.connect(lambda: self._open_folder(self._patched_folder("SD")))
                self.ui.load_hd.clicked.connect(lambda: self._open_folder(self._patched_folder("HD")))
                self.ui.combo_allow_cutscene.currentIndexChanged.connect(
                        self.on_allow_cutscene_changed
                )



                # Set up the project name and disable buttons by default
                self.project_name = None
                self._build_player_panel()

                # The sound list used to create and edit instructions and to explore sounds.
                self._instruction_path = None
                self.sound_browser = SoundBrowser(self)
                self.ui.verticalLayout_12.addWidget(self.sound_browser, 1)
                # Only one of the two players is heard at a time.
                self.sound_browser.player.playbackStateChanged.connect(
                        lambda state: self.media_player.pause() if state == QMediaPlayer.PlayingState else None)
                self.media_player.playbackStateChanged.connect(
                        lambda state: self.sound_browser.player.pause() if state == QMediaPlayer.PlayingState else None)

                self.update_project_buttons_state()

                # Keep the buttons in step with files that appear or disappear on disk.
                self.project_state_timer = QTimer(self)
                self.project_state_timer.timeout.connect(self.update_project_buttons_state)
                self.project_state_timer.start(250)

                # A widget is not always told that the mouse has left it (see ``_clear_stale_hover``).
                self._hover_at = None       # what the mouse was over when that was last looked into
                self._hover_ticks = 0
                self.hover_timer = QTimer(self)
                self.hover_timer.timeout.connect(self._check_hover)
                self.hover_timer.start(100)


                for instruction_list in (self.ui.list_options, self.ui.list_project):
                        instruction_list.setStyleSheet("""
                            QListWidget {
                                background-color: #1e1e1e;
                                alternate-background-color: #2c2c2c;
                                color: white;
                            }
                            QListWidget::item:selected {
                                background-color: #2d1245;
                                color: white;
                            }
                        """)

                self.ui.description_text.setFocusPolicy(Qt.NoFocus)
                self.ui.description_text.setReadOnly(True)
                self.ui.description_text.setOpenExternalLinks(True)
                self.ui.description_text.setTextInteractionFlags(Qt.TextBrowserInteraction)
                if edit_descriptions:
                        self._enable_description_editing()

                self.update_cutscene_ui_state()

                # The columns share the window's width by their stretch factors (see
                # ``_apply_settings``).  A layout never makes a column narrower than it
                # would like to be, so the middle one is told to have no preference; the
                # event filter keeps it from getting narrower than its contents allow.
                pages = self.ui.stacked_pages
                policy = pages.sizePolicy()
                policy.setHorizontalPolicy(QSizePolicy.Ignored)
                pages.setSizePolicy(policy)
                pages.installEventFilter(self)
                self._apply_settings()

                # Description Text: every input named in hover_text.py describes
                # itself in the description box while the mouse is over it.
                for name, widget in self.ui.__dict__.items():
                        if isinstance(widget, QWidget) and name in self.hover_descriptions:
                                self.hook_hover(widget, name)

        def _check_hover(self):
                """Called ten times a second: once the mouse is over something else, and
                every second anyway, what still looks as if the mouse were over it is
                told that it is not (see ``_clear_stale_hover``)."""
                at = QApplication.widgetAt(QCursor.pos())
                self._hover_ticks += 1
                if at is not self._hover_at or self._hover_ticks >= 10:
                        self._hover_at = at
                        self._hover_ticks = 0
                        self._clear_stale_hover(at)

        @staticmethod
        def _clear_stale_hover(at):
                """Tell every widget that takes the mouse to be over it, while it is over
                ``at`` and that is neither it nor inside it, that the mouse has left.

                Qt tells a widget so when the mouse moves off it, but now and then it does
                not (a widget that is taken away from under the mouse, or dropped on, is
                not always told), and the widget goes on looking as if the mouse were over
                it: a button stays lit.  Returns how many were told.
                """
                # While a button is held the mouse belongs to what it was pressed on, and
                # under a menu or a dropdown's list nothing is told that the mouse is over it.
                if QApplication.mouseButtons() != Qt.NoButton or QApplication.activePopupWidget() is not None:
                        return 0
                told = 0
                away = QPointF(-1, -1)
                for widget in QApplication.allWidgets():
                        if not widget.testAttribute(Qt.WA_UnderMouse):
                                continue
                        if at is not None and widget.isVisible() and (widget is at or widget.isAncestorOf(at)):
                                continue
                        QApplication.sendEvent(widget, QEvent(QEvent.Leave))
                        if widget.testAttribute(Qt.WA_Hover):
                                QApplication.sendEvent(widget, QHoverEvent(QEvent.HoverLeave, away, away, away))
                        QWidget.update(widget)      # a list's own ``update`` wants an item
                        told += 1
                return told

        def hook_hover(self, widget, key):
                """Show ``hover_descriptions[key]`` while the mouse is over ``widget``."""
                widget.setProperty(HOVER_KEY, key)
                widget.installEventFilter(self)

        def update_cutscene_ui_state(self):
                # Paths
                sd_demo = wp.demo_source_dir(self.working_directory, "SD")
                hd_demo = wp.demo_source_dir(self.working_directory, "HD")

                has_sd_demo = os.path.isdir(sd_demo)
                has_hd_demo = os.path.isdir(hd_demo)
                has_sd_wz = self._has_wzsound("SD")
                has_hd_wz = self._has_wzsound("HD")

                # Per version there are two buttons sharing one slot:
                #   * "Upload XX WZSound"        -> shown until that WZSound is uploaded
                #   * "Upload XX Cutscene Folder" -> shown once the WZSound exists but the
                #                                    cutscene (demo) folder has not been added
                self.ui.button_upload_sd_cutscene.setVisible(not has_sd_wz)
                self.ui.button_upload_sd_cutscene_folder.setVisible(has_sd_wz and not has_sd_demo)

                self.ui.button_upload_hd_cutscene.setVisible(not has_hd_wz)
                self.ui.button_upload_hd_cutscene_folder.setVisible(has_hd_wz and not has_hd_demo)

                # The allow/disallow combo only matters once a cutscene folder exists.
                has_any_demo = has_sd_demo or has_hd_demo
                self.ui.combo_allow_cutscene.setVisible(has_any_demo)
                self.ui.combo_allow_cutscene.setEnabled(has_any_demo and bool(self.project_name))

        def on_allow_cutscene_changed(self, index: int):
                if self.project_name:
                        self.write_cutscenes_flag(self._project_dir(), index == 0)
                        self._update_project_sounds()       # with or without the cutscene sounds

        def write_cutscenes_flag(self, base_folder: str, value: bool) -> None:
                path = os.path.join(base_folder, "cutscene.txt")
                with open(path, "w", encoding="utf-8") as f:
                        f.write("true" if value else "false")

        def read_cutscenes_flag(self, base_folder: str) -> bool:
                path = os.path.join(base_folder, "cutscene.txt")

                # If file does not exist → create it with true
                if not os.path.exists(path):
                        self.write_cutscenes_flag(base_folder, True)
                        return True

                try:
                        with open(path, "r", encoding="utf-8") as f:
                                return f.read().strip().lower() == "true"
                except Exception:
                        # Fail-safe default
                        return True

        def _original_is_usable(self, version, what, check):
                """Tell the user what checking an upload against the game's own sounds
                found (a ``wd.OriginalCheck``); returns whether to go on with the upload.

                ``what`` names the upload: "WZSound" or "cutscene files".
                """
                if check.wrong_version:
                        QMessageBox.warning(self, "Version Mismatch",
                                f"Version mismatch: you selected the {check.wrong_version} {what}, "
                                f"but this is the upload for the {version} {what}.\n\n"
                                f"Please select the {version} {what} from the game.")
                        return False
                if check.problems:
                        listed = "\n".join(check.problems[:10])
                        if len(check.problems) > 10:
                                listed += f"\n... and {len(check.problems) - 10} more"
                        QMessageBox.warning(self, "Not Unmodified",
                                f"What you selected can't be used as the unmodified {version} {what}:\n{listed}\n\n"
                                f"Please select the original {version} {what} from the game.")
                        return False
                if not check.different and not check.unknown:
                        return True

                found = []
                if check.different:
                        found.append(f"{check.different} of {check.total} sounds do not match the {version} {what} of the game.")
                if check.unknown:
                        names = ", ".join(check.unknown[:5]) + ("..." if len(check.unknown) > 5 else "")
                        found.append((f"{len(check.unknown)} files are not cutscene files of the game: " if len(check.unknown) > 1
                                      else "1 file is not a cutscene file of the game: ") + names)
                box = QMessageBox(QMessageBox.Warning, "Sounds Do Not Match",
                        "\n".join(found) + "\n\nUsing an incorrect file could lead to issues.\n\nDo you want to use it anyway?",
                        QMessageBox.NoButton, self)
                use_button = box.addButton("Use Anyway", QMessageBox.AcceptRole)
                cancel_button = box.addButton("Cancel", QMessageBox.RejectRole)
                box.setDefaultButton(cancel_button)
                box.setEscapeButton(cancel_button)
                box.exec()
                return box.clickedButton() is use_button

        def _upload_wzsound(self, version):
                file_path, _ = QFileDialog.getOpenFileName(
                        self, f"Select {version} WZSound.brsar", self.working_directory, "BRSAR Files (*.brsar)")
                if not file_path:
                        return

                # Every sound of the file is held against the hash the game's has.
                check, cancelled = self._run_task(
                        "Checking WZSound", f"Checking {version} WZSound...",
                        lambda run: wd.check_original_wzsound(version, file_path, run.update, run.cancel))
                if cancelled or not self._original_is_usable(version, "WZSound", check):
                        return

                dest = wp.wzsound_source_path(self.working_directory, version)
                indexes = os.path.join(self.working_directory, "Indexes")
                index_hd = os.path.join(indexes, "Index_HD")

                def upload(run):
                        """Returns why the file could not be copied, if it could not."""
                        try:
                                os.makedirs(os.path.dirname(dest), exist_ok=True)
                                shutil.copy2(file_path, dest)
                        except Exception as e:
                                return e

                        have_index = os.path.isdir(indexes) and any(
                                name.startswith("Index_") and name != "Index_HD"
                                and os.path.isdir(os.path.join(indexes, name))
                                for name in os.listdir(indexes))
                        if version == "SD":
                                if not have_index:
                                        wp.build_index_wavs("SD", dest, common_folder=indexes,
                                                            progress_cb=run.update, cancel=run.cancel)
                        else:
                                wp.build_index_wavs("HD", dest,
                                        common_folder=None if have_index else indexes,
                                        hd_only_folder=index_hd, progress_cb=run.update, cancel=run.cancel)
                        return None

                copy_error, _cancelled = self._run_task(
                        "Building Index", f"Extracting {version} sound effects to WAV...", upload)
                if copy_error:
                        QMessageBox.critical(self, "Error", f"Failed to copy WZSound:\n{copy_error}")
                        return

                self.update_project_buttons_state()
                self.update_cutscene_ui_state()
                QMessageBox.information(self, "WZSound Uploaded",
                        f"{version} WZSound uploaded. You can now patch to {version}.")

        def upload_cutscene_folder(self, version):
                """Copy a folder of demo (cutscene) .brsar files into ProgramData.

                This enables patching the cutscene/demo sounds for that version.
                """
                src_dir = QFileDialog.getExistingDirectory(
                        self, f"Select the {version} cutscene (demo) folder containing .brsar files",
                        self.working_directory)
                if not src_dir:
                        return

                brsar_files = []
                for root, _, files in os.walk(src_dir):
                        for fn in files:
                                if fn.lower().endswith(".brsar"):
                                        brsar_files.append(os.path.join(root, fn))

                if not brsar_files:
                        QMessageBox.information(self, "No Files Found",
                                "No .brsar files were found in that folder.")
                        return

                # Every sound of the files is held against the hash the game's has.
                check, cancelled = self._run_task(
                        "Checking Cutscenes", f"Checking {version} cutscene files...",
                        lambda run: wd.check_original_demos(version, brsar_files, run.update, run.cancel))
                if cancelled or not self._original_is_usable(version, "cutscene files", check):
                        return

                demo_dir = wp.demo_source_dir(self.working_directory, version)
                os.makedirs(demo_dir, exist_ok=True)

                # Decode the demo sounds to WAV into working_directory/Demo (sibling of Indexes).
                # SD and HD demos share the same layout, so only extract on the first
                # cutscene folder uploaded; later uploads just copy their .brsar files.
                demo_out = os.path.join(self.working_directory, wp.DEMO_DIR)
                have_demo = os.path.isdir(demo_out) and any(
                        os.path.isdir(os.path.join(demo_out, name)) for name in os.listdir(demo_out))

                def upload(run):
                        copied, errors = 0, []
                        for index, src_path in enumerate(brsar_files):
                                try:
                                        shutil.copy2(src_path, os.path.join(demo_dir, os.path.basename(src_path)))
                                        copied += 1
                                except Exception as e:
                                        errors.append(f"{os.path.basename(src_path)} -> {e}")
                                if have_demo:
                                        run.update(index + 1, len(brsar_files))
                        extracted = 0
                        if not have_demo:
                                # Sounds WZSound has too are already in Indexes and are not kept twice.
                                extracted = wp.build_demo_wavs(version, demo_dir, demo_out,
                                                               progress_cb=run.update, cancel=run.cancel,
                                                               index_root=os.path.join(self.working_directory, wp.INDEX_DIR))
                        return copied, errors, extracted

                if have_demo:
                        title, text = "Copying Cutscenes", f"Copying {version} cutscene files..."
                else:
                        title, text = "Extracting Cutscenes", f"Extracting {version} cutscene sounds to WAV..."
                (copied, errors, extracted), _cancelled = self._run_task(title, text, upload)

                self.update_cutscene_ui_state()
                self.update_project_buttons_state()

                msg = f"Copied {copied} cutscene .brsar file(s) for {version}."
                if have_demo:
                        msg += "\nDemo WAVs already extracted (shared across SD/HD)."
                else:
                        msg += f"\nExtracted {extracted} WAV sound(s) to the Demo folder."
                if errors:
                        msg += "\n\nErrors:\n" + "\n".join(errors[:10])
                QMessageBox.information(self, "Cutscene Folder Uploaded", msg)

                # If HD output reduction is on and the WZSound was already reduced,
                # also build the reduced versions of these newly-added demo files.
                if version == "HD" and self._reduce_hd_enabled() and self._reduced_hd_ready():
                        self._run_hd_reduction()
                        self.update_project_buttons_state()

        def eventFilter(self, source, event):
                # Every event of every input that describes itself comes through here
                # (thousands while a list is built): the kind of event is asked for once.
                kind = event.type()
                if source is self.ui.stacked_pages:
                        # What its pages need changes once they are styled and shown.
                        if kind in (QEvent.LayoutRequest, QEvent.Show):
                                source.setMinimumWidth(source.minimumSizeHint().width())
                elif (kind == QEvent.KeyPress and source.property(HOVER_KEY) in SOUND_ROW_HOVER_KEYS
                                and event.key() in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right)):
                        # Left to themselves the buttons pick the nearest one by position,
                        # rows of closed groups included.
                        if event.key() in (Qt.Key_Up, Qt.Key_Down):
                                self._step_sound_row(source, 1 if event.key() == Qt.Key_Down else -1)
                        return True
                elif kind == QEvent.ToolTip and source.property(SOUND_FILE_KEY):
                        # Asked for when it is shown: what a sound is made of changes.
                        QToolTip.showText(event.globalPos(), self._replacement_tip(source.property(SOUND_FILE_KEY)), source)
                        return True
                elif kind == QEvent.Enter:
                        key = source.property(HOVER_KEY)
                        description = self.hover_descriptions.get(key)
                        if description and not self._keeps_description(key):
                                self._described_key = key
                                with QSignalBlocker(self.ui.description_text):      # showing is not editing
                                        self.ui.description_text.setHtml(description)
                                        if self._description_file is not None:
                                                self._prepare_description_for_typing()
                return super().eventFilter(source, event)

        # ---- Editing the descriptions (local builds only) ----------------------- #

        def _step_sound_row(self, row, step):
                """Up or Down on a row of a sound list: select the row shown below
                (``step`` 1) or above it (-1), as a click on it would, and keep it in view."""
                group = row.group()
                if group is None:
                        return
                shown = sorted((button for button in group.buttons() if button.isVisibleTo(self)),
                               key=lambda button: button.mapToGlobal(QPoint(0, 0)).y())
                if row not in shown:
                        return
                index = shown.index(row) + step
                if not 0 <= index < len(shown):
                        return
                target = shown[index]
                target.setFocus()
                target.click()
                area = target.parentWidget()
                while area is not None and not isinstance(area, QScrollArea):
                        area = area.parentWidget()
                if area is not None:
                        area.ensureWidgetVisible(target, 0, 30)

        def _enable_description_editing(self):
                """Let the description box be typed in.

                Typing changes the description of the input the box is showing and saves
                it, as it is typed, to the program's own copy of ``hover_text.py``.
                """
                try:
                        self._description_file = hover_editor.DescriptionFile(
                                hover_editor.source_path(get_hover_descriptions),
                                os.path.join(self.working_directory, hover_editor.COPY_NAME))
                except (OSError, SyntaxError, ValueError) as e:
                        print(f"[WARN] The descriptions cannot be edited: {e}")
                        return
                self.hover_descriptions.update(self._description_file.changed)

                box = self.ui.description_text
                box.setReadOnly(False)
                box.setFocusPolicy(Qt.ClickFocus)
                box.setAcceptRichText(False)
                box.setUndoRedoEnabled(True)
                self._description_style = DescriptionStyle(box.document())
                box.textChanged.connect(self._on_description_edited)

        def _keeps_description(self, key):
                """Whether hovering the input ``key`` leaves the description box alone.

                While descriptions can be edited, the box keeps what is being typed when
                its own input is hovered again, and keeps everything while Ctrl is held,
                so the mouse can be brought to the box across other inputs.
                """
                if self._description_file is None:
                        return False
                return key == self._described_key or bool(QApplication.queryKeyboardModifiers() & Qt.ControlModifier)

        def _prepare_description_for_typing(self):
                """Take out the spaces the HTML's own line breaks leave at the ends of
                each paragraph, so that typing starts right against the text."""
                document = self.ui.description_text.document()
                cursor = QTextCursor(document)
                block = document.lastBlock()
                while block.isValid():
                        text = block.text()
                        kept = text.rstrip(" ")
                        for start, end in ((len(kept), len(text)), (0, len(kept) - len(kept.lstrip(" ")))):
                                if end > start:
                                        cursor.setPosition(block.position() + start)
                                        cursor.setPosition(block.position() + end, QTextCursor.KeepAnchor)
                                        cursor.removeSelectedText()
                        block = block.previous()
                document.clearUndoRedoStacks()      # undo goes back to this, no further

        def _on_description_edited(self):
                if self._described_key is None:
                        return
                lines = hover_editor.document_lines(self.ui.description_text.document())
                try:
                        description = self._description_file.set_lines(self._described_key, lines)
                except OSError as e:
                        print(f"[WARN] Could not save the description: {e}")
                        return
                if description is not None:
                        self.hover_descriptions[self._described_key] = description




        def convert_modified(self, project_name, instruction_file, file_path, demo_dir=None, info=None):
                """Make a project out of the modified WZSound ``file_path`` and, when
                given, the folder of modified cutscene files ``demo_dir``.

                ``info`` is what the WZSound says about the project it was patched from
                (see ``project_info``): the standard instructions that project had are
                included again, and ``instruction_file`` only names the instruction made
                for the changed sounds none of them selects.
                """
                project_name = format_name(project_name)
                project_dir = self._project_dir(project_name)
                instruction_file = format_name(instruction_file or "")
                is_new = not os.path.isdir(project_dir)

                def abandon():
                        """Leave no half-made project behind (its name would count as taken)."""
                        if is_new:
                                shutil.rmtree(project_dir, ignore_errors=True)

                # Step 1: Create the folder if it doesn't exist
                try:
                        os.makedirs(project_dir, exist_ok=True)
                        print(f"[INFO] Created or found existing folder: {project_dir}")
                        # Without the cutscene files the project leaves cutscenes alone.
                        self.write_cutscenes_flag(project_dir, bool(demo_dir))
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to create project folder:\n{e}")
                        return

                # Auto-detect the version from the file's header (a reduced or
                # rebuilt HD file can be the size of an SD one).
                version = wd.detect_wzsound_version(file_path)

                dest_path = os.path.join(project_dir, f"InputWZSound{version}", "WZSound.brsar")

                def scan(run):
                        # Step 3: Copy the imported file into the project.
                        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                        shutil.copy(file_path, dest_path)
                        print(f"[INFO] Copied modified {version} WZSound to: {dest_path}")

                        # Step 4: Find changed sounds by comparing each sound's BLAKE2b-64
                        # hash in the imported file to the hashes stored for it (SD, HD and
                        # reduced HD). Only the imported file is needed.
                        # A WZSound reduced by a different build of the encoder matches none of
                        # the stored hashes; for that case the decoded audio is compared with
                        # whichever original WZSound is available.
                        same_audio = None
                        for reference_version in (version, "SD" if version == "HD" else "HD"):
                                reference = wp.wzsound_source_path(self.working_directory, reference_version)
                                if os.path.isfile(reference):
                                        same_audio = wp.make_same_audio_check(reference_version, reference)
                                        break
                        # The cutscene files are the last part of the progress bar.
                        share = 0.8 if demo_dir else 1.0
                        changed = wd.diff_changed_keys_by_hash(
                                version, dest_path, cancel=run.cancel, same_audio=same_audio,
                                progress_cb=lambda done, total, _name="": run.update(share * done / (total or 1), 1))
                        changed_demo = []
                        if demo_dir:
                                changed_demo = wd.diff_changed_demo_keys(
                                        version, demo_dir, cancel=run.cancel,
                                        progress_cb=lambda done, total, _name="": run.update(share + (1 - share) * done / (total or 1), 1))
                        return changed, changed_demo

                try:
                        (changed, changed_demo), cancelled = self._run_task(
                                "Scanning WZSound", f"Scanning {version} WZSound for changes...", scan)
                except OSError as e:
                        abandon()
                        QMessageBox.critical(self, "Error", f"Failed to copy file:\n{e}")
                        return
                if cancelled:
                        abandon()
                        QMessageBox.information(self, "Cancelled", "Conversion cancelled.")
                        return

                if not changed and not changed_demo:
                        abandon()
                        QMessageBox.information(self, "No Changes Found",
                                "No modified sounds were detected in that WZSound or demo folder." if demo_dir
                                else "No modified sounds were detected in that WZSound.")
                        return

                # Every changed sound is a replacement of the project.
                changed_instructions = wd.changed_keys_to_instructions(changed, changed_demo)
                total_changed = len(changed) + len(changed_demo)

                # The instructions the file says its project had are included again; a new
                # instruction is only made for the changed sounds none of them selects.
                included = []
                if info is not None:
                        included, changed, changed_demo = project_info.split_changed(
                                version, self.working_directory, info, changed, changed_demo)
                project_instructions = list(included)

                if changed or changed_demo:
                        if not instruction_file:
                                # The file listed only standard instructions, yet they do not cover everything.
                                names = self._ask_convert_names(
                                        self, instruction=True, taken=included,
                                        note=f"{len(changed) + len(changed_demo)} changed sound(s) are not part of the instructions "
                                             "this WZSound lists. They need a new instruction file.")
                                if names is None:
                                        abandon()
                                        QMessageBox.information(self, "Cancelled", "Conversion cancelled.")
                                        return
                                instruction_file = format_name(names[1])

                        instruction_output_dir = os.path.join(self.working_directory, "Instructions")
                        os.makedirs(instruction_output_dir, exist_ok=True)
                        instruction_path = os.path.join(instruction_output_dir, f"{instruction_file}.yaml")
                        with open(instruction_path, "w", encoding="utf-8") as f:
                                yaml.dump(wd.changed_keys_to_instructions(changed, changed_demo), f,
                                        sort_keys=True, default_flow_style=False, allow_unicode=True)
                        project_instructions.append(instruction_file.replace("_", " "))
                        print(f"[SUCCESS] Instruction file: {instruction_path}")

                print(f"[SUCCESS] Detected {version}; {total_changed} changed sound(s). Instructions: {', '.join(project_instructions)}")

                # Step 5: Write 'instructions.yaml' in the project folder
                instruction_list_path = os.path.join(project_dir, "instructions.yaml")
                try:
                        with open(instruction_list_path, "w") as f:
                                yaml.dump(project_instructions, f, default_flow_style=False)
                        print(f"[INFO] Wrote instructions.yaml to: {instruction_list_path}")
                except Exception as e:
                        abandon()
                        QMessageBox.critical(self, "Error", f"Failed to write instructions.yaml:\n{e}")
                        return

                # Step 6: Generate converted BRWSD for the detected version.
                self.create_brwsd_converted(project_name, version, demo_dir, changed_instructions if included else None)

        def _version_paths(self, version):
                return (wp.wzsound_source_path(self.working_directory, version),
                        wp.demo_source_dir(self.working_directory, version))

        def create_brwsd_converted(self, project_name, version="SD", demo_dir=None, changed=None):
                """Turn the file imported into a project into the project's sounds and
                replacements.

                ``changed`` is the instruction dict of the changed sounds, given when the
                project's instructions select more than those.
                """
                project_dir = self._project_dir(project_name)

                # The originals are played from the sounds extracted from whichever
                # unmodified WZSound the user uploaded (it may be the other version).
                original_version = next(
                        (v for v in (version, "SD" if version == "HD" else "HD") if self._has_wzsound(v)), None)
                if original_version is None:
                        QMessageBox.critical(self, "Missing WZSound",
                                "You need an unmodified SD or HD WZSound to convert a project.")
                        return

                allow_cutscenes = self.read_cutscenes_flag(project_dir)
                imported = os.path.join(project_dir, f"InputWZSound{version}", "WZSound.brsar")

                def build(run):
                        instructions = ie.merged_instructions(
                                self.working_directory, ie.project_instruction_names(self.working_directory, project_name),
                                allow_cutscenes)
                        # The changed sounds of the imported file are the project's replacements.
                        manifest = wp.extract_sound_wavs(
                                version, changed or instructions, imported, demo_dir, os.path.join(project_dir, wp.MODIFIED_DIR),
                                progress_cb=run.update, cancel=run.cancel, wz_locations=wd.locate_sounds(version, imported),
                                demo_locations=lambda name: wd.locate_demo_sounds(
                                        version, name, os.path.join(demo_dir, f"{name}.brsar")))
                        if changed:
                                # The project's sounds are worked out as for any other project,
                                # and each replacement takes the name its sound has there.
                                replacements = manifest
                                manifest = wp.select_sounds(original_version, instructions, self.working_directory)
                                wp.carry_replacements(original_version, replacements, manifest, project_dir)
                        wd.save_manifest(project_dir, manifest)

                self._run_task("Creating Project Sounds", "Building project sounds...", build)
                self._write_project_version(project_dir, original_version)

                self._open_project(project_name)
                SuccessDialog(self).exec()

        def _ask_convert_names(self, parent, project=False, instruction=False, taken=(), note=""):
                """Ask for the names converting still needs: the project's, the new
                instruction file's, or both.  Returns ``(project name, instruction name)``
                with ``""`` for one not asked for, or ``None`` when the user gives up.

                ``taken`` are instruction names that may not be used again.
                """
                dialog = QDialog(parent)
                dialog.setWindowTitle("Convert Modified")
                layout = QVBoxLayout(dialog)
                if note:
                        note_label = QLabel(note)
                        note_label.setWordWrap(True)
                        layout.addWidget(note_label)

                project_input = instruction_input = None
                if project:
                        project_input = QLineEdit()
                        project_input.setPlaceholderText("Enter project name")
                        self.hook_hover(project_input, "convert_project_name_input")
                        layout.addWidget(QLabel("Project Name:"))
                        layout.addWidget(project_input)
                if instruction:
                        instruction_input = QLineEdit()
                        instruction_input.setPlaceholderText("Enter instruction file name")
                        self.hook_hover(instruction_input, "convert_instruction_name_input")
                        layout.addWidget(QLabel("Instruction File Name (Should be a short description of the types of sounds you edited):"))
                        layout.addWidget(instruction_input)

                taken = {str(name).replace("_", " ").lower() for name in taken}
                rules = "may only contain letters, numbers, spaces, underscores (_), and dashes (-)."

                def check():
                        fields = [("Project name", project_input), ("Instruction file name", instruction_input)]
                        for label, field in fields:
                                if field is None:
                                        continue
                                name = field.text().strip()
                                if not name:
                                        QMessageBox.warning(dialog, "Missing Input", f"{label} must be filled.")
                                        return
                                if not is_valid_filename(name):
                                        QMessageBox.critical(dialog, f"Invalid {label.title()}", f"{label} {rules}")
                                        return
                        if instruction_input is not None and instruction_input.text().strip().replace("_", " ").lower() in taken:
                                QMessageBox.critical(dialog, "Invalid Instruction File Name",
                                        "The project already has an instruction with that name.")
                                return
                        dialog.accept()

                continue_button = QPushButton("Continue")
                continue_button.setDefault(True)
                continue_button.clicked.connect(check)
                cancel_button = QPushButton("Cancel")
                cancel_button.clicked.connect(dialog.reject)
                row = QHBoxLayout()
                row.addStretch(1)
                row.addWidget(continue_button)
                row.addWidget(cancel_button)
                layout.addLayout(row)

                if dialog.exec() != QDialog.Accepted:
                        return None
                return (project_input.text().strip() if project_input else "",
                        instruction_input.text().strip() if instruction_input else "")

        def _free_project_name(self, name):
                """``name`` as a project folder name no project has yet: when it is taken
                a number is added to the end (2, 3, 4...)."""
                name = format_name(name)
                if not os.path.isdir(self._project_dir(name)):
                        return name
                numbered = re.fullmatch(r"(.+)_(\d+)", name)
                base, number = (numbered.group(1), int(numbered.group(2))) if numbered else (name, 1)
                while True:
                        number += 1
                        if not os.path.isdir(self._project_dir(f"{base}_{number}")):
                                return f"{base}_{number}"

        def open_modified_input_dialog(self):
                dialog = QDialog(self)
                dialog.setWindowTitle("Convert Modified")

                layout = QVBoxLayout(dialog)

                submit_button = QPushButton("Submit WZSound")
                submit_demo_button = QPushButton("Submit Demo Folder")
                continue_button = QPushButton("Continue")
                continue_button.setEnabled(False)
                self.hook_hover(submit_button, "convert_submit_button")
                self.hook_hover(submit_demo_button, "convert_submit_demo_button")
                self.hook_hover(continue_button, "convert_continue_button")

                layout.addWidget(QLabel(
                        "Submit a WZSound file (SD or HD) that IS MODIFIED with sound effects already replaced in it. The version is detected automatically.\n"
                        "If you also modified cutscene files, submit the demo folder that holds them. "
                        "Without it the project starts with cutscene instructions disallowed."))
                buttons = QHBoxLayout()
                buttons.addWidget(submit_button)
                buttons.addWidget(submit_demo_button)
                layout.addLayout(buttons)

                found_label = QLabel()
                found_label.setWordWrap(True)
                found_label.hide()
                layout.addWidget(found_label)

                row = QHBoxLayout()
                row.addStretch(1)
                row.addWidget(continue_button)
                layout.addLayout(row)

                submitted = {"wzsound": None, "demo": None, "info": None}

                def on_submit_wzsound():
                        file_path, _ = QFileDialog.getOpenFileName(
                                dialog, "Select Modified WZSound.brsar (SD or HD)", "", "BRSAR Files (*.brsar)")
                        if not file_path:
                                return
                        submitted["wzsound"] = file_path
                        # A WZSound patched by this program names its project and instructions.
                        info = submitted["info"] = project_info.read(file_path)
                        if info is None:
                                found_label.setText(
                                        "This WZSound does not say which project it came from: "
                                        "you will be asked for a project name and an instruction file name.")
                        else:
                                listed = ", ".join(info.standard_names) or "none"
                                found_label.setText(
                                        f"This {info.kind} WZSound was patched from the project \"{info.name}\" "
                                        f"(version {info.version}). Its standard instructions will be included: {listed}."
                                        + (" You will be asked to name a new instruction file for the changed sounds they do not cover."
                                           if info.has_custom else ""))
                        found_label.show()
                        submit_button.setEnabled(False)
                        continue_button.setEnabled(True)

                def on_submit_demo():
                        folder = QFileDialog.getExistingDirectory(
                                dialog, "Select the modified demo (cutscene) folder containing .brsar files")
                        if not folder:
                                return
                        if not any(name.lower().endswith(".brsar") for name in os.listdir(folder)):
                                QMessageBox.information(dialog, "No Files Found", "No .brsar files were found in that folder.")
                                return
                        submitted["demo"] = folder
                        submit_demo_button.setEnabled(False)

                def on_continue():
                        info = submitted["info"]
                        # The file's own project name is used as it is; names are only asked
                        # for when the file does not give them.
                        project_name = info.name.strip() if info is not None else ""
                        if not is_valid_filename(project_name):
                                project_name = ""
                        needs_instruction = info is None or info.has_custom
                        instruction_file = ""
                        if not project_name or needs_instruction:
                                names = self._ask_convert_names(
                                        dialog, project=not project_name, instruction=needs_instruction,
                                        taken=info.standard_names if info else ())
                                if names is None:
                                        return
                                project_name, instruction_file = names[0] or project_name, names[1]
                        project_name = self._free_project_name(project_name)
                        dialog.accept()
                        print(f"Submitted project: {project_name}, instruction file: {instruction_file or '(none needed)'}")
                        self.convert_modified(
                                project_name, instruction_file, submitted["wzsound"], submitted["demo"], submitted["info"])

                submit_button.clicked.connect(on_submit_wzsound)
                submit_demo_button.clicked.connect(on_submit_demo)
                continue_button.clicked.connect(on_continue)

                dialog.exec()


        def _run_task(self, title, text, task, render=None):
                """Run a long task behind a progress window (see ``run_with_progress``)."""
                # The task may be rewriting the files the button refresh reads.
                self.project_state_timer.stop()
                try:
                        return run_with_progress(self, title, text, task, render)
                finally:
                        self.project_state_timer.start()

        def _project_dir(self, project_name=None):
                return os.path.join(self.working_directory, "Projects", project_name or self.project_name)

        def _patched_folder(self, version):
                return os.path.join(self._project_dir(), f"ModifiedWZSound{version}")

        def _open_folder(self, path):
                if os.path.exists(path):
                        subprocess.Popen(f'explorer "{path}"')  # Windows only
                else:
                        QMessageBox.warning(self, "Folder Not Found", f"Folder does not exist:\n{path}")

        def _open_project(self, project_name):
                """Make ``project_name`` the current project and show it."""
                self.project_name = project_name
                self._note_project_opened(project_name)
                self.ui.label_project.setText(project_name.replace("_", " ").title())
                self.setup_project()

                # Show the project's cutscene setting without writing it back.
                self.ui.combo_allow_cutscene.blockSignals(True)
                self.ui.combo_allow_cutscene.setCurrentIndex(0 if self.read_cutscenes_flag(self._project_dir()) else 1)
                self.ui.combo_allow_cutscene.blockSignals(False)
                self.update_cutscene_ui_state()

                # Worked out again each time: the instructions may have changed since
                # the project was last open.
                self._update_project_sounds()

        # ---- The projects, by when they were opened ----------------------------- #

        def _recent_projects_path(self):
                return os.path.join(self.working_directory, "ProgramData", "recent_projects.json")

        def _recent_projects(self):
                """The names of the projects that were opened, the last one first."""
                try:
                        with open(self._recent_projects_path(), "r", encoding="utf-8") as f:
                                names = json.load(f)
                        return [name for name in names if isinstance(name, str)] if isinstance(names, list) else []
                except (OSError, ValueError):
                        return []

        def _note_project_opened(self, project_name):
                """Keep that ``project_name`` is the project that was opened last."""
                names = [project_name] + [name for name in self._recent_projects() if name != project_name]
                try:
                        os.makedirs(os.path.dirname(self._recent_projects_path()), exist_ok=True)
                        with open(self._recent_projects_path(), "w", encoding="utf-8") as f:
                                json.dump(names, f, indent=2)
                except OSError as e:
                        print(f"[WARN] Could not keep which project was opened last: {e}")

        def _projects_by_last_use(self):
                """The project folders, the one that was opened last first.

                A project that was never noted as opened (it is from before that was
                kept, or was copied in) comes after those that were, the newest first.
                The time of a folder alone does not tell that: it only changes when
                something is added to or taken out of the folder itself, not when a
                sound in one of its folders is saved.  So the files in it count too.
                """
                projects_dir = os.path.join(self.working_directory, "Projects")

                def newest(name):
                        folder = os.path.join(projects_dir, name)
                        try:
                                with os.scandir(folder) as entries:
                                        return max([os.path.getmtime(folder)] + [entry.stat().st_mtime for entry in entries])
                        except OSError:
                                return 0.0

                try:
                        names = [name for name in os.listdir(projects_dir) if os.path.isdir(os.path.join(projects_dir, name))]
                except OSError:
                        return []
                recent = self._recent_projects()
                opened = [name for name in recent if name in names]
                return opened + sorted((name for name in names if name not in opened), key=newest, reverse=True)

        def _settings_path(self):
                return os.path.join(self.working_directory, "ProgramData", "settings.json")

        def _load_settings(self):
                settings = dict(SETTINGS_DEFAULTS)
                try:
                        with open(self._settings_path(), "r", encoding="utf-8") as f:
                                stored = json.load(f)
                        for name, value in stored.items():
                                if isinstance(SETTINGS_DEFAULTS.get(name), bool):
                                        settings[name] = bool(value)
                                elif name == "default_level" and value in rwav_converter.LEVELS:
                                        settings[name] = value
                except (OSError, ValueError, AttributeError):
                        pass

                # "Reduce HD Output" used to be a flag file of its own.
                old_flag = os.path.join(self.working_directory, "ProgramData", "reduce_hd.txt")
                if os.path.isfile(old_flag):
                        settings["reduce_hd_output"] = True
                        if self._save_settings(settings):
                                try:
                                        os.remove(old_flag)
                                except OSError:
                                        pass
                return settings

        def _save_settings(self, settings):
                try:
                        os.makedirs(os.path.dirname(self._settings_path()), exist_ok=True)
                        with open(self._settings_path(), "w", encoding="utf-8") as f:
                                json.dump(settings, f, indent=2)
                        return True
                except OSError as e:
                        print(f"[WARN] Could not save settings: {e}")
                        return False

        def _set_setting(self, name, value):
                self.settings[name] = bool(value)
                self._save_settings(self.settings)
                self._apply_settings()

        def _apply_settings(self):
                hidden = self.settings["hide_descriptions"]
                self.ui.description_text.setVisible(not hidden)
                # Description, instructions and sounds share the width 1 : 2 : 2 (the
                # layout's stretch factors); without the description the other two
                # stay equal.

        def open_settings(self):
                SettingsDialog(self).exec()

        def set_default_level(self, level):
                """Keep ``level`` (one of ``rwav_converter.LEVELS``) as how loud a
                replacement is made when it does not say itself, and make the
                replacements of the open project that do not say as loud as that."""
                if level not in rwav_converter.LEVELS or level == self.settings["default_level"]:
                        return
                self.settings["default_level"] = level
                self._save_settings(self.settings)
                self._apply_default_level()

        def _apply_default_level(self):
                """Make the replacements of the open project that have no volume of their
                own as loud as the setting says (see ``wav_project.apply_default_level``)."""
                if not self.project_name:
                        return
                project_dir = self._project_dir()
                if not wp.default_level_followers(project_dir):
                        return
                version, level = self._project_version(), self.settings["default_level"]
                # The player may have one of them open: it is let go of before they are written.
                self.media_player.stop()
                self.media_player.setSource(QUrl())
                try:
                        summary, _cancelled = self._run_task(
                                "Default DB", "Setting the volume of the replacements...",
                                lambda run: wp.apply_default_level(self.working_directory, version, project_dir, level,
                                                                   run.update, run.cancel))
                except Exception as e:
                        QMessageBox.critical(QApplication.activeModalWidget() or self, "Error",
                                             f"Could not set the volume of the replacements:\n{e}")
                        return
                finally:
                        self._load_media(autoplay=False)
                name = next(name for kept, name, _hover_key in LEVELS if kept == level)
                print(f"{name}: {summary['changed']} of {summary['followers']} replacements without a setting of their own "
                      f"changed ({summary['own']} have their own)")
                left = summary["no_original"] + summary["failed"]
                if left:
                        names = "\n".join(left[:15]) + (f"\n... and {len(left) - 15} more" if len(left) > 15 else "")
                        QMessageBox.warning(
                                QApplication.activeModalWidget() or self, "Default DB",
                                f"{len(left)} replacement(s) were left as they are, because the original sound "
                                f"could not be read or the replacement could not be written:\n{names}")

        def _run_hd_reduction(self):
                """Reduce whatever HD files still need it (WZSound and/or demos).

                Returns True on success or when there is nothing to do; False if
                cancelled or failed.
                """
                do_wz, demo_files = wp.pending_reduced_hd(self.working_directory)
                if not do_wz and not demo_files:
                        return True  # already reduced

                if do_wz and demo_files:
                        line1 = "Reducing HD WZSound and cutscenes (one time)..."
                elif do_wz:
                        line1 = "Reducing HD WZSound (one time)..."
                else:
                        line1 = "Reducing HD cutscene (demo) files only..."

                def render(dialog, done, total):
                        counts = ""
                        if total:
                                done = min(done, total)
                                bar = dialog.ui.progressBar
                                bar.setMaximum(total)
                                bar.setValue(done)
                                bar.setTextVisible(True)
                                bar.setFormat("%p%  (%v / %m sounds)")
                                counts = f"{done} / {total} sounds"
                        dialog.ui.generated_text.setText(f"{line1}\nThis can take awhile...\n{counts}")

                try:
                        _result, cancelled = self._run_task(
                                "Reducing HD Output", "",
                                lambda run: wp.build_reduced_hd(self.working_directory, progress_cb=run.update, cancel=run.cancel),
                                render)
                except Exception as e:
                        QMessageBox.critical(self, "Reduce Failed",
                                f"Could not reduce HD output:\n{e}")
                        return False
                return not cancelled

        def _reduce_hd_enabled(self):
                return self.settings["reduce_hd_output"]

        def _reduced_hd_ready(self):
                return os.path.isfile(wp.reduced_hd_wzsound_path(self.working_directory))

        def reduce_hd_active(self):
                """Whether HD patches currently use the size-reduced files."""
                return self._reduce_hd_enabled() and self._reduced_hd_ready()

        def set_reduce_hd(self, checked):
                """Turn "Reduce HD Output" on or off; returns the state it ends up in."""
                if not checked:
                        self._set_setting("reduce_hd_output", False)
                        return False

                if not self._has_wzsound("HD"):
                        QMessageBox.warning(self, "No HD WZSound",
                                "Upload an HD WZSound first before reducing HD output.")
                        return False

                if not self._run_hd_reduction():
                        return False

                self._set_setting("reduce_hd_output", True)
                QMessageBox.information(self, "Reduce HD Output",
                        "HD output will now be patched using the size-reduced files.")
                return True

        def patch_wzsound(self, version):
                """Patch a copy of the unmodified ``version`` WZSound (and its cutscene
                files) with the project's replacements."""
                project_dir = self._project_dir()
                if not wd.load_manifest(project_dir):
                        QMessageBox.warning(self, "No Project Sounds", "Create the project sounds first.")
                        return
                source, demo_dir = self._version_paths(version)
                if not os.path.isfile(source):
                        QMessageBox.warning(self, f"No {version} WZSound",
                                f"Upload an {version} WZSound first (Upload {version} WZSound) before patching {version}.")
                        return
                if not wp.replaced_sounds(project_dir):
                        QMessageBox.warning(self, "No Replaced Sounds", "Replace at least one sound before patching.")
                        return

                out_root = self._patched_folder(version)
                out_wzsound = os.path.join(out_root, "WZSound.brsar")
                # A sound is replaced wherever the game keeps a copy of it, the cutscene
                # files included, unless the project leaves cutscenes alone.
                out_demo_dir = os.path.join(out_root, "demo") if self.read_cutscenes_flag(project_dir) else None
                os.makedirs(out_root, exist_ok=True)

                # "Reduce HD Output": patch the size-reduced HD files instead.
                reduced = version == "HD" and self.reduce_hd_active()
                project_name = self.project_name

                def patch(run):
                        if reduced:
                                summary = wp.patch_reduced_hd(
                                        project_dir, source, wp.reduced_hd_wzsound_path(self.working_directory),
                                        demo_dir, wp.reduced_hd_demo_dir(self.working_directory),
                                        out_wzsound, out_demo_dir=out_demo_dir, progress_cb=run.update, cancel=run.cancel)
                        else:
                                summary = wp.patch_project(
                                        version, project_dir, source, demo_dir,
                                        out_wzsound, out_demo_dir=out_demo_dir, progress_cb=run.update, cancel=run.cancel)
                        if not run.cancel["cancelled"] and os.path.isfile(out_wzsound):
                                # Say after the end of the file which project it came from, for
                                # "Convert Modified WZSound to Project".
                                names = ie.project_instruction_names(self.working_directory, project_name)
                                project_info.write(
                                        out_wzsound, "HDsmall" if reduced else version, project_info.program_version(),
                                        project_name.replace("_", " "),
                                        project_info.instruction_ids(self.working_directory, names))
                        return summary

                summary, cancelled = self._run_task(f"Patching {version} WZSound", f"Patching {version} WZSound...", patch)
                if cancelled:
                        return
                self._report_unencodable(summary)
                self._show_patch_done(version)

        def _report_unencodable(self, summary):
                """Tell the user about replacements the patch had to leave out."""
                failed = summary.get("failed") or []
                if not failed:
                        return
                shown = "\n".join(failed[:15]) + (f"\n... and {len(failed) - 15} more" if len(failed) > 15 else "")
                QMessageBox.warning(self, "Some Replacements Were Skipped",
                        "These replacements could not be encoded and were left out of the patch "
                        "(a replacement must be a 16-bit PCM WAV):\n\n" + shown)

        def _show_patch_done(self, version):
                msg_box = QMessageBox(self)
                msg_box.setIcon(QMessageBox.Information)
                msg_box.setWindowTitle(f"WZSound {version} Patch Applied")
                msg_box.setText(f"Successfully applied WZSound {version} patch.")

                open_button = msg_box.addButton(
                        "Open WZSoundHD Location" if version == "HD" else "Open WZSound Location", QMessageBox.AcceptRole)
                close_button = msg_box.addButton("Close", QMessageBox.RejectRole)
                self.hook_hover(open_button, f"patch_{version.lower()}_done_open_button")
                self.hook_hover(close_button, f"patch_{version.lower()}_done_close_button")

                msg_box.exec()
                if msg_box.clickedButton() == open_button:
                        self._open_folder(self._patched_folder(version))

        def load_project(self):
                if not os.path.exists(os.path.join(self.working_directory, "Projects")):
                        QMessageBox.information(self, "No Projects", "No projects found. Create one first.")
                        return

                # The project that was opened last is first, so it is the one offered.
                project_folders = self._projects_by_last_use()
                if not project_folders:
                        QMessageBox.information(self, "No Projects", "No project folders found in the Projects directory.")
                        return

                # Map formatted names (with spaces) to real folder names
                project_map = {folder.replace("_", " "): folder for folder in project_folders}
                formatted_names = list(project_map.keys())

                # Ask user to select a project
                selected_name, ok = QInputDialog.getItem(
                        self,
                        "Load Project",
                        "Select a project:",
                        formatted_names,
                        editable=False
                )

                if ok and selected_name:
                        self._open_project(project_map[selected_name])
                        print(f"Loaded project: {self.project_name}")


        def create_project(self):
                # Prompt the user to enter a project name
                name, ok = QInputDialog.getText(self, "Create Project", "Enter a name for the project:")

                if ok and name.strip():
                        if not is_valid_filename(name):
                                QMessageBox.critical(
                                        self,
                                        "Invalid Name",
                                        "Project name may only contain letters, numbers, spaces, underscores (_), and dashes (-)."
                                )
                                return

                        # Format: Capitalize first letter of each word, replace spaces with underscores
                        project_name = name.strip().title().replace(" ", "_")
                        try:
                                os.makedirs(self._project_dir(project_name), exist_ok=True)
                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to create project folder:\n{e}")
                                return
                        self._open_project(project_name)

        def create_instructions(self):
                name, ok = QInputDialog.getText(
                        self,
                        "Create Instructions",
                        "Enter a name for this set of instructions. \nIt should explain what types of sound effects it is trying to export."
                )
                if not ok or not name.strip():
                        return
                if not is_valid_filename(name):
                        QMessageBox.critical(
                                self,
                                "Invalid Name",
                                "Instruction name may only contain letters, numbers, spaces, underscores (_), and dashes (-)."
                        )
                        return

                path = ie.new_instruction_path(self.working_directory, name)
                if os.path.exists(path):
                        QMessageBox.warning(self, "Name In Use",
                                "Instructions with that name already exist. Use Edit Instructions to change them.")
                        return
                self._open_sound_browser(f"Creating: {name.strip().title()}", ie.Instruction(), path)

        def edit_instructions(self):
                files = ie.instruction_files(self.working_directory)
                if not files:
                        QMessageBox.information(self, "No Instructions", "There are no instruction files to edit yet.")
                        return
                dialog = InstructionPickerDialog(files, self)
                if dialog.exec() != QDialog.Accepted or not dialog.selected_path:
                        return
                try:
                        instruction = ie.read_instruction(dialog.selected_path)
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to load file:\n{e}")
                        return
                self._open_sound_browser(f"Editing: {dialog.selected_name}", instruction, dialog.selected_path)

        def explore_sounds(self):
                self._open_sound_browser("Exploring Sounds")

        def extract_instructions(self):
                """Put the sounds of every instruction file into ``Instructions/Sounds/<name>``."""
                files = ie.instruction_files(self.working_directory)
                if not files:
                        QMessageBox.information(self, "No Instructions", "There are no instruction files to extract yet.")
                        return
                version = "SD" if self._has_wzsound("SD") else "HD"

                def extract(run):
                        instructions, unreadable = {}, []
                        for _display, path in files:
                                name = os.path.splitext(os.path.basename(path))[0]
                                try:
                                        instructions[name] = ie.merged_instructions(self.working_directory, [name], True)
                                except Exception as error:
                                        unreadable.append(f"{name}: {error}")
                        summary = wp.extract_instruction_sounds(
                                self.working_directory, version, instructions, progress_cb=run.update, cancel=run.cancel)
                        return summary, len(instructions), unreadable

                try:
                        (summary, count, unreadable), cancelled = self._run_task(
                                "Extracting Instructions", "Extracting the sounds of every instruction...", extract)
                except OSError as error:
                        QMessageBox.critical(self, "Error", f"Failed to extract the instructions:\n{error}")
                        return
                if cancelled:
                        return

                folder = os.path.join(self.working_directory, wp.INSTRUCTION_SOUNDS_DIR)
                text = f"Extracted {summary['sounds']} sound(s) of {count} instruction(s) to:\n{folder}"
                for title, items in (("These sounds could not be extracted", summary["missing"]),
                                     ("These instructions could not be read", unreadable)):
                        if items:
                                text += f"\n\n{title}:\n" + "\n".join(items[:10])
                                if len(items) > 10:
                                        text += f"\n... and {len(items) - 10} more"
                msg_box = QMessageBox(self)
                msg_box.setIcon(QMessageBox.Warning if summary["missing"] or unreadable else QMessageBox.Information)
                msg_box.setWindowTitle("Instructions Extracted")
                msg_box.setText(text)
                open_button = msg_box.addButton("Open Sounds Location", QMessageBox.AcceptRole)
                close_button = msg_box.addButton("Close", QMessageBox.RejectRole)
                self.hook_hover(open_button, "extract_instructions_done_open_button")
                self.hook_hover(close_button, "extract_instructions_done_close_button")
                msg_box.exec()
                if msg_box.clickedButton() == open_button:
                        self._open_folder(folder)

        def _open_sound_browser(self, title, instruction=None, path=None):
                """Show the sound list page: with an instruction to edit, or just to listen."""
                self._instruction_path = path
                editing = instruction is not None
                self.ui.button_save_changes.setVisible(editing)
                self.ui.button_cancel_changes.setVisible(editing)
                self.ui.button_back.setVisible(not editing)
                self.sound_browser.open(title, instruction)
                self.ui.stacked_pages.setCurrentIndex(1)

        def move(self):
                options_list = self.ui.list_options
                project_list = self.ui.list_project

                # Determine source and target lists based on selection
                if options_list.selectedItems():
                        source = options_list
                        target = project_list
                elif project_list.selectedItems():
                        source = project_list
                        target = options_list
                else:
                        return

                # Move selected items
                for item in source.selectedItems():
                        target.addItem(item.text())
                        source.takeItem(source.row(item))

                # The project's instructions changed: save them and list its sounds again.
                self._save_project_instruction_order()
                if self.project_name:
                        self._update_project_sounds()

        def _save_project_instruction_order(self):
                if not self.project_name:
                        return
                path = os.path.join(self._project_dir(), "instructions.yaml")
                names = [self.ui.list_project.item(i).text() for i in range(self.ui.list_project.count())]
                try:
                        with open(path, "w", encoding="utf-8") as f:
                                yaml.safe_dump(names, f, sort_keys=False, allow_unicode=True)
                except Exception as e:
                        print(f"[WARN] Failed to save instruction order: {e}")

        def _on_project_list_reordered(self, *args):
                self._save_project_instruction_order()
                if self.project_name:
                        self.populate_sound_rows()

        def cancel_changes(self):
                self.sound_browser.leave()
                self.ui.stacked_pages.setCurrentIndex(0)

        def save_changes(self):
                try:
                        ie.write_instruction(self._instruction_path, self.sound_browser.instruction)
                except Exception as e:
                        QMessageBox.critical(self, "Save Failed", f"Could not save file:\n{e}")
                        return
                self.cancel_changes()
                # Show the new or changed instructions in the lists and the sound groups.
                if self.project_name:
                        self.setup_project()
                        self._update_project_sounds()       # the project's sounds may have changed

        def _update_project_sounds(self):
                """Work out which sounds the project's instructions select, and list them.

                Done whenever that may have changed: the project is opened, an instruction
                is moved in or out of it or edited, or cutscenes are allowed or not.
                Nothing is extracted: the sounds are played from the Indexes and Demo folders.
                """
                project_dir = self._project_dir()
                version = "SD" if self._has_wzsound("SD") else "HD"
                try:
                        instructions = ie.merged_instructions(
                                self.working_directory, ie.project_instruction_names(self.working_directory, self.project_name),
                                self.read_cutscenes_flag(project_dir))
                except Exception as error:
                        QMessageBox.warning(self, "Instructions Not Read",
                                f"The project's instructions could not be read:\n{error}")
                        self.populate_sound_rows()
                        self.update_project_buttons_state()
                        return
                previous = wd.load_manifest(project_dir)
                manifest = wp.select_sounds(version, instructions, self.working_directory)
                if manifest != previous:
                        wd.save_manifest(project_dir, manifest)
                # Sounds already replaced stay replaced, whatever name they come back under.
                wp.carry_replacements(version, previous, manifest, project_dir)
                self._write_project_version(project_dir, version)

                self.populate_sound_rows()
                self.update_project_buttons_state()

        def _write_project_version(self, project_dir, version):
                try:
                        with open(os.path.join(project_dir, "project_version.txt"), "w", encoding="utf-8") as f:
                                f.write(version)
                except OSError:
                        pass

        def _project_version(self):
                if not self.project_name:
                        return "SD"
                path = os.path.join(self._project_dir(), "project_version.txt")
                try:
                        with open(path, "r", encoding="utf-8") as f:
                                v = f.read().strip()
                                return v if v in ("SD", "HD") else "SD"
                except OSError:
                        return "SD"

        # ---- Player panel (shared editor shown below the sound list) ---------- #

        def _build_player_panel(self):
                self.selected_filename = None
                self._source = "original"
                self._row_buttons = {}
                self._row_meta = {}
                self._groups = []
                self._row_group = None

                # Count header shown directly above the sound list.
                self.count_label = QLabel("0/0 replaced")
                self.count_label.setStyleSheet("padding: 2px 4px; font-weight: bold;")
                self.ui.verticalLayout_2.insertWidget(0, self.count_label)

                # The sound bank takes the place of the count and of the project's
                # sounds while a replacement is tried out (see ``_enter_sound_bank``).
                self._bank_target = None        # the project sound being replaced, while the sound bank is shown
                self._bank_selected = None      # the sound-bank file picked to replace it
                self._bank_expanded = {}        # dropdown name -> whether it is open
                self._bank_rows = []            # the rows of its list, in order
                self._bank_group_clips = []     # (the rows of a dropdown, the label of its header that counts the clips among them)
                self._bank_marked = set()       # the sounds marked (Ctrl or Shift) to be dragged together
                self._bank_anchor = None        # where a Shift-click's range starts
                self._bank_drop = None          # (sounds, dropdown or None) dropped by the drag in progress
                self._bank_clips = []           # the sounds added as clips of the replacement, in order
                self._bank_effects = None       # how the effects are set for them, when that is known
                self._trim_view = None          # what trims a replacement, while it is shown
                self._trim_hidden = []          # what it is shown in place of
                self.sound_bank_add = QPushButton("Add Sound Effects to Sound Bank")
                self.sound_bank_add.clicked.connect(self._add_to_sound_bank)
                self.sound_bank_add_group = QPushButton("Add Dropdown")
                self.sound_bank_add_group.clicked.connect(self._add_sound_bank_group)
                self.sound_bank_bar = QWidget()
                bar = QHBoxLayout(self.sound_bank_bar)
                bar.setContentsMargins(0, 0, 0, 0)
                bar.addWidget(self.sound_bank_add, 1)
                bar.addWidget(self.sound_bank_add_group)
                self.sound_bank_bar.hide()
                self.ui.verticalLayout_2.insertWidget(1, self.sound_bank_bar)
                self.sound_bank_list = QScrollArea()
                self.sound_bank_list.setWidgetResizable(True)
                self.sound_bank_list.hide()
                self.ui.verticalLayout_2.insertWidget(
                        self.ui.verticalLayout_2.indexOf(self.ui.sound_effects_edit) + 1, self.sound_bank_list)

                self.audio_output = QAudioOutput()
                self.media_player = QMediaPlayer()
                self.media_player.setAudioOutput(self.audio_output)
                self.media_player.positionChanged.connect(self._on_position_changed)
                self.media_player.durationChanged.connect(self._on_duration_changed)
                self.media_player.playbackStateChanged.connect(self._on_playback_state_changed)

                panel = QFrame()
                panel.setObjectName("player_panel")
                panel.setFrameShape(QFrame.StyledPanel)
                vbox = QVBoxLayout(panel)
                vbox.setContentsMargins(6, 4, 6, 4)
                vbox.setSpacing(4)

                # Row 1: Original/Modified toggle + Replace
                row1 = QHBoxLayout()
                self.radio_original = QRadioButton("Original")
                self.radio_modified = QRadioButton("Modified")
                self.radio_original.setChecked(True)
                self._source_group = QButtonGroup(self)
                self._source_group.addButton(self.radio_original)
                self._source_group.addButton(self.radio_modified)
                self.radio_original.toggled.connect(lambda on: self._set_source("original") if on else None)
                self.radio_modified.toggled.connect(lambda on: self._set_source("modified") if on else None)
                # On the project's sounds there is "Replace", which shows the sound bank
                # (``panel_test``); there it is "Back", followed by "Add Clip" and
                # "Edit Clips", which goes on to the clips (``panel_replace``; see
                # ``_show_sound_bank``).
                self.panel_replace = QPushButton("Edit Clips")
                self.panel_replace.clicked.connect(self._replace_selected)
                self.panel_test = QPushButton("Replace")
                self.panel_test.clicked.connect(self._toggle_sound_bank)
                self.panel_add_clip = QPushButton("Add Clip")
                self.panel_add_clip.clicked.connect(self._toggle_bank_clip)
                self._panel_buttons = QHBoxLayout()
                buttons = (self.panel_test, self.panel_add_clip, self.panel_replace)
                for button in buttons:
                        self._panel_buttons.addWidget(button)
                row1.addWidget(self.radio_original)
                row1.addWidget(self.radio_modified)
                row1.addStretch(1)
                row1.addLayout(self._panel_buttons)
                self._show_panel_buttons(False)

                # Row 2: play/pause / seek bar / timestamps
                row2 = QHBoxLayout()
                self.btn_play_pause = QPushButton()
                self.btn_play_pause.setFixedWidth(32)
                self.btn_play_pause.setToolTip("Play")
                self.btn_play_pause.clicked.connect(self._toggle_playback)
                self._play_icon = playback_icon(self.btn_play_pause, playing=False)
                self._pause_icon = playback_icon(self.btn_play_pause, playing=True)
                self.btn_play_pause.setIcon(self._play_icon)
                self.seek_slider = QSlider(Qt.Horizontal)
                self.seek_slider.setRange(0, 0)
                self.seek_slider.sliderMoved.connect(self.media_player.setPosition)
                self.time_label = QLabel("0:00 / 0:00")
                row2.addWidget(self.btn_play_pause)
                row2.addWidget(self.seek_slider, 1)
                row2.addWidget(self.time_label)

                vbox.addLayout(row1)
                vbox.addLayout(row2)

                for name in ("radio_original", "radio_modified", "panel_test", "panel_add_clip",
                             "btn_play_pause", "seek_slider", "sound_bank_add", "sound_bank_add_group"):
                        self.hook_hover(getattr(self, name), name)
                self.hook_hover(self.panel_replace, "panel_replace_sound_bank")

                self.player_panel = panel
                self.ui.verticalLayout_2.addWidget(panel)
                panel.setVisible(False)
                self._set_player_enabled(False)

        def _show_panel_buttons(self, sound_bank):
                """Show the panel's buttons that the page that is shown has."""
                for button in (self.panel_add_clip, self.panel_replace):
                        button.setVisible(sound_bank)

        def _set_player_enabled(self, enabled):
                for widget in (self.radio_original, self.radio_modified, self.panel_test, self.panel_replace,
                               self.btn_play_pause, self.seek_slider):
                        widget.setEnabled(enabled)

        def _toggle_playback(self):
                if self.media_player.playbackState() == QMediaPlayer.PlayingState:
                        self.media_player.pause()
                else:
                        self.media_player.play()

        def _on_playback_state_changed(self, state):
                playing = state == QMediaPlayer.PlayingState
                self.btn_play_pause.setIcon(self._pause_icon if playing else self._play_icon)
                self.btn_play_pause.setToolTip("Pause" if playing else "Play")

        def _status_icon(self, replaced):
                pix = QPixmap(14, 14)
                pix.fill(Qt.transparent)
                painter = QPainter(pix)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(60, 200, 90) if replaced else QColor(210, 70, 70))
                painter.drawEllipse(2, 2, 10, 10)
                painter.end()
                return QIcon(pix)

        def populate_sound_rows(self):
                """Fill the sound list with one clickable row per sound effect."""
                container = self.ui.scrollAreaWidgetContents
                layout = container.layout()
                if layout is None:
                        layout = QVBoxLayout(container)
                        layout.setContentsMargins(4, 4, 4, 4)
                        layout.setSpacing(1)
                while layout.count():
                        item = layout.takeAt(0)
                        w = item.widget()
                        if w is not None:
                                w.deleteLater()

                self._row_buttons = {}
                self._row_meta = {}
                self._groups = []
                self._row_group = QButtonGroup(self)
                self._row_group.setExclusive(True)
                self.selected_filename = None
                # The sounds change: a replacement that is being trimmed is given up.
                if self._trim_view is not None:
                        self._trim_view.reject()
                self._show_sound_bank(None)
                self.media_player.stop()
                self.media_player.setSource(QUrl())
                self.seek_slider.setRange(0, 0)
                self.time_label.setText(f"{self._format_time(0)} / {self._format_time(0)}")
                self._set_player_enabled(False)
                # Shown with the project rather than on the first click on a
                # sound: showing it for the first time takes a noticeable moment.
                self.player_panel.setVisible(bool(self.project_name))

                if not self.project_name:
                        self._update_count_label()
                        return

                project_dir = self._project_dir()
                modified_dir = os.path.join(project_dir, wp.MODIFIED_DIR)
                manifest = wd.load_manifest(project_dir)
                if not manifest:
                        self._update_count_label()
                        return

                version = self._project_version()
                self._modified_dir = modified_dir

                groups = self._compute_instruction_groups(manifest, version)
                # A sound no instruction of the project selects is not part of the
                # project (an instruction file changed under it): it is dropped.
                selected = {filename for _name, filenames in groups for filename in filenames}
                if len(selected) != len(manifest):
                        manifest = {filename: keys for filename, keys in manifest.items() if filename in selected}
                        wd.save_manifest(project_dir, manifest)
                self._manifest = manifest

                meta_rows = {r["filename"]: r for r in wp.rows(manifest, version)}

                # Each sound belongs to only the FIRST group (by list order) that
                # selects it; later groups don't repeat it, and groups that end up
                # empty get no dropdown.
                grouped = set()
                for name, filenames in groups:
                        unique = [f for f in filenames if f not in grouped]
                        if not unique:
                                continue
                        grouped.update(unique)
                        self._add_sound_group(layout, name, unique, meta_rows)

                layout.addStretch(1)
                self._update_count_label()

        def _compute_instruction_groups(self, manifest, version):
                """Return ordered ``[(instruction_name, [filenames])]`` for the project."""
                allow_cutscenes = self.read_cutscenes_flag(self._project_dir())
                groups = []
                for name in ie.project_instruction_names(self.working_directory, self.project_name):
                        name = str(name).strip()
                        if not name:
                                continue
                        try:
                                instr = ie.merged_instructions(self.working_directory, [name], allow_cutscenes)
                        except Exception:
                                instr = {}
                        groups.append((name, wp.filenames_for_instructions(version, instr, manifest)))
                return groups

        def _add_sound_group(self, layout, name, filenames, meta_rows):
                expanded = self.settings["start_expanded"]
                header = QPushButton()
                self.hook_hover(header, "sound_group_header")
                header.setCheckable(True)
                header.setChecked(expanded)
                header.setStyleSheet(
                        "QPushButton { text-align: left; padding: 4px 6px; font-weight: bold; "
                        "background-color: #2a2a2a; border: none; }"
                )
                # Its place in the list comes first: shown without a parent, it would
                # open as a window of its own for a moment.
                container = QWidget(layout.parentWidget())
                container.setVisible(expanded)
                vbox = QVBoxLayout(container)
                vbox.setContentsMargins(14, 0, 0, 4)
                vbox.setSpacing(1)

                for filename in filenames:
                        row = meta_rows.get(filename)
                        if row is None:
                                continue
                        vbox.addWidget(self._make_row_button(filename, row))

                record = {"name": name, "filenames": filenames, "header": header, "container": container}
                self._groups.append(record)

                def toggle(checked, rec=record):
                        rec["container"].setVisible(checked)
                        self._set_group_header(rec)
                header.toggled.connect(toggle)

                layout.addWidget(header)
                layout.addWidget(container)
                self._set_group_header(record)

        def _make_row_button(self, filename, row):
                mod_path = os.path.join(self._modified_dir, filename)
                has_mod = os.path.isfile(mod_path)
                btn = QPushButton(row["compact_name"])
                self.hook_hover(btn, "sound_row_button")
                btn.setProperty(SOUND_FILE_KEY, filename)       # for what it tells when hovered (see ``eventFilter``)
                btn.setCheckable(True)
                btn.setIcon(self._status_icon(has_mod))
                btn.setStyleSheet("QPushButton { text-align: left; padding: 3px 6px; }")
                btn.clicked.connect(lambda _=False, fn=filename: self.select_sound(fn))
                self._row_group.addButton(btn)
                self._row_buttons.setdefault(filename, []).append(btn)
                self._row_meta.setdefault(filename, {
                        "mod_path": mod_path,
                        "keys": self._manifest[filename],
                })
                return btn

        def _replacement_tip(self, filename):
                """What a sound of the project tells when it is hovered: the sounds of the
                sound bank it was replaced with, in the order they play."""
                meta = self._row_meta.get(filename)
                if meta is None or not os.path.isfile(meta["mod_path"]):
                        return "Sound not replaced"
                recipe = wp.load_sound_bank_recipes(self._project_dir()).get(filename)
                if not recipe:
                        return "Replaced with a sound that is not from the Sound Bank"
                used = []
                for clip in recipe["clips"]:
                        if "sound" in clip:
                                used.append(clip["sound"])
                        elif "silence" in clip:
                                try:
                                        used.append(f"Silence ({float(clip['silence']):.2f}s)")
                                except (TypeError, ValueError):
                                        used.append("Silence")
                return "Replaced with:\n" + "\n".join(used)

        def _set_group_header(self, record):
                arrow = "\u25BC" if record["header"].isChecked() else "\u25B6"
                total = len(record["filenames"])
                modified = sum(1 for f in record["filenames"]
                               if os.path.isfile(os.path.join(self._modified_dir, f)))
                record["header"].setText(f"{arrow} {record['name']} - {modified}/{total}")

        def _update_group_counts(self):
                for record in getattr(self, "_groups", []):
                        self._set_group_header(record)

        def _update_count_label(self):
                if not hasattr(self, "count_label"):
                        return
                total = len(self._row_meta)
                modified = sum(1 for meta in self._row_meta.values() if os.path.isfile(meta["mod_path"]))
                self.count_label.setText(f"{modified}/{total} replaced")

        def select_sound(self, filename, autoplay=None):
                """Make ``filename`` the sound the player works on.  It plays at once
                when ``autoplay`` says so (by default: when the setting does)."""
                if filename not in self._row_meta:
                        return
                self.selected_filename = filename
                meta = self._row_meta[filename]
                has_mod = os.path.isfile(meta["mod_path"])

                buttons = self._row_buttons.get(filename, [])
                if buttons and not any(b.isChecked() for b in buttons):
                        buttons[0].setChecked(True)

                # Start on Modified when a replacement exists and the setting asks
                # for it, else on Original.
                self._set_player_enabled(True)
                self.radio_original.blockSignals(True)
                self.radio_modified.blockSignals(True)
                self.radio_modified.setEnabled(has_mod)
                if has_mod and self.settings["start_on_modified"]:
                        self.radio_modified.setChecked(True)
                        self._source = "modified"
                else:
                        self.radio_original.setChecked(True)
                        self._source = "original"
                self.radio_original.blockSignals(False)
                self.radio_modified.blockSignals(False)

                self._load_media(autoplay=self.settings["auto_play_on_click"] if autoplay is None else autoplay)

        def _set_source(self, source):
                # Only switches which version will play; it does not auto-play.
                self._source = source
                if self.selected_filename:
                        self._load_media(autoplay=False)

        def _load_media(self, autoplay=False):
                if not self.selected_filename:
                        return
                meta = self._row_meta[self.selected_filename]
                if self._bank_target:
                        # Modified is the sound-bank sound being tried out, Original the
                        # sound it would replace.
                        path = self._bank_selected if self._source == "modified" else self._original_wav(meta["keys"])
                        for widget in (self.btn_play_pause, self.seek_slider):
                                widget.setEnabled(bool(path))
                elif self._source == "modified" and os.path.isfile(meta["mod_path"]):
                        path = meta["mod_path"]
                else:
                        path = self._original_wav(meta["keys"])
                self.media_player.stop()
                self.media_player.setSource(QUrl.fromLocalFile(os.path.abspath(path)) if path else QUrl())
                self._update_time_label()
                if autoplay and path:
                        self.media_player.play()

        def _original_wav(self, keys):
                """The WAV of a sound as the game has it, from the Indexes or Demo folder.
                One that is missing there is extracted from the game files again first."""
                version = self._project_version()
                path, found = wp.original_wav_path(self.working_directory, version, keys)
                if not found:
                        QApplication.setOverrideCursor(Qt.WaitCursor)
                        try:
                                path = wp.extract_original_wav(self.working_directory, version, keys)
                        finally:
                                QApplication.restoreOverrideCursor()
                return path

        @staticmethod
        def _format_time(ms):
                if ms < 0:
                        ms = 0
                return f"{ms / 1000:.2f}s"

        def _update_time_label(self):
                cur = self.media_player.position()
                dur = self.media_player.duration()
                self.time_label.setText(f"{self._format_time(cur)} / {self._format_time(dur)}")

        def _on_position_changed(self, position):
                if not self.seek_slider.isSliderDown():
                        self.seek_slider.setValue(position)
                self._update_time_label()

        def _on_duration_changed(self, duration):
                self.seek_slider.setRange(0, duration)
                self._update_time_label()

        # ---- Sound bank: sounds to listen to before replacing with one ---------- #

        def _show_sound_bank(self, target):
                """Show the sound bank in place of the project's sounds, to replace the
                project sound ``target``; or the project's sounds again (``None``)."""
                shown = target is not None
                self._bank_target = target
                self._bank_selected = None
                self._bank_marked.clear()
                self._bank_anchor = None
                self.count_label.setVisible(not shown)
                self.ui.sound_effects_edit.setVisible(not shown)
                self.sound_bank_bar.setVisible(shown)
                self.sound_bank_list.setVisible(shown)
                self._bank_clips = []
                self._bank_effects = None
                self.panel_test.setText("Back" if shown else "Replace")
                self._show_panel_buttons(shown)
                for name, bank_key in SOUND_BANK_HOVER_KEYS.items():
                        getattr(self, name).setProperty(HOVER_KEY, bank_key if shown else name)

        def _toggle_sound_bank(self):
                if self._bank_target:
                        self._leave_sound_bank()
                elif self.selected_filename:
                        self._enter_sound_bank()

        def _enter_sound_bank(self):
                """Try out replacements for the selected sound: the list shows the sounds
                of the project's sound bank, Modified plays the one picked there and
                Original still plays the sound to replace."""
                target = self.selected_filename
                self._show_sound_bank(target)
                self._restore_bank_clips(target)
                self._populate_sound_bank()
                # Whatever "Start on Modified" says: the sounds listened to here are the new ones.
                self._set_bank_source("modified")
                self._load_media(autoplay=False)

        def _restore_bank_clips(self, target):
                """A project sound that was made here before is gone on with: the clips it
                was made of are added again, trimmed and with the effects as they were."""
                if not os.path.isfile(self._row_meta[target]["mod_path"]):
                        return
                records, effects = wp.sound_bank_recipe(self._project_dir(), target)
                for record in records:
                        try:
                                clip = Clip.from_record(record)
                        except (KeyError, TypeError, ValueError):
                                continue
                        # A sound that has left the sound bank since is left out.
                        if not clip.is_sound or os.path.isfile(clip.path):
                                self._bank_clips.append(clip)
                if self._bank_clips and effects:
                        self._bank_effects = Effects.from_record(effects)
                        # Made while one slider faded every clip into the next: a fade between each two.
                        seconds = Effects.fade_seconds_of(effects)
                        if seconds > 0:
                                clips, self._bank_clips = self._bank_clips, []
                                for clip in clips:
                                        if self._bank_clips:
                                                self._bank_clips.append(Clip.of_fade(seconds / 2, seconds / 2))
                                        self._bank_clips.append(clip)

        def _leave_sound_bank(self):
                """Back to the project's sounds, on the sound that was being replaced."""
                target = self._bank_target
                if not target:
                        return
                self._show_sound_bank(None)
                self.select_sound(target, autoplay=False)

        def _set_bank_source(self, source):
                with QSignalBlocker(self.radio_original), QSignalBlocker(self.radio_modified):
                        self.radio_modified.setEnabled(True)
                        (self.radio_modified if source == "modified" else self.radio_original).setChecked(True)
                self._source = source

        def _populate_sound_bank(self):
                """List the project's sound bank: its dropdowns (the subfolders of its
                folder) and then the sounds outside them, each sound by its file name."""
                container = SoundBankArea(self)
                layout = QVBoxLayout(container)
                layout.setContentsMargins(4, 4, 4, 4)
                layout.setSpacing(1)
                picked = QButtonGroup(container)
                picked.setExclusive(True)
                self._bank_rows = []
                self._bank_group_clips = []
                users = wp.sound_bank_users(self._project_dir())

                def sound_row(path):
                        used_by = users.get(os.path.normcase(path), [])
                        row = SoundBankRow(path, self, len(used_by))
                        if path in self._bank_marked:
                                row.set_marked(True)
                        if used_by:
                                # Named as in the project's list.
                                names = [self._row_buttons[filename][0].text() if filename in self._row_buttons else filename
                                         for filename in used_by]
                                row.setToolTip("Replaces:\n" + "\n".join(names))
                        self.hook_hover(row, "sound_bank_row_button")
                        row.setChecked(path == self._bank_selected)
                        row.clicked.connect(lambda _=False, chosen=path: self._select_bank_sound(chosen))
                        picked.addButton(row)
                        self._bank_rows.append(row)
                        return row

                sounds, groups = wp.sound_bank_contents(self._project_dir())
                for name, files in groups:
                        self._add_sound_bank_dropdown(container, name, [sound_row(path) for path in files])
                for path in sounds:
                        layout.addWidget(sound_row(path))
                if not sounds and not groups:
                        empty = QLabel("The Sound Bank is empty.\nAdd sound effects to it to listen to them here.")
                        empty.setAlignment(Qt.AlignCenter)
                        empty.setWordWrap(True)
                        layout.addWidget(empty)
                layout.addStretch(1)
                self._bank_marked &= {row.path for row in self._bank_rows}
                self._refresh_bank_clips()

                # The list stays where it was scrolled to.
                bar = self.sound_bank_list.verticalScrollBar()
                scrolled = bar.value()
                self.sound_bank_list.setWidget(container)       # the list shown before is deleted
                QTimer.singleShot(0, lambda: bar.setValue(scrolled))

        def _add_sound_bank_dropdown(self, container, name, rows):
                """One dropdown of the sound bank: its header, the button to delete it
                and the sounds in it."""
                expanded = self._bank_expanded.setdefault(name, self.settings["start_expanded"])
                header = QPushButton()
                self.hook_hover(header, "sound_bank_group_header")
                header.setCheckable(True)
                header.setChecked(expanded)
                header.setStyleSheet(SOUND_BANK_HEADER_STYLE % "#2a2a2a")
                # On its right, as on a row: how many of its sounds are clips ("2 Clips").
                clips_label = QLabel(header)
                clips_label.setAttribute(Qt.WA_TransparentForMouseEvents)       # clicks are the header's
                font = clips_label.font()
                font.setBold(True)
                clips_label.setFont(font)
                clips_label.hide()
                on_header = QHBoxLayout(header)
                on_header.setContentsMargins(6, 0, 8, 0)
                on_header.addStretch(1)
                on_header.addWidget(clips_label)
                self._bank_group_clips.append((rows, clips_label))
                delete_button = QPushButton("Delete")
                self.hook_hover(delete_button, "sound_bank_group_delete")
                delete_button.clicked.connect(lambda: self._delete_sound_bank_group(name))
                top = QHBoxLayout()
                top.setSpacing(2)
                top.addWidget(header, 1)
                top.addWidget(delete_button)

                # One widget for the whole dropdown: sounds dropped anywhere on it go into
                # it.  It and the sounds in it belong to the list from the start: shown
                # without a parent, they would open as windows of their own for a moment.
                section = QWidget(container)
                box = QWidget(section)
                vbox = QVBoxLayout(box)
                vbox.setContentsMargins(14, 0, 0, 4)
                vbox.setSpacing(1)
                for row in rows:
                        vbox.addWidget(row)
                if not rows:
                        hint = QLabel("Drag sound effects here.")
                        hint.setEnabled(False)
                        vbox.addWidget(hint)

                def show(opened):
                        self._bank_expanded[name] = opened
                        box.setVisible(opened)
                        arrow = "\u25BC" if opened else "\u25B6"
                        header.setText(f"{arrow} {name} - {len(rows)}")
                header.toggled.connect(show)
                show(expanded)

                section_layout = QVBoxLayout(section)
                section_layout.setContentsMargins(0, 0, 0, 0)
                section_layout.setSpacing(1)
                section_layout.addLayout(top)
                section_layout.addWidget(box)
                container.layout().addWidget(section)
                container.dropdowns.append((name, section, header))

        def _add_sound_bank_group(self):
                name, ok = QInputDialog.getText(self, "Add Dropdown", "Enter a name for the dropdown:")
                name = name.strip()
                if not ok or not name:
                        return
                if not is_valid_filename(name):
                        QMessageBox.critical(self, "Invalid Name",
                                "Dropdown name may only contain letters, numbers, spaces, underscores (_), and dashes (-).")
                        return
                try:
                        created = wp.create_sound_bank_group(self._project_dir(), name)
                except OSError as error:
                        QMessageBox.critical(self, "Error", f"Failed to add the dropdown:\n{error}")
                        return
                if not created:
                        QMessageBox.warning(self, "Name In Use", "The Sound Bank already has a dropdown with that name.")
                        return
                self._bank_expanded[name] = True
                self._populate_sound_bank()

        def _rearrange_sound_bank(self, change):
                """Run ``change()``, which moves files of the sound bank and returns
                ``{where a sound was: where it is now}``, and list the sound bank again.
                The sound that is picked stays picked wherever it went."""
                picked = self._bank_selected
                # Let go of the sound files so that they can move; the player closes
                # a file it was still opening only once it gets to run.
                self.media_player.stop()
                self.media_player.setSource(QUrl())
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
                try:
                        moved = change()
                except OSError as error:
                        QMessageBox.critical(self, "Error", f"Failed to change the Sound Bank:\n{error}")
                        moved = {}
                if picked:
                        picked = moved.get(picked, picked)
                        self._bank_selected = picked if os.path.isfile(picked) else None
                # The clips are still the same sounds, wherever they went.
                for clip in self._bank_clips:
                        clip.path = moved.get(clip.path, clip.path)
                self._bank_clips = [clip for clip in self._bank_clips if not clip.is_sound or os.path.isfile(clip.path)]
                self._load_media(autoplay=False)
                self._bank_marked.clear()
                self._populate_sound_bank()

        def _delete_sound_bank_group(self, name):
                """Delete a dropdown of the sound bank.  Its sounds are not lost: they
                move out of it, to the sounds outside the dropdowns."""
                def delete():
                        moved = wp.delete_sound_bank_group(self._project_dir(), name)
                        self._bank_expanded.pop(name, None)
                        return moved
                self._rearrange_sound_bank(delete)

        def _move_bank_sounds(self, paths, group):
                """Move sounds of the sound bank into its dropdown ``group``, or out of
                the dropdowns (``None``)."""
                errors = []

                def move():
                        moved, failed = wp.move_sound_bank_sounds(self._project_dir(), paths, group)
                        errors.extend(failed)
                        return moved
                self._rearrange_sound_bank(move)
                if errors:
                        shown = "\n".join(errors[:10]) + (f"\n... and {len(errors) - 10} more" if len(errors) > 10 else "")
                        QMessageBox.warning(self, "Not Moved", "These could not be moved:\n\n" + shown)

        def _mark_bank_row(self, row, extend):
                """Ctrl-click: mark or unmark a sound.  Shift-click (``extend``): mark
                every sound from the last one clicked to this one."""
                shown = [other.path for other in self._bank_rows if other.isVisibleTo(self.sound_bank_list)]
                if extend and self._bank_anchor in shown and row.path in shown:
                        first, last = sorted((shown.index(self._bank_anchor), shown.index(row.path)))
                        self._bank_marked.update(shown[first:last + 1])
                else:
                        self._bank_marked ^= {row.path}
                        self._bank_anchor = row.path
                for other in self._bank_rows:
                        other.set_marked(other.path in self._bank_marked)

        def _drag_bank_rows(self, row):
                """Drag ``row``, along with the other marked sounds when it is one of them."""
                marked = [other.path for other in self._bank_rows if other.path in self._bank_marked]
                paths = marked if row.path in self._bank_marked else [row.path]
                data = QMimeData()
                data.setData(SOUND_BANK_MIME, "\n".join(paths).encode("utf-8"))
                drag = QDrag(row)
                drag.setMimeData(data)
                drag.setPixmap(row.grab())
                self._bank_drop = None
                drag.exec(Qt.MoveAction)
                if self._bank_drop:
                        # Once this mouse event is over: listing the sounds again
                        # deletes the row that is being dragged.
                        QTimer.singleShot(0, self._finish_bank_drop)

        def _finish_bank_drop(self):
                drop, self._bank_drop = self._bank_drop, None
                if drop and self._bank_target:
                        self._move_bank_sounds(*drop)

        def _select_bank_sound(self, path):
                self._bank_selected = path
                self._bank_anchor = path
                self._bank_marked.clear()
                for row in self._bank_rows:
                        row.set_marked(False)
                self._set_bank_source("modified")
                self._refresh_bank_clips()
                self._load_media(autoplay=self.settings["auto_play_on_click"])

        def _toggle_bank_clip(self):
                """Add Clip / Remove Clip: add the sound that is picked to the clips of
                the replacement, or take it out when it is one of them."""
                picked = self._bank_selected
                if not picked:
                        return
                kept = [clip for clip in self._bank_clips
                        if not clip.is_sound or os.path.normcase(clip.path) != os.path.normcase(picked)]
                if len(kept) == len(self._bank_clips):
                        kept.append(Clip(picked))
                self._bank_clips = kept
                self._refresh_bank_clips()

        def _refresh_bank_clips(self):
                """Show which sounds of the sound bank are clips, and what the buttons
                do with the sound that is picked."""
                if not self._bank_target:
                        return
                # Their place among the sounds that are clips.
                numbers = {os.path.normcase(clip.path): number
                           for number, clip in enumerate((clip for clip in self._bank_clips if clip.is_sound), 1)}
                for row in self._bank_rows:
                        row.set_clip(numbers.get(os.path.normcase(row.path), 0))
                # A closed dropdown still tells that clips are in it.
                for rows, label in self._bank_group_clips:
                        count = sum(1 for row in rows if os.path.normcase(row.path) in numbers)
                        label.setText(f"{count} Clip{'' if count == 1 else 's'}" if count else "")
                        label.setVisible(bool(count))
                picked = self._bank_selected
                self.panel_add_clip.setEnabled(bool(picked))
                self.panel_add_clip.setText(
                        "Remove Clip" if picked and os.path.normcase(picked) in numbers else "Add Clip")
                # Replace uses the clips, and adds the sound that is picked to them.
                self.panel_replace.setEnabled(bool(picked) or bool(self._bank_clips))

        def _add_to_sound_bank(self):
                paths, _ = QFileDialog.getOpenFileNames(
                        self, "Select sound effects to add to the Sound Bank", "", SOUND_FILE_FILTER)
                if not paths:
                        return
                _added, errors = wp.add_to_sound_bank(self._project_dir(), paths)
                self._populate_sound_bank()
                if errors:
                        shown = "\n".join(errors[:10]) + (f"\n... and {len(errors) - 10} more" if len(errors) > 10 else "")
                        QMessageBox.warning(self, "Not Added", "These could not be added to the Sound Bank:\n\n" + shown)

        def _refresh_row_icon(self, filename):
                if filename not in self._row_meta:
                        return
                has_mod = os.path.isfile(self._row_meta[filename]["mod_path"])
                for btn in self._row_buttons.get(filename, []):
                        btn.setIcon(self._status_icon(has_mod))

        def _read_sound(self, read):
                """Run ``read()``, which reads sound files, behind a wait cursor.  Returns
                what it returned, or ``None`` after telling why a file could not be read."""
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                        result, problem = read(), None
                except Exception as e:
                        result, problem = None, e
                finally:
                        QApplication.restoreOverrideCursor()
                if problem is not None:
                        QMessageBox.critical(self, "Unreadable Sound", f"Could not read that sound file:\n{problem}")
                return result

        def _trim_clips(self, clips, effects=None):
                """Let the user trim ``clips`` and put them together (see ``ClipsView``).
                Returns the view once the user is done with it, or ``None`` after taking
                out of ``clips`` one that cannot be read."""
                def read():
                        for clip in clips:
                                try:
                                        clip.load()
                                except Exception as e:
                                        clips.remove(clip)      # the others stay
                                        raise ValueError(f"{clip.name}: {e}")
                        return True

                # Any sound file works: it is converted to a 16-bit WAV here.
                if self._read_sound(read) is None:
                        return None
                self.media_player.pause()
                # The sound that is replaced, as the game has it, to listen to next to the replacement.
                meta = self._row_meta.get(self._bank_target or self.selected_filename)
                try:
                        original = self._original_wav(meta["keys"]) if meta else None
                except Exception as e:
                        print(f"[WARN] Could not get the original sound: {e}")
                        original = None
                view = ClipsView(clips, self, effects, self._trim_title(), original)
                try:
                        view.exec()
                finally:
                        view._let_go()              # the files it played are let go of, whatever happened
                        view.deleteLater()
                return view

        def _trim_title(self):
                """What a replacement is trimmed for, as the list names the sound."""
                rows = self._row_buttons.get(self.selected_filename)
                return f"Replacing {rows[0].text() if rows else self.selected_filename}"

        def show_trim_view(self, view):
                """Show ``view`` where the list of sounds and the player under it are;
                those are hidden until ``hide_trim_view``."""
                layout = self.ui.verticalLayout_2
                self._trim_view = view
                widgets = [layout.itemAt(index).widget() for index in range(layout.count())]
                self._trim_hidden = [widget for widget in widgets if widget is not None and not widget.isHidden()]
                self.setUpdatesEnabled(False)
                try:
                        for widget in self._trim_hidden:
                                widget.hide()
                        layout.addWidget(view, 1)
                        view.show()
                finally:
                        self.setUpdatesEnabled(True)
                view.setFocus()

        def hide_trim_view(self, view):
                """Take ``view`` away again: the list of sounds and the player are back."""
                if self._trim_view is not view:
                        return
                self._trim_view = None
                self.setUpdatesEnabled(False)
                try:
                        view.hide()
                        self.ui.verticalLayout_2.removeWidget(view)
                        for widget in self._trim_hidden:
                                widget.show()
                finally:
                        self.setUpdatesEnabled(True)
                self._trim_hidden = []

        def closeEvent(self, event):
                self.hover_timer.stop()
                # Closing the window while a replacement is trimmed cancels that.
                if self._trim_view is not None:
                        self._trim_view.reject()
                super().closeEvent(event)

        def _replace_selected(self):
                """Replace the sound the sound bank is shown for with the clips added
                there, the sound that is picked there among them, as the user trims them
                and puts them together."""
                filename = self._bank_target
                if not filename:
                        return
                meta = self._row_meta[filename]

                picked = self._bank_selected
                if picked and not any(os.path.normcase(clip.path) == os.path.normcase(picked)
                                      for clip in self._bank_clips if clip.is_sound):
                        self._bank_clips.append(Clip(picked))
                view = self._trim_clips(self._bank_clips, self._bank_effects) if self._bank_clips else None
                if view is None or view.result() != QDialog.Accepted or view.result_wav is None:
                        if view is not None:
                                # "Back" and "Add Clips" keep them, as they were left; a view that was given up does not.
                                self._bank_clips = view.clips() if view.keep_clips else []
                                self._bank_effects = view.effects() if view.keep_clips else None
                        self._refresh_bank_clips()
                        return
                wav_bytes = view.result_wav
                # How it was made, to go on from there another time and for the sound bank's counters.
                recipe = [clip.record() for clip in view.clips()], vars(view.effects())

                # The WAV is all a replacement is: it is encoded when patching, and
                # the patch rebuilds the WZSound to fit, so any size is allowed.
                project_dir = self._project_dir()
                modified_dir = os.path.join(project_dir, wp.MODIFIED_DIR)
                os.makedirs(modified_dir, exist_ok=True)
                # The player may have the old replacement open; release it before overwriting.
                self.media_player.stop()
                self.media_player.setSource(QUrl())
                try:
                        with open(meta["mod_path"], "wb") as f:
                                f.write(wav_bytes)
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to save replacement:\n{e}")
                        self._load_media(autoplay=False)
                        return

                try:
                        wp.set_sound_bank_use(project_dir, filename, *recipe)
                except OSError as e:
                        print(f"[WARN] Could not record the Sound Bank use: {e}")
                self._leave_sound_bank()        # replaced: back to the project's sounds
                self._refresh_row_icon(filename)
                self._update_count_label()
                self._update_group_counts()
                self.radio_modified.blockSignals(True)
                self.radio_modified.setEnabled(True)
                self.radio_modified.setChecked(True)
                self.radio_modified.blockSignals(False)
                self._source = "modified"
                self._load_media(autoplay=False)
                self.update_project_buttons_state()

        def setup_project(self):
                # Clear both lists
                self.ui.list_options.clear()
                self.ui.list_project.clear()

                # Paths
                instructions_path = os.path.join(self.working_directory, "Instructions")
                project_path = self._project_dir()
                instructions_yaml_path = os.path.join(project_path, "instructions.yaml")

                # Read selected instructions from project (ORDER MATTERS -> keep a list).
                selected_instructions = []
                if os.path.exists(instructions_yaml_path):
                        try:
                                with open(instructions_yaml_path, "r", encoding="utf-8") as f:
                                        selected_instructions = yaml.safe_load(f) or []
                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to load instructions.yaml:\n{e}")
                                return

                # Ordered, de-duplicated list of selected names.
                selected_order = []
                seen = set()
                for item in selected_instructions:
                        name = str(item).strip()
                        if name and name not in seen:
                                seen.add(name)
                                selected_order.append(name)

                # All instruction files
                if not os.path.exists(instructions_path):
                        QMessageBox.warning(self, "Missing Folder", "Instructions folder not found.")
                        return

                yaml_files = [f for f in os.listdir(instructions_path) if f.endswith(".yaml")]

                # Build set of valid instruction names (formatted)
                valid_set = {
                        os.path.splitext(f)[0].replace("_", " ").title()
                        for f in yaml_files
                }

                # Keep only valid entries, preserving the saved order.
                filtered_instructions = [name for name in selected_order if name in valid_set]

                # Rewrite instructions.yaml if it changed (keep the order).
                if filtered_instructions != selected_order:
                        try:
                                with open(instructions_yaml_path, "w", encoding="utf-8") as f:
                                        yaml.safe_dump(filtered_instructions, f, sort_keys=False, allow_unicode=True)
                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to update instructions.yaml:\n{e}")
                                return

                if not yaml_files:
                        QMessageBox.information(self, "No Files", "No YAML files found in Instructions.")
                        return

                selected_set = set(filtered_instructions)

                # Project list: in the saved order.
                for name in filtered_instructions:
                        self.ui.list_project.addItem(name)

                # Options list: the remaining instruction files, in folder order.
                for file in yaml_files:
                        formatted_name = os.path.splitext(file)[0].replace("_", " ").title()
                        if formatted_name not in selected_set:
                                self.ui.list_options.addItem(formatted_name)


        def _has_wzsound(self, version):
                return os.path.exists(wp.wzsound_source_path(self.working_directory, version))

        def update_project_buttons_state(self):
                has_sd, has_hd = self._has_wzsound("SD"), self._has_wzsound("HD")

                # Projects need at least one uploaded WZSound, and so do the sounds to extract.
                for button in (self.ui.button_create_project, self.ui.button_load_project, self.ui.button_convert_project,
                               self.ui.button_extract_instructions):
                        button.setEnabled(has_sd or has_hd)

                has_replacements = sd_patched = hd_patched = False
                if self.project_name:
                        project_dir = self._project_dir()
                        manifest = wd.load_manifest(project_dir)
                        has_replacements = bool(manifest) and bool(wp.replaced_sounds(project_dir, manifest))
                        sd_patched = os.path.exists(os.path.join(self._patched_folder("SD"), "WZSound.brsar"))
                        hd_patched = os.path.exists(os.path.join(self._patched_folder("HD"), "WZSound.brsar"))

                self.ui.button_move.setEnabled(bool(self.project_name))
                self.ui.patch_sd.setEnabled(has_replacements and has_sd)
                self.ui.patch_hd.setEnabled(has_replacements and has_hd)
                self.ui.load_sd.setEnabled(sd_patched)
                self.ui.load_hd.setEnabled(hd_patched)

if __name__ == "__main__":
        app = QApplication(sys.argv)

        # Get the parent directory of the current script file
        test_working_directory = os.path.abspath(os.path.join(os.path.dirname(__file__), "Test"))

        # Pass it into your main window
        widget = WZSPI_MainWindow(test_working_directory)
        widget.show()

        sys.exit(app.exec())
