# This Python file uses the following encoding: utf-8
import sys
import os
import io
import json
import wave
import array
import wzsound_data as wd
import wav_project as wp
import rwav_converter
import winsound
import re
import struct
import tempfile
import hashlib
import yaml
import shutil
import subprocess
import ctypes

from PySide6.QtWidgets import QDialog, QFileDialog, QApplication, QMainWindow, QMessageBox, QInputDialog, QPushButton, QVBoxLayout, QHBoxLayout, QWidget, QLineEdit, QLabel, QListWidget, QTextEdit, QComboBox, QSlider, QRadioButton, QButtonGroup, QFrame, QAbstractItemView, QCheckBox
from PySide6.QtGui import QSyntaxHighlighter, QTextCharFormat, QColor, QCursor, QIcon, QPixmap, QPainter, QPalette, QPolygonF
from PySide6.QtCore import QTimer, QStringListModel, Signal, QEvent, Qt, QUrl, QPointF, QRectF, QEventLoop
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
                raise ImportError("Could not import Ui_WZSPI_MainWindow from ui_form or GUI.ui_form") from e

# Try importing ui_missing_brsar_dialog from current directory or GUI folder
try:
        from ui_missing_brsar_dialog import Ui_Dialog
except ImportError:
        try:
                from GUI.ui_missing_brsar_dialog import Ui_Dialog
        except ImportError as e:
                raise ImportError("Could not import Ui_Dialog from ui_missing_brsar_dialog or GUI.ui_missing_brsar_dialog") from e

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

try:
        from rwav_extract import setup_extraction, setup_extraction_converted, setup_extraction_HD
except ImportError as e:
        print("failed to import rwav_extract")
        pass

try:
        from rwar_extract import extract_rwar_files, remove_duplicate_files
except ImportError as e:
        print("failed to import rwar_extract")
        pass

try:
        from extract_brwsd import extract_rwavs
except ImportError as e:
        print("failed to import extract_brwsd")
        pass

try:
        from patch_wzsound import apply_wzsound_patch
except ImportError as e:
        print("failed to import patch_wzsound")
        pass

# Import version information
try:
    from version import VERSION, COMMIT_ID
except ImportError:
    VERSION, COMMIT_ID = "v0.0.0", "badcafe"

def get_file_hash(file_path, hash_type='sha256'):
        hasher = hashlib.new(hash_type)
        with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                        hasher.update(chunk)
        return hasher.hexdigest()

EXPECTED_SD_HASH = "917b19ae47307be10ecb894fdc77b5e03aeae390748449cee5663099b34034d1"
EXPECTED_HD_HASH = "6e4b9ad376df1d815326aa4e3d44de47872e3ebac57aee95cf28956a8a1ae960"

# Widget property naming the widget's entry in hover_text.py.
HOVER_KEY = "hover_key"

# Settings stored in ProgramData/settings.json.
SETTINGS_DEFAULTS = {
        "hide_descriptions": False,
        "reduce_hd_output": False,
        "auto_play_on_click": False,
        "start_on_modified": True,
}

ALLOW_CUTSCENES = True
IS_PROJECT_LOADED = False
IS_CUTSCENE_FOLDER_CREATED = False
IS_HD_CUTSCENE_FOLDER_CREATED = False

def is_valid_filename(name):
        # Only allow letters, numbers, spaces, underscores, and dashes
        return bool(re.fullmatch(r'[A-Za-z0-9 _-]+', name))


def extract_differences_and_create_instruction(
    modified_folder, original_folder, output_directory, instruction_filename
):
        def read_rwav_values(file_path):
                with open(file_path, "rb") as f:
                        data = f.read()

                index = 0
                values = []

                while index < len(data):
                        index = data.find(b"RWAV", index)
                        if index == -1 or index + 12 > len(data):
                                break

                        # Read the 4 bytes at offset 0x8 from RWAV
                        value = data[index + 8:index + 12]
                        values.append(value)

                        # Skip this RWAV chunk (move forward by 12 at least)
                        index += 12

                return values

        def compare_rwav_values(modified_path, original_path):
                modified_values = read_rwav_values(modified_path)
                original_values = read_rwav_values(original_path)

                diffs = []
                for i, (m, o) in enumerate(zip(modified_values, original_values)):
                        if m != o:
                                diffs.append(i)

                return diffs

        instruction_data = {}

        for file_name in os.listdir(modified_folder):
                if not file_name.endswith(".brwsd"):
                        continue

                original_path = os.path.join(original_folder, file_name)
                modified_path = os.path.join(modified_folder, file_name)

                if not os.path.exists(original_path):
                        continue

                with open(original_path, "rb") as f1, open(modified_path, "rb") as f2:
                        if f1.read() == f2.read():
                                continue

                diff_indices = compare_rwav_values(modified_path, original_path)
                if not diff_indices:
                        continue

                # Format RWAV index ranges
                grouped = []
                start = prev = diff_indices[0]

                for idx in diff_indices[1:]:
                        if idx == prev + 1:
                                prev = idx
                        else:
                                if start == prev:
                                        grouped.append(start)
                                else:
                                        grouped.append(f"{start} - {prev}")
                                start = prev = idx

                if start == prev:
                        grouped.append(start)
                else:
                        grouped.append(f"{start} - {prev}")

                # Extract Index number like Index_025 from Index_025_621.brwsd
                base_name = os.path.splitext(file_name)[0]
                parts = base_name.split("_")
                if len(parts) >= 2:
                        key = f"{parts[0]}_{parts[1]}"
                        if key not in instruction_data:
                                instruction_data[key] = []
                        instruction_data[key].extend(grouped)

        # Write YAML output with clean formatting (no quotes on integers)
        os.makedirs(output_directory, exist_ok=True)
        output_path = os.path.join(output_directory, instruction_filename)

        with open(output_path, "w") as f:
                yaml.dump(
                        instruction_data,
                        f,
                        sort_keys=True,
                        default_flow_style=False,
                        allow_unicode=True,
                )

        return output_path

def format_name(name: str) -> str:
        parts = name.replace(" ", "_").split("_")
        formatted_parts = [part.capitalize() for part in parts if part]
        return "_".join(formatted_parts)

class ProgressDialog(QDialog):
        cancelled = Signal()  # Custom signal emitted if the window is closed by user

        def __init__(self, parent=None, generated_text_message: str = ""):
                super().__init__(parent)
                self.ui = Ui_Dialog_Progress()
                self.ui.setupUi(self)

                # Set message
                if hasattr(self.ui, "generated_text"):
                        self.ui.generated_text.setText(generated_text_message)

                # Apply custom style to progress bar
                if hasattr(self.ui, "progressBar"):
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

        def closeEvent(self, event):
                self.cancelled.emit()
                event.accept()

class MissingBrsarDialog(QDialog):
        def __init__(self, program_data_dir, parent=None):
                super().__init__(parent)
                self.ui = Ui_Dialog()
                self.ui.setupUi(self)

                self.program_data_dir = program_data_dir
                self.wzsound_path = os.path.join(self.program_data_dir, 'WZSound.brsar')

                self.ui.button_error.clicked.connect(self.browse_file)

        def browse_file(self):
                file_path, _ = QFileDialog.getOpenFileName(self, "Select SD WZSound.brsar", "", "BRSAR Files (*.brsar)")
                if file_path:
                        file_hash = get_file_hash(file_path)
                        print(f"File hash: {file_hash}")

                        #if file_hash != EXPECTED_SD_HASH:
                        #        QMessageBox.critical(self, "Invalid File", "The selected file does not match the expected SD WZSound.brsar. Make sure you submit an UNMODIFIED SD WZSound.brsar")
                        #        return


                        try:
                                if not os.path.exists(self.program_data_dir):
                                        os.makedirs(self.program_data_dir)

                                copy_dialog = ProgressDialog(
                                        self,
                                        generated_text_message="Copying SD WZSound.brsar to Program Data Folder..."
                                )
                                copy_dialog.setWindowTitle("Copying File")
                                copy_dialog.ui.progressBar.setMaximum(0)
                                copy_dialog.ui.progressBar.setValue(0)
                                copy_dialog.show()
                                QApplication.processEvents()

                                shutil.copy(file_path, self.wzsound_path)

                                copy_dialog.close()
                                print(f"Copied WZSound.brsar to: {self.wzsound_path}")

                                progress_dialog = ProgressDialog(
                                        self,
                                        generated_text_message="Extracting RWAR files from WZSound SD..."
                                )
                                cancel_flag = {'cancelled': False}
                                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))

                                progress_dialog.setWindowTitle("Extracting RWAR")
                                progress_dialog.show()
                                QApplication.processEvents()

                                working_directory = os.path.dirname(sys.executable)
                                extract_rwar_files(
                                        self.wzsound_path,
                                        working_directory,
                                        target_folder="IndexesSD",
                                        progress_ui=progress_dialog.ui,
                                        cancel_flag=cancel_flag
                                )

                                progress_dialog.close()
                                self.accept()

                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to copy or extract file:\n{e}")



class MissingBrsarHDDialog(QDialog):
        def __init__(self, program_data_dir, parent=None):
                super().__init__(parent)
                self.ui = Ui_Dialog()
                self.ui.setupUi(self)

                self.program_data_dir = os.path.join(program_data_dir, 'ProgramData')
                self.hd_wzsound_path = os.path.join(self.program_data_dir, 'WZSoundHD.brsar')

                self.ui.button_error.setText("Browse HD File")
                self.ui.label_error.setText("Please select the HD version of WZSound.brsar")

                self.ui.button_error.clicked.connect(self.browse_file)

        def browse_file(self):
                file_path, _ = QFileDialog.getOpenFileName(self, "Select HD WZSound.brsar", "", "BRSAR Files (*.brsar)")
                if file_path:
                        file_hash = get_file_hash(file_path)
                        print(f"File hash: {file_hash}")

                        #if file_hash != EXPECTED_HD_HASH:
                        #        QMessageBox.critical(self, "Invalid File", "The selected file does not match the expected HD WZSound.brsar. Make sure you submit an UNMODIFIED HD WZSound.brsar")
                        #        self.reject()
                        #        return

                        try:
                                if not os.path.exists(self.program_data_dir):
                                        os.makedirs(self.program_data_dir)

                                copy_dialog = ProgressDialog(
                                        self,
                                        generated_text_message="Copying HD WZSound.brsar to Program Data Folder..."
                                )
                                copy_dialog.setWindowTitle("Copying File")
                                copy_dialog.ui.progressBar.setMaximum(0)
                                copy_dialog.ui.progressBar.setValue(0)
                                copy_dialog.show()
                                QApplication.processEvents()

                                shutil.copy(file_path, self.hd_wzsound_path)

                                copy_dialog.close()
                                print(f"Copied HD WZSound.brsar to: {self.hd_wzsound_path}")

                                progress_dialog = ProgressDialog(
                                        self,
                                        generated_text_message="Extracting RWAR files from WZSound HD..."
                                )
                                cancel_flag = {'cancelled': False}
                                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))

                                progress_dialog.setWindowTitle("Extracting RWAR (HD)")
                                progress_dialog.show()
                                QApplication.processEvents()

                                working_directory = os.path.dirname(sys.executable)
                                extract_rwar_files(
                                        self.hd_wzsound_path,
                                        working_directory,
                                        target_folder="IndexesHD",
                                        progress_ui=progress_dialog.ui,
                                        cancel_flag=cancel_flag
                                )

                                progress_dialog.close()
                                self.accept()

                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to copy or extract file:\n{e}")



class SuccessDialog(QDialog):
        def __init__(self, file_path, project_name, parent=None):
                super().__init__(parent)
                self.ui = Ui_Dialog_Success()
                self.ui.setupUi(self)

                # Connect buttons
                self.ui.pushButton.clicked.connect(self.close)
                self.ui.pushButton_2.clicked.connect(self.open_folder)

                hook_hover = getattr(parent, "hook_hover", None)
                if hook_hover:
                        hook_hover(self.ui.pushButton, "success_close_button")
                        hook_hover(self.ui.pushButton_2, "success_open_project_button")

                self.success_path = os.path.join(file_path, "Projects", project_name)


        def open_folder(self):
                if os.path.exists(self.success_path):
                        subprocess.Popen(f'explorer "{self.success_path}"')  # Windows
                else:
                        QMessageBox.warning(self, "Folder Not Found", f"The path does not exist:\n{self.release_path}")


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


class CropBar(QWidget):
        """Visual bar: the full sound with the selected (kept) region overlaid.

        The purple region can be dragged left/right to move the selection start.
        """

        startChanged = Signal(int)

        def __init__(self, total_samples, parent=None):
                super().__init__(parent)
                self.total = max(1, total_samples)
                self.start = 0
                self.length = self.total
                self._dragging = False
                self._drag_dx = 0
                self.setMinimumHeight(44)
                self.setCursor(Qt.OpenHandCursor)

        def set_selection(self, start, length):
                self.start = start
                self.length = length
                self.update()

        def _selection_pixels(self):
                w = self.width()
                x0 = int(self.start / self.total * w)
                x1 = int((self.start + self.length) / self.total * w)
                return x0, max(2, x1 - x0)

        def paintEvent(self, event):
                painter = QPainter(self)
                w = self.width()
                h = self.height()
                painter.fillRect(0, 0, w, h, QColor(45, 45, 45))
                # Full sound (gray) bar.
                painter.fillRect(0, h // 2 - 9, w, 18, QColor(95, 95, 95))
                # Selected region (purple) overlay.
                x0, wsel = self._selection_pixels()
                painter.fillRect(x0, h // 2 - 13, wsel, 26, QColor(137, 80, 186))
                painter.end()

        def mousePressEvent(self, event):
                x0, wsel = self._selection_pixels()
                x = event.position().x()
                if x0 <= x <= x0 + wsel:
                        self._dragging = True
                        self._drag_dx = x - x0
                        self.setCursor(Qt.ClosedHandCursor)

        def mouseMoveEvent(self, event):
                if not self._dragging:
                        return
                w = max(1, self.width())
                new_x0 = event.position().x() - self._drag_dx
                new_start = int(round(new_x0 / w * self.total))
                new_start = max(0, min(new_start, self.total - self.length))
                if new_start != self.start:
                        self.start = new_start
                        self.update()
                        self.startChanged.emit(new_start)

        def mouseReleaseEvent(self, event):
                self._dragging = False
                self.setCursor(Qt.OpenHandCursor)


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


class CropDialog(QDialog):
        """Pick which part of a replacement sound to use.

        The bar shows the whole sound with the selected part over it.  The whole
        sound is selected to begin with; ``result_wav`` holds the chosen audio
        once the dialog is accepted.
        """

        def __init__(self, wav_bytes, sample_rate, total_samples, parent=None):
                super().__init__(parent)
                self.setWindowTitle("Trim Replacement Sound")
                self.resize(460, 220)
                self.wav_bytes = wav_bytes
                self.sample_rate = max(1, sample_rate)
                self.total = max(1, total_samples)
                self._start = 0
                self.result_wav = None
                self._temp = None
                self._preview_stale = True

                self.audio_output = QAudioOutput()
                self.player = QMediaPlayer()
                self.player.setAudioOutput(self.audio_output)

                layout = QVBoxLayout(self)
                info = QLabel(
                        f"This sound is {self.total / self.sample_rate:.2f}s long. To use only part of it, "
                        "shrink Length and drag the purple region along the bar. "
                        "Play to hear the selection."
                )
                info.setWordWrap(True)
                layout.addWidget(info)

                self.bar = CropBar(self.total)
                self.bar.startChanged.connect(self._on_bar_start)
                layout.addWidget(self.bar)

                len_row = QHBoxLayout()
                len_row.addWidget(QLabel("Length:"))
                self.len_slider = QSlider(Qt.Horizontal)
                self.len_slider.setRange(1, self.total)
                self.len_slider.setValue(self.total)
                self.len_label = QLabel()
                len_row.addWidget(self.len_slider, 1)
                len_row.addWidget(self.len_label)
                layout.addLayout(len_row)

                # Player row (same controls as the main player's bottom row).
                player_row = QHBoxLayout()
                self.play_btn = QPushButton()
                self.play_btn.setFixedWidth(32)
                self.play_btn.setToolTip("Play")
                self._play_icon = playback_icon(self.play_btn, playing=False)
                self._pause_icon = playback_icon(self.play_btn, playing=True)
                self.play_btn.setIcon(self._play_icon)
                self.seek_slider = QSlider(Qt.Horizontal)
                self.seek_slider.setRange(0, 0)
                self.time_label = QLabel("0.00s / 0.00s")
                player_row.addWidget(self.play_btn)
                player_row.addWidget(self.seek_slider, 1)
                player_row.addWidget(self.time_label)
                layout.addLayout(player_row)

                action_row = QHBoxLayout()
                use_btn = QPushButton("Use Selection")
                use_btn.setDefault(True)
                cancel_btn = QPushButton("Cancel")
                action_row.addStretch(1)
                action_row.addWidget(cancel_btn)
                action_row.addWidget(use_btn)
                layout.addLayout(action_row)

                hook_hover = getattr(parent, "hook_hover", None)
                if hook_hover:
                        hook_hover(self.bar, "trim_bar")
                        hook_hover(self.len_slider, "trim_length_slider")
                        hook_hover(self.play_btn, "trim_play_pause")
                        hook_hover(self.seek_slider, "trim_seek_slider")
                        hook_hover(cancel_btn, "trim_cancel_button")
                        hook_hover(use_btn, "trim_use_button")

                self.len_slider.valueChanged.connect(self._update)
                self.play_btn.clicked.connect(self._toggle_playback)
                self.seek_slider.sliderMoved.connect(self.player.setPosition)
                self.player.positionChanged.connect(self._on_crop_position)
                self.player.durationChanged.connect(self._on_crop_duration)
                self.player.playbackStateChanged.connect(self._on_playback_state_changed)
                use_btn.clicked.connect(self._use_selection)
                cancel_btn.clicked.connect(self.reject)
                self._update()

        @staticmethod
        def _fmt(ms):
                if ms < 0:
                        ms = 0
                return f"{ms / 1000:.2f}s"

        def _selection(self):
                length = self.len_slider.value()
                start = self._start
                if start + length > self.total:
                        start = self.total - length
                return max(0, start), length

        def _selected_wav(self):
                start, length = self._selection()
                if start == 0 and length >= self.total:
                        return self.wav_bytes
                return rwav_converter.crop_wav_bytes(self.wav_bytes, start, length)

        def _on_bar_start(self, start):
                self._start = max(0, min(start, self.total - self.len_slider.value()))
                self._selection_changed()

        def _update(self):
                # Keep the start within range when the length changes.
                self._start = max(0, min(self._start, self.total - self.len_slider.value()))
                self._selection_changed()

        def _selection_changed(self):
                start, length = self._selection()
                self.bar.set_selection(start, length)
                self.len_label.setText(f"{length / self.sample_rate:.2f}s")
                # The selection changed: stop playback and show the new length.
                self.player.stop()
                self._preview_stale = True
                self.seek_slider.setValue(0)
                self.time_label.setText(f"0.00s / {length / self.sample_rate:.2f}s")

        def _toggle_playback(self):
                if self.player.playbackState() == QMediaPlayer.PlayingState:
                        self.player.pause()
                        return
                if self._preview_stale:
                        try:
                                selected = self._selected_wav()
                        except Exception:
                                return
                        self._cleanup_temp()
                        fd, self._temp = tempfile.mkstemp(suffix=".wav")
                        os.close(fd)
                        with open(self._temp, "wb") as f:
                                f.write(selected)
                        self.player.setSource(QUrl.fromLocalFile(self._temp))
                        self._preview_stale = False
                self.player.play()

        def _on_playback_state_changed(self, state):
                playing = state == QMediaPlayer.PlayingState
                self.play_btn.setIcon(self._pause_icon if playing else self._play_icon)
                self.play_btn.setToolTip("Pause" if playing else "Play")

        def _on_crop_position(self, position):
                if not self.seek_slider.isSliderDown():
                        self.seek_slider.setValue(position)
                self.time_label.setText(f"{self._fmt(position)} / {self._fmt(self.player.duration())}")

        def _on_crop_duration(self, duration):
                self.seek_slider.setRange(0, duration)
                self.time_label.setText(f"{self._fmt(self.player.position())} / {self._fmt(duration)}")

        def _use_selection(self):
                try:
                        self.result_wav = self._selected_wav()
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Could not trim the sound:\n{e}")
                        return
                self.accept()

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

        def done(self, result):
                self._cleanup_temp()
                super().done(result)


class YamlHighlighter(QSyntaxHighlighter):
        def __init__(self, parent):
                super().__init__(parent)

                # Key format (e.g., RWSD_4)
                self.key_format = QTextCharFormat()
                self.key_format.setForeground(QColor(100, 200, 255))

                # Symbol format (e.g., ":" and "-")
                self.symbol_format = QTextCharFormat()
                self.symbol_format.setForeground(QColor("white"))

                # Value format (e.g., numbers, ranges, or the word "All")
                self.value_format = QTextCharFormat()
                self.value_format.setForeground(QColor("orange"))

                # Comment format (e.g., # Comment)
                self.comment_format = QTextCharFormat()
                self.comment_format.setForeground(QColor(144, 238, 144))  # Light green

        def highlightBlock(self, text):
                # Highlight comments
                comment_match = re.search(r'#.*', text)
                if comment_match:
                        self.setFormat(comment_match.start(), len(text) - comment_match.start(), self.comment_format)
                        return

                # Highlight keys at the beginning of the line (before colon)
                for match in re.finditer(r'^\s*[\w\-]+(?=\s*:)', text):
                        self.setFormat(match.start(), match.end() - match.start(), self.key_format)

                # Highlight symbols (":" and "-")
                for match in re.finditer(r'[:\-]', text):
                        self.setFormat(match.start(), match.end() - match.start(), self.symbol_format)

                # Highlight numeric values, ranges, and the word "All"
                for match in re.finditer(r'\b(?:\d+(?:\s*-\s*\d+)?|All)\b', text):
                        self.setFormat(match.start(), match.end() - match.start(), self.value_format)

class WZSPI_MainWindow(QMainWindow):
        def __init__(self, working_directory, parent=None):
                super().__init__(parent)
                self.working_directory = working_directory  # Store for later use
                self.ui = Ui_WZSPI_MainWindow()
                self.ui.setupUi(self)
                self.hover_descriptions = get_hover_descriptions()
                self.settings = self._load_settings()

                # Setup font and appearance
                font = self.ui.text_yaml_edit.font()
                font.setFamily("Segoue monospace")
                self.ui.text_yaml_edit.setFont(font)
                self.ui.text_yaml_edit.setTabChangesFocus(False)

                self.ui.text_yaml_edit.setStyleSheet("""
                        QTextEdit {
                                background-color: #121212;
                                color: white;
                        }
                """)

                # Connect all buttons to functions
                self.ui.button_load_project.clicked.connect(self.load_project)
                self.ui.button_create_project.clicked.connect(self.create_project)
                self.ui.button_create_instructions.clicked.connect(self.create_instructions)
                self.ui.button_edit_instructions.clicked.connect(self.edit_instructions)
                self.ui.button_move.clicked.connect(self.move)
                self.ui.button_cancel_changes.clicked.connect(self.cancel_changes)
                self.ui.button_save_changes.clicked.connect(self.save_changes)
                self.ui.button_create_brwsd.clicked.connect(
                        lambda: self.create_brwsd(keep_dialog=True)
                )
                self.ui.button_upload_sd_cutscene.clicked.connect(lambda: self.upload_sd_wzsound())
                self.ui.button_upload_hd_cutscene.clicked.connect(lambda: self.upload_hd_wzsound())
                self.ui.button_upload_sd_cutscene_folder.clicked.connect(lambda: self.upload_cutscene_folder("SD"))
                self.ui.button_upload_hd_cutscene_folder.clicked.connect(lambda: self.upload_cutscene_folder("HD"))

                # Connect patch_sd to run_patch
                self.ui.patch_sd.clicked.connect(self.run_patch)
                self.ui.patch_hd.clicked.connect(self.handle_patch_hd_click)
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

                self.ui.load_sd.clicked.connect(self.open_modified_sd_wzsound)
                self.ui.load_hd.clicked.connect(self.open_modified_hd_wzsound)
                self.ui.button_load_brwsd_folder.clicked.connect(self.open_brwsd)
                self.ui.combo_allow_cutscene.currentIndexChanged.connect(
                        self.on_allow_cutscene_changed
                )



                # Set up the project name and disable buttons by default
                self.project_name = None
                self._build_player_panel()
                self.update_project_buttons_state()

                # Timer to update button state every second
                self.project_state_timer = QTimer(self)
                self.project_state_timer.timeout.connect(self.update_project_buttons_state)
                self.project_state_timer.start(250)  # 1000 ms = 1 second


                self.ui.list_options.setStyleSheet("""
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

                self.ui.list_project.setStyleSheet("""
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

                self.is_editing_yaml = False
                self.ui.text_yaml_edit.focusInEvent = self.on_yaml_focus_in
                self.ui.text_yaml_edit.focusOutEvent = self.on_yaml_focus_out
                self.ui.description_text.setFocusPolicy(Qt.NoFocus)
                self.ui.description_text.setReadOnly(True)
                self.ui.description_text.setOpenExternalLinks(True)
                self.ui.description_text.setTextInteractionFlags(Qt.TextBrowserInteraction)




                # Syntax highlighter
                self.highlighter = YamlHighlighter(self.ui.text_yaml_edit.document())

                if hasattr(self.ui, "validateButton"):
                        self.ui.validateButton.clicked.connect(self.validate_yaml)

                self.update_cutscene_ui_state()
                self._apply_settings()

                # Description Text: every input named in hover_text.py describes
                # itself in the description box while the mouse is over it.
                for name, widget in self.ui.__dict__.items():
                        if isinstance(widget, QWidget) and name in self.hover_descriptions:
                                self.hook_hover(widget, name)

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
                self.ui.combo_allow_cutscene.setEnabled(has_any_demo and IS_PROJECT_LOADED)

        def on_allow_cutscene_changed(self, index: int):
                global ALLOW_CUTSCENES
                ALLOW_CUTSCENES = (index == 0)
                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                self.write_cutscenes_flag(project_dir, ALLOW_CUTSCENES)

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

        def upload_sd_wzsound(self):
                self._upload_wzsound("SD")

        def upload_hd_wzsound(self):
                self._upload_wzsound("HD")

        def _upload_wzsound(self, version):
                file_path, _ = QFileDialog.getOpenFileName(
                        self, f"Select {version} WZSound.brsar", self.working_directory, "BRSAR Files (*.brsar)")
                if not file_path:
                        return

                problem = wd.original_layout_problem(version, file_path)
                if problem:
                        QMessageBox.warning(self, "Not an Unmodified WZSound",
                                f"That file can't be used as the unmodified {version} WZSound: {problem}.\n\n"
                                f"Please select the original {version} WZSound.brsar from the game.")
                        return

                dest = wp.wzsound_source_path(self.working_directory, version)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                try:
                        shutil.copy2(file_path, dest)
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to copy WZSound:\n{e}")
                        return

                indexes = os.path.join(self.working_directory, "Indexes")
                index_hd = os.path.join(indexes, "Index_HD")
                have_index = os.path.isdir(indexes) and any(
                        name.startswith("Index_") and name != "Index_HD"
                        and os.path.isdir(os.path.join(indexes, name))
                        for name in os.listdir(indexes))

                progress = ProgressDialog(self, generated_text_message=f"Extracting {version} sound effects to WAV...")
                progress.setWindowTitle("Building Index")
                cancel_flag = {"cancelled": False}
                progress.cancelled.connect(lambda: cancel_flag.update(cancelled=True))
                progress.show()
                QApplication.processEvents()

                def cb(done, total, name):
                        progress.ui.progressBar.setValue(int((done / total) * 100) if total else 0)
                        if hasattr(progress.ui, "label_status") and name:
                                progress.ui.label_status.setText(f"Decoding: {name}")
                        QApplication.processEvents()

                try:
                        if version == "SD":
                                if not have_index:
                                        wp.build_index_wavs("SD", dest, common_folder=indexes,
                                                            progress_cb=cb, cancel=cancel_flag)
                        else:
                                wp.build_index_wavs("HD", dest,
                                        common_folder=None if have_index else indexes,
                                        hd_only_folder=index_hd, progress_cb=cb, cancel=cancel_flag)
                finally:
                        progress.close()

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

                demo_dir = wp.demo_source_dir(self.working_directory, version)
                os.makedirs(demo_dir, exist_ok=True)

                copied = 0
                errors = []
                for src_path in brsar_files:
                        try:
                                shutil.copy2(src_path, os.path.join(demo_dir, os.path.basename(src_path)))
                                copied += 1
                        except Exception as e:
                                errors.append(f"{os.path.basename(src_path)} -> {e}")

                # Decode the demo sounds to WAV into working_directory/Demo (sibling of Indexes).
                # SD and HD demos share the same layout, so only extract on the first
                # cutscene folder uploaded; later uploads just copy their .brsar files.
                demo_out = os.path.join(self.working_directory, wp.DEMO_DIR)
                have_demo = os.path.isdir(demo_out) and any(
                        os.path.isdir(os.path.join(demo_out, name)) for name in os.listdir(demo_out))

                extracted = 0
                if not have_demo:
                        progress = ProgressDialog(self, generated_text_message=f"Extracting {version} cutscene sounds to WAV...")
                        progress.setWindowTitle("Extracting Cutscenes")
                        cancel_flag = {"cancelled": False}
                        progress.cancelled.connect(lambda: cancel_flag.update(cancelled=True))
                        progress.show()
                        QApplication.processEvents()

                        def cb(done, total, name):
                                progress.ui.progressBar.setValue(int((done / total) * 100) if total else 0)
                                if hasattr(progress.ui, "label_status") and name:
                                        progress.ui.label_status.setText(f"Decoding: {name}")
                                QApplication.processEvents()

                        try:
                                extracted = wp.build_demo_wavs(version, demo_dir, demo_out,
                                                               progress_cb=cb, cancel=cancel_flag)
                        finally:
                                progress.close()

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

        def on_yaml_focus_in(self, event):
                self.is_editing_yaml = True
                self.ui.description_text.setHtml(self.hover_descriptions["text_yaml_edit"])
                QTextEdit.focusInEvent(self.ui.text_yaml_edit, event)

        def on_yaml_focus_out(self, event):
                self.is_editing_yaml = False

                # Only clear if not hovering another relevant widget
                cursor_widget = QApplication.widgetAt(QCursor.pos())
                hovered_name = cursor_widget.property(HOVER_KEY) if cursor_widget else None

                if not hovered_name or hovered_name not in self.hover_descriptions:
                        self.ui.description_text.clear()

                QTextEdit.focusOutEvent(self.ui.text_yaml_edit, event)


        def eventFilter(self, source, event):
                if event.type() == QEvent.Enter:
                        description = self.hover_descriptions.get(source.property(HOVER_KEY))
                        if description:
                                self.ui.description_text.setHtml(description)
                elif event.type() == QEvent.Leave:
                        if self.is_editing_yaml:
                                self.ui.description_text.setHtml(self.hover_descriptions["text_yaml_edit"])
                return super().eventFilter(source, event)




        def convert_modified(self, project_name, instruction_file):
                project_name = format_name(project_name)
                project_dir = os.path.join(self.working_directory, "Projects", project_name)
                instruction_file = format_name(instruction_file)

                # Step 1: Create the folder if it doesn't exist
                try:
                        os.makedirs(project_dir, exist_ok=True)
                        print(f"[INFO] Created or found existing folder: {project_dir}")
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to create project folder:\n{e}")
                        return

                # Step 2: Ask user to provide the modified WZSound.brsar (SD or HD)
                file_path, _ = QFileDialog.getOpenFileName(self, "Select Modified WZSound.brsar (SD or HD)", "", "BRSAR Files (*.brsar)")
                if not file_path:
                        QMessageBox.information(self, "Cancelled", "No file selected.")
                        return

                # Auto-detect the version from the file's header (a reduced or
                # rebuilt HD file can be the size of an SD one).
                version = wd.detect_wzsound_version(file_path)

                # Step 3: Copy the imported file into the project.
                try:
                        modified_dir = os.path.join(project_dir, f"InputWZSound{version}")
                        os.makedirs(modified_dir, exist_ok=True)
                        dest_path = os.path.join(modified_dir, "WZSound.brsar")
                        shutil.copy(file_path, dest_path)
                        print(f"[INFO] Copied modified {version} WZSound to: {dest_path}")
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to copy file:\n{e}")
                        return

                # Step 4: Find changed sounds by comparing each sound's BLAKE2b-64
                # hash in the imported file to the hashes stored for it (SD, HD and
                # reduced HD). Only the imported file is needed.
                progress_dialog = ProgressDialog(self, generated_text_message=f"Scanning {version} WZSound for changes...")
                progress_dialog.setWindowTitle("Scanning WZSound")
                cancel_flag = {"cancelled": False}
                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))
                progress_dialog.show()
                QApplication.processEvents()

                def _scan_cb(done, total, name):
                        pct = int((done / total) * 100) if total else 0
                        progress_dialog.ui.progressBar.setValue(pct)
                        if hasattr(progress_dialog.ui, "label_status"):
                                progress_dialog.ui.label_status.setText(f"{name} ({done}/{total})")
                        QApplication.processEvents()

                # A WZSound reduced by a different build of the encoder matches none of
                # the stored hashes; for that case the decoded audio is compared with
                # whichever original WZSound is available.
                same_audio = None
                for reference_version in (version, "SD" if version == "HD" else "HD"):
                        reference = wp.wzsound_source_path(self.working_directory, reference_version)
                        if os.path.isfile(reference):
                                same_audio = wp.make_same_audio_check(reference_version, reference)
                                break

                changed = wd.diff_changed_keys_by_hash(version, dest_path, progress_cb=_scan_cb, cancel=cancel_flag,
                                                       same_audio=same_audio)
                # Capture the real cancel state before close(): ProgressDialog.closeEvent
                # emits `cancelled`, which would otherwise set the flag on a normal finish.
                was_cancelled = cancel_flag.get("cancelled")
                progress_dialog.close()

                if was_cancelled:
                        QMessageBox.information(self, "Cancelled", "Conversion cancelled.")
                        return

                if not changed:
                        QMessageBox.information(self, "No Changes Found",
                                "No modified sounds were detected in that WZSound.")
                        return

                instruction_data = wd.changed_keys_to_instructions(changed)

                instruction_output_dir = os.path.join(self.working_directory, "Instructions")
                os.makedirs(instruction_output_dir, exist_ok=True)
                instruction_path = os.path.join(instruction_output_dir, f"{instruction_file}.yaml")
                with open(instruction_path, "w", encoding="utf-8") as f:
                        yaml.dump(instruction_data, f, sort_keys=True, default_flow_style=False, allow_unicode=True)

                print(f"[SUCCESS] Detected {version}; {len(changed)} changed sound(s). Instruction file: {instruction_path}")

                # Step 5: Write 'instructions.yaml' in the project folder
                instruction_list_path = os.path.join(project_dir, "instructions.yaml")
                try:
                        with open(instruction_list_path, "w") as f:
                                yaml.dump([instruction_file.replace("_", " ")], f, default_flow_style=False)
                        print(f"[INFO] Wrote instructions.yaml to: {instruction_list_path}")
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to write instructions.yaml:\n{e}")
                        return

                # Step 6: Generate converted BRWSD for the detected version.
                self.create_brwsd_converted(project_name, version)

        def _version_paths(self, version):
                return (wp.wzsound_source_path(self.working_directory, version),
                        wp.demo_source_dir(self.working_directory, version))

        def create_brwsd_converted(self, project_name, version="SD"):
                project_dir = os.path.join(self.working_directory, "Projects", project_name)
                allow_cutscenes = self.read_cutscenes_flag(project_dir)

                # The import's own version is used to read the imported file; the
                # originals are re-extracted from whichever UNMODIFIED file the user
                # actually has (it may be the other version).
                import_version = version
                import_wzsound, import_demo = self._version_paths(import_version)
                other_version = "SD" if import_version == "HD" else "HD"

                if os.path.isfile(import_wzsound):
                        original_version = import_version
                else:
                        other_wzsound, _ = self._version_paths(other_version)
                        if os.path.isfile(other_wzsound):
                                original_version = other_version
                        else:
                                QMessageBox.critical(self, "Missing WZSound",
                                        "You need an unmodified SD or HD WZSound to convert a project.")
                                return

                unmodified_wzsound, unmodified_demo = self._version_paths(original_version)
                imported = os.path.join(project_dir, f"InputWZSound{import_version}", "WZSound.brsar")
                original_dir = os.path.join(project_dir, wp.ORIGINAL_DIR)
                modified_dir = os.path.join(project_dir, wp.MODIFIED_DIR)

                progress_dialog = ProgressDialog(
                        self,
                        generated_text_message="Building project sounds..."
                )
                progress_dialog.setWindowTitle("Creating Project Sounds")
                cancel_flag = {"cancelled": False}
                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))
                progress_dialog.show()
                QApplication.processEvents()

                from rwav_extract import read_project_instructions, merge_yaml_rules
                entries = read_project_instructions(self.working_directory, project_name)
                instructions = merge_yaml_rules(self.working_directory, entries, allow_cutscenes)

                def cb(done, total, name):
                        progress_dialog.ui.progressBar.setValue(int((done / total) * 100) if total else 0)
                        if hasattr(progress_dialog.ui, "label_status"):
                                progress_dialog.ui.label_status.setText(f"Decoding: {name}")
                        QApplication.processEvents()

                wp.build_converted_project(
                        import_version, original_version, instructions,
                        imported, import_demo,
                        unmodified_wzsound, unmodified_demo,
                        original_dir, modified_dir,
                        progress_cb=cb, cancel=cancel_flag,
                )
                self._write_project_version(project_dir, original_version)
                # Create the patch instruction files automatically for the project.
                wp.write_patch_instructions(project_dir)

                progress_dialog.close()

                dialog = SuccessDialog(self.working_directory, project_name, self)

                self.project_name = project_name
                self.ui.label_project.setText(self.project_name.replace("_", " ").title())
                self.setup_project()
                self.populate_sound_rows()
                self.update_project_buttons_state()

                dialog.exec()

        def open_modified_input_dialog(self):
                dialog = QDialog(self)
                dialog.setWindowTitle("Convert Modified")

                layout = QVBoxLayout(dialog)

                project_input = QLineEdit()
                project_input.setPlaceholderText("Enter project name")
                instruction_input = QLineEdit()
                instruction_input.setPlaceholderText("Enter instruction file name")

                submit_button = QPushButton("Submit")
                self.hook_hover(project_input, "convert_project_name_input")
                self.hook_hover(instruction_input, "convert_instruction_name_input")
                self.hook_hover(submit_button, "convert_submit_button")

                layout.addWidget(QLabel("Project Name:"))
                layout.addWidget(project_input)
                layout.addWidget(QLabel("Instruction File Name (Should be a short description of the types of sounds you edited):"))
                layout.addWidget(instruction_input)
                layout.addWidget(QLabel("Submit a WZSound file (SD or HD) that IS MODIFIED with sound effects already replaced in it. The version is detected automatically."))
                layout.addWidget(submit_button)

                def on_submit():
                        project_name = project_input.text().strip()
                        instruction_file = instruction_input.text().strip()

                        if not project_name or not instruction_file:
                                QMessageBox.warning(dialog, "Missing Input", "Both fields must be filled.")
                                return

                        if not is_valid_filename(project_name):
                                QMessageBox.critical(
                                        dialog,
                                        "Invalid Project Name",
                                        "Project name may only contain letters, numbers, spaces, underscores (_), and dashes (-)."
                                )
                                return

                        if not is_valid_filename(instruction_file):
                                QMessageBox.critical(
                                        dialog,
                                        "Invalid Instruction File Name",
                                        "Instruction file name may only contain letters, numbers, spaces, underscores (_), and dashes (-)."
                                )
                                return

                        dialog.accept()
                        print(f"Submitted project: {project_name}, instruction file: {instruction_file}")
                        self.convert_modified(project_name, instruction_file)

                submit_button.clicked.connect(on_submit)

                dialog.exec()


        def open_modified_sd_wzsound(self):
                project_path = os.path.join(self.working_directory, "Projects", self.project_name, "ModifiedWZSoundSD")
                if os.path.exists(project_path):
                        subprocess.Popen(f'explorer "{project_path}"')
                else:
                        print("[INFO] SD WZSound file not found.")

        def open_modified_hd_wzsound(self):
                project_path = os.path.join(self.working_directory, "Projects", self.project_name, "ModifiedWZSoundHD")
                if os.path.exists(project_path):
                        subprocess.Popen(f'explorer "{project_path}"')
                else:
                        print("[INFO] HD WZSound file not found.")

        def open_brwsd(self):
                folder_path = os.path.join(self.working_directory, "Projects", self.project_name)
                if os.path.exists(folder_path):
                        subprocess.Popen(f'explorer "{folder_path}"')
                else:
                        print("[INFO] BRWSD folder not found.")

        # ---- Settings ---------------------------------------------------------- #

        def _settings_path(self):
                return os.path.join(self.working_directory, "ProgramData", "settings.json")

        def _load_settings(self):
                settings = dict(SETTINGS_DEFAULTS)
                try:
                        with open(self._settings_path(), "r", encoding="utf-8") as f:
                                stored = json.load(f)
                        settings.update({k: bool(v) for k, v in stored.items() if k in SETTINGS_DEFAULTS})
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
                # Without the description pane the middle and right columns share
                # the window equally; beside it the middle one is three times as wide.
                self.ui.horizontal_2_main_content.setStretch(1, 1 if hidden else 3)

        def open_settings(self):
                SettingsDialog(self).exec()

        def _run_hd_reduction(self):
                """Reduce whatever HD files still need it (WZSound and/or demos).

                Returns True on success or when there is nothing to do; False if
                cancelled or failed.  Captures the cancel state BEFORE closing the
                dialog (closing emits ``cancelled``).
                """
                do_wz, demo_files, total = wp.plan_reduced_hd(self.working_directory)
                if total == 0:
                        return True  # already reduced

                demos_only = not do_wz
                line1 = ("Reducing HD cutscene (demo) files only..." if demos_only
                         else "Reducing HD WZSound and cutscenes (one time)...")

                progress = ProgressDialog(self, generated_text_message="")
                progress.setWindowTitle("Reducing HD Output")
                progress.ui.progressBar.setMaximum(total)
                progress.ui.progressBar.setValue(0)
                progress.ui.progressBar.setTextVisible(True)
                progress.ui.progressBar.setFormat("%p%  (%v / %m sounds)")
                cancel_flag = {"cancelled": False}
                progress.cancelled.connect(lambda: cancel_flag.update(cancelled=True))

                def set_text(done):
                        progress.ui.generated_text.setText(
                                f"{line1}\nThis can take awhile...\n{done} / {total} sounds")

                set_text(0)
                progress.show()
                QApplication.processEvents()

                def cb(done, tot, phase):
                        progress.ui.progressBar.setMaximum(tot)
                        progress.ui.progressBar.setValue(min(done, tot))
                        set_text(min(done, tot))
                        QApplication.processEvents()

                failed = None
                try:
                        wp.build_reduced_hd(self.working_directory, progress_cb=cb, cancel=cancel_flag)
                except Exception as e:
                        failed = e

                cancelled = cancel_flag.get("cancelled")  # capture BEFORE close
                progress.close()

                if failed is not None:
                        QMessageBox.critical(self, "Reduce Failed",
                                f"Could not reduce HD output:\n{failed}")
                        return False
                if cancelled:
                        return False
                return True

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

        def handle_patch_hd_click(self):
                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                original_dir = os.path.join(project_dir, wp.ORIGINAL_DIR)

                if not wd.load_manifest(original_dir):
                        QMessageBox.warning(self, "No Project Sounds",
                                "Create the project sounds before patching HD.")
                        return

                # Require only the HD WZSound (independent of the SD files).
                hd_wzsound = wp.wzsound_source_path(self.working_directory, "HD")
                if not os.path.isfile(hd_wzsound):
                        QMessageBox.warning(self, "No HD WZSound",
                                "Upload an HD WZSound first (Upload HD WZSound) before patching HD.")
                        return

                self.patch_hd_wzsound(self.working_directory, self.project_name)

        def patch_hd_wzsound(self, working_directory, project_name):
                # Write the pre-encoded ADPCM rwavs into a copy of WZSoundHD using
                # the HD instruction file (independent of the SD files).
                project_dir = os.path.join(working_directory, "Projects", project_name)

                # When "Reduce HD Output" is on, patch the size-reduced HD files.
                use_reduced = self._reduce_hd_enabled() and self._reduced_hd_ready()
                if use_reduced:
                        hd_wzsound = wp.reduced_hd_wzsound_path(working_directory)
                        hd_demo_dir = wp.reduced_hd_demo_dir(working_directory)
                else:
                        hd_wzsound = wp.wzsound_source_path(working_directory, "HD")
                        hd_demo_dir = wp.demo_source_dir(working_directory, "HD")

                out_root = os.path.join(project_dir, "ModifiedWZSoundHD")
                out_wzsound = os.path.join(out_root, "WZSound.brsar")
                out_demo_dir = os.path.join(out_root, "demo")

                if not os.path.isfile(hd_wzsound):
                        QMessageBox.critical(self, "Missing File",
                                f"HD WZSound not found:\n{hd_wzsound}")
                        return

                if not wp.load_modified_manifest(project_dir):
                        QMessageBox.warning(self, "No Replaced Sounds",
                                "Replace at least one sound before patching.")
                        return

                os.makedirs(out_root, exist_ok=True)

                progress_dialog = ProgressDialog(self, generated_text_message="Patching HD WZSound...")
                progress_dialog.setWindowTitle("Patching HD WZSound")
                cancel_flag = {"cancelled": False}
                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))
                progress_dialog.show()
                QApplication.processEvents()

                def cb(done, total, name):
                        percent = int((done / total) * 100) if total else 0
                        progress_dialog.ui.progressBar.setValue(percent)
                        if hasattr(progress_dialog.ui, "label_status"):
                                progress_dialog.ui.label_status.setText(f"Patching: {name}")
                        QApplication.processEvents()

                if use_reduced:
                        wp.patch_reduced_hd(
                                project_dir,
                                wp.wzsound_source_path(working_directory, "HD"),
                                hd_wzsound,
                                wp.demo_source_dir(working_directory, "HD"),
                                hd_demo_dir,
                                out_wzsound,
                                out_demo_dir=out_demo_dir,
                                progress_cb=cb,
                                cancel=cancel_flag,
                        )
                else:
                        wp.patch_from_instructions_anysize(
                                "HD",
                                project_dir,
                                hd_wzsound,
                                hd_demo_dir,
                                out_wzsound,
                                out_demo_dir=out_demo_dir,
                                progress_cb=cb,
                                cancel=cancel_flag,
                        )

                progress_dialog.close()
                self.show_confirmation_hd()



        def run_patch(self):
                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                original_dir = os.path.join(project_dir, wp.ORIGINAL_DIR)

                if not wd.load_manifest(original_dir):
                        QMessageBox.warning(self, "No Project Sounds",
                                "Create the project sounds first.")
                        return

                progress_dialog = ProgressDialog(
                        self,
                        generated_text_message="Applying patch to SD WZSound.brsar..."
                )
                cancel_flag = {'cancelled': False}
                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))

                progress_dialog.setWindowTitle("Applying Patch")
                progress_dialog.show()
                QApplication.processEvents()

                completed = apply_wzsound_patch(
                        self.working_directory,
                        self.project_name,
                        progress_ui=progress_dialog.ui,
                        cancel_flag=cancel_flag
                )

                # Capture the real cancel state before close() (closeEvent emits cancelled).
                was_cancelled = cancel_flag.get("cancelled")
                progress_dialog.close()
                if completed:
                        self.show_confirmation()
                elif not was_cancelled:
                        QMessageBox.warning(
                                self,
                                "SD Patch Not Applied",
                                "Could not apply the SD patch.\n\n"
                                "Make sure you have replaced at least one sound, then try again.",
                        )

        def show_confirmation(self):
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Information)
            msg_box.setWindowTitle("WZSound SD Patch Applied")
            msg_box.setText("Successfully applied WZSound SD patch.")

            open_button = msg_box.addButton("Open WZSound Location", QMessageBox.AcceptRole)
            close_button = msg_box.addButton("Close", QMessageBox.RejectRole)
            self.hook_hover(open_button, "patch_sd_done_open_button")
            self.hook_hover(close_button, "patch_sd_done_close_button")

            msg_box.exec()

            if msg_box.clickedButton() == open_button:
                wzsound_folder = os.path.join(self.working_directory, "Projects", self.project_name, "ModifiedWZSoundSD")
                if os.path.exists(wzsound_folder):
                    subprocess.Popen(f'explorer "{wzsound_folder}"')  # Windows only
                else:
                    QMessageBox.warning(self, "Folder Not Found", f"Folder does not exist:\n{wzsound_folder}")

        def show_confirmation_hd(self):
                msg_box = QMessageBox(self)
                msg_box.setIcon(QMessageBox.Information)
                msg_box.setWindowTitle("WZSound HD Patch Applied")
                msg_box.setText("Successfully applied WZSound HD patch.")

                open_button = msg_box.addButton("Open WZSoundHD Location", QMessageBox.AcceptRole)
                close_button = msg_box.addButton("Close", QMessageBox.RejectRole)
                self.hook_hover(open_button, "patch_hd_done_open_button")
                self.hook_hover(close_button, "patch_hd_done_close_button")

                msg_box.exec()

                if msg_box.clickedButton() == open_button:
                        wzsound_hd_folder = os.path.join(self.working_directory, "Projects", self.project_name, "ModifiedWZSoundHD")
                        if os.path.exists(wzsound_hd_folder):
                                subprocess.Popen(f'explorer "{wzsound_hd_folder}"')  # Windows only
                        else:
                                QMessageBox.warning(self, "Folder Not Found", f"Folder does not exist:\n{wzsound_hd_folder}")


        def convert_project(self):
                self.convert_window = ConvertDialog(self.working_directory, self.project_name, self)
                self.convert_window.exec()  # Use .show() if you want it non-modal


        def load_project(self):
                # Path to the Projects folder
                projects_dir = os.path.join(self.working_directory, "Projects")

                # Ensure the Projects folder exists
                if not os.path.exists(projects_dir):
                        QMessageBox.information(self, "No Projects", "No projects found. Create one first.")
                        return

                # Get list of project folders and sort them by last modified time (descending)
                project_folders = [
                        name for name in os.listdir(projects_dir)
                        if os.path.isdir(os.path.join(projects_dir, name))
                ]

                if not project_folders:
                        QMessageBox.information(self, "No Projects", "No project folders found in the Projects directory.")
                        return

                # Sort by last modified time (most recent first)
                project_folders.sort(
                        key=lambda name: os.path.getmtime(os.path.join(projects_dir, name)),
                        reverse=True
                )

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
                        # Set the original folder name
                        self.project_name = project_map[selected_name]
                        self.ui.label_project.setText(self.project_name.replace("_", " ").title())
                        self.setup_project()
                        project_dir = os.path.join(self.working_directory, "Projects", self.project_name)

                        allow_cutscenes = self.read_cutscenes_flag(project_dir)

                        # Block signal so it doesn't re-write the file while setting UI
                        self.ui.combo_allow_cutscene.blockSignals(True)
                        self.ui.combo_allow_cutscene.setCurrentIndex(0 if allow_cutscenes else 1)
                        self.ui.combo_allow_cutscene.blockSignals(False)

                        self.ui.combo_allow_cutscene.setEnabled(True)

                        IS_PROJECT_LOADED = True
                        self.ui.combo_allow_cutscene.setEnabled(True)
                        self.populate_sound_rows()
                        self.update_project_buttons_state()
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
                        formatted_name = name.strip().title().replace(" ", "_")
                        project_title = name.strip().title()
                        self.project_name = formatted_name  # Save for later use

                        # Create Projects directory if it doesn't exist
                        projects_dir = os.path.join(self.working_directory, "Projects")
                        project_path = os.path.join(projects_dir, self.project_name)

                        self.ui.label_project.setText(project_title)

                        try:
                                os.makedirs(project_path, exist_ok=True)
                                print(f"Project folder created at: {project_path}")
                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to create project folder:\n{e}")
                        self.setup_project()

        def create_instructions(self):

                # Prompt the user to enter a name
                name, ok = QInputDialog.getText(
                        self,
                        "Create Instructions",
                        "Enter a name for this set of instructions. \nIt should explain what types of sound effects it is trying to export."
                )

                if ok and name.strip():
                        if not is_valid_filename(name):
                                QMessageBox.critical(
                                        self,
                                        "Invalid Name",
                                        "Instruction name may only contain letters, numbers, spaces, underscores (_), and dashes (-)."
                                )
                                return

                        self.instruction_name = name.strip()  # Save it for later use if needed
                        print(f"Instruction name set to: {self.instruction_name}")

                        # Set the instructional template text
                        template_text = (
                                "#Start by writing the BRWSD file name followed by a colon\n"
                                "#Indent the Audio line followed by a dash, number, range of numbers, or all\n\n"
                                "#Index_id:\n"
                                "#  - number\n\n"
                                "#This will extract Audio 1 from Index_001.brwsd\n"
                                "Index_001:\n"
                                "  - 1\n\n"
                                "#This will extract Audio 1 and 7 from Index_002.brwsd\n"
                                "Index_002:\n"
                                "  - 1\n"
                                "  - 7\n\n"
                                "#This will extract Audio 1 through 7 from Index_003.brwsd\n"
                                "Index_003:\n"
                                "  - 1 - 7\n\n"
                                "#This will extract Audio 1 AND 3 through 7 from Index_004.brwsd\n"
                                "Index_004:\n"
                                "  - 1\n"
                                "  - 3 - 7\n\n"
                                "#This will extract ALL Audio RWAVs from Index_005.brwsd\n"
                                "Index_005:\n"
                                "  - All\n\n"
                                "#These are just example instructions. You can delete anything you want"
                        )

                        # Set the YAML editor text
                        self.ui.text_yaml_edit.setPlainText(template_text)

                        # Change the page
                        self.ui.stacked_pages.setCurrentIndex(1)
                else:
                        print("Instruction creation canceled or empty input.")


        def edit_instructions(self):
                # Open file dialog starting in {working_directory}/Instructions
                instructions_path = os.path.join(self.working_directory, "Instructions")
                file_path, _ = QFileDialog.getOpenFileName(
                        self,
                        "Open Instruction File",
                        instructions_path,
                        "YAML Files (*.yaml *.yml)"
                )

                if file_path:
                        try:
                                # Read file content
                                with open(file_path, "r", encoding="utf-8") as file:
                                        content = file.read()

                                # Set the editor text
                                self.ui.text_yaml_edit.setPlainText(content)

                                # Extract filename without extension and store it as the instruction name
                                base_name = os.path.basename(file_path)
                                name_without_ext = os.path.splitext(base_name)[0]
                                self.instruction_name = name_without_ext

                                print(f"Loaded instruction: {self.instruction_name}")
                                self.ui.stacked_pages.setCurrentIndex(1)

                        except Exception as e:
                                QMessageBox.critical(self, "Error", f"Failed to load file:\n{e}")
                else:
                        print("User canceled file selection.")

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

                # Save the project list to instructions.yaml
                if not hasattr(self, 'project_name') or not self.project_name:
                        print("No project loaded.")
                        return

                # Construct path: {working_directory}/Projects/{ProjectName}/instructions.yaml
                project_path = os.path.join(self.working_directory, "Projects", self.project_name)
                save_path = os.path.join(project_path, "instructions.yaml")

                # Gather items from list_project
                instructions = []
                for i in range(project_list.count()):
                        item_text = project_list.item(i).text()
                        instructions.append(item_text)

                # Write YAML file
                try:
                        with open(save_path, "w", encoding="utf-8") as f:
                                yaml.dump(instructions, f, sort_keys=False, allow_unicode=True)
                except Exception as e:
                        QMessageBox.critical(self, "Save Error", f"Failed to save instructions.yaml:\n{e}")


        def _save_project_instruction_order(self):
                if not getattr(self, "project_name", None):
                        return
                path = os.path.join(self.working_directory, "Projects", self.project_name, "instructions.yaml")
                names = [self.ui.list_project.item(i).text() for i in range(self.ui.list_project.count())]
                try:
                        with open(path, "w", encoding="utf-8") as f:
                                yaml.safe_dump(names, f, sort_keys=False, allow_unicode=True)
                except Exception as e:
                        print(f"[WARN] Failed to save instruction order: {e}")

        def _on_project_list_reordered(self, *args):
                self._save_project_instruction_order()
                if getattr(self, "project_name", None):
                        self.populate_sound_rows()

        def cancel_changes(self):
                self.ui.stacked_pages.setCurrentIndex(0)
                self.ui.text_yaml_edit.setPlainText("")

        def save_changes(self):
                self.ui.stacked_pages.setCurrentIndex(0)

                # Make sure we have a name to use
                if not hasattr(self, 'instruction_name') or not self.instruction_name:
                        QMessageBox.warning(self, "No Name", "No instruction name was set.")
                        return

                # Format the name: capitalize first letter of each word and replace spaces with underscores
                filename = self.instruction_name.title().replace(" ", "_") + ".yaml"

                # Get the YAML content
                content = self.ui.text_yaml_edit.toPlainText()

                # Convert tabs to 2 spaces
                content = content.replace("\t", "  ")

                # Construct full path
                save_path = os.path.join(self.working_directory, "Instructions", filename)

                try:
                        # Ensure the Instructions folder exists
                        os.makedirs(os.path.dirname(save_path), exist_ok=True)

                        # Write the file
                        with open(save_path, "w", encoding="utf-8") as file:
                                file.write(content)

                        print(f"Saved to: {save_path}")
                except Exception as e:
                        QMessageBox.critical(self, "Save Failed", f"Could not save file:\n{e}")
                self.ui.text_yaml_edit.setPlainText("")

        def create_brwsd(self, keep_dialog=False):
                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                allow_cutscenes = self.read_cutscenes_flag(project_dir)

                progress_dialog = ProgressDialog(self, generated_text_message="Extracting sound effects to WAV...")
                progress_dialog.setWindowTitle("Creating Project Sounds")
                cancel_flag = {"cancelled": False}
                progress_dialog.cancelled.connect(lambda: cancel_flag.update(cancelled=True))
                progress_dialog.show()
                QApplication.processEvents()

                try:
                        self.build_project_wavs(progress_dialog.ui, cancel_flag)
                finally:
                        progress_dialog.close()

                self.populate_sound_rows()
                self.update_project_buttons_state()

                if keep_dialog:
                    dialog = SuccessDialog(self.working_directory, self.project_name, self)
                    dialog.exec()

        def build_project_wavs(self, progress_ui=None, cancel_flag=None):
                """Decode the project's selected sounds to OriginalWavs/*.wav using whichever WZSound is available."""
                from rwav_extract import read_project_instructions, merge_yaml_rules

                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                allow_cutscenes = self.read_cutscenes_flag(project_dir)

                entries = read_project_instructions(self.working_directory, self.project_name)
                instructions = merge_yaml_rules(self.working_directory, entries, allow_cutscenes)

                # Prefer SD if available, otherwise fall back to the HD WZSound.
                version = "SD" if self._has_wzsound("SD") else "HD"
                wzsound_path = wp.wzsound_source_path(self.working_directory, version)
                demo_dir = wp.demo_source_dir(self.working_directory, version)
                out_folder = os.path.join(project_dir, wp.ORIGINAL_DIR)

                def cb(done, total, name):
                        if progress_ui:
                                progress_ui.progressBar.setValue(int((done / total) * 100) if total else 0)
                                if hasattr(progress_ui, "label_status"):
                                        progress_ui.label_status.setText(f"Decoding: {name}")
                                QApplication.processEvents()

                wp.build_original_wavs(version, instructions, wzsound_path, demo_dir, out_folder,
                                       progress_cb=cb, cancel=cancel_flag)
                self._write_project_version(project_dir, version)
                # Refresh enabled/disabled flags in the patch instruction files.
                wp.write_patch_instructions(project_dir)

        def _write_project_version(self, project_dir, version):
                try:
                        with open(os.path.join(project_dir, "project_version.txt"), "w", encoding="utf-8") as f:
                                f.write(version)
                except OSError:
                        pass

        def _project_version(self):
                if not self.project_name:
                        return "SD"
                path = os.path.join(self.working_directory, "Projects", self.project_name, "project_version.txt")
                try:
                        with open(path, "r", encoding="utf-8") as f:
                                v = f.read().strip()
                                return v if v in ("SD", "HD") else "SD"
                except OSError:
                        return "SD"

        def _project_manifest(self):
                original = os.path.join(self.working_directory, "Projects", self.project_name, wp.ORIGINAL_DIR)
                return wd.load_manifest(original)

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
                self.ui.verticalLayout_2.insertWidget(1, self.count_label)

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
                self.panel_replace = QPushButton("Replace")
                self.panel_replace.clicked.connect(self._replace_selected)
                row1.addWidget(self.radio_original)
                row1.addWidget(self.radio_modified)
                row1.addStretch(1)
                row1.addWidget(self.panel_replace)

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

                for name in ("radio_original", "radio_modified", "panel_replace",
                             "btn_play_pause", "seek_slider"):
                        self.hook_hover(getattr(self, name), name)

                self.player_panel = panel
                self.ui.verticalLayout_2.addWidget(panel)
                panel.setVisible(False)
                self._set_player_enabled(False)

        def _set_player_enabled(self, enabled):
                for widget in (self.radio_original, self.radio_modified, self.panel_replace,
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
                if hasattr(self, "player_panel"):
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

                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                original_dir = os.path.join(project_dir, wp.ORIGINAL_DIR)
                modified_dir = os.path.join(project_dir, wp.MODIFIED_DIR)
                manifest = wd.load_manifest(original_dir)
                if not manifest:
                        self._update_count_label()
                        return

                version = self._project_version()
                self._original_dir = original_dir
                self._modified_dir = modified_dir
                self._manifest = manifest

                meta_rows = {r["filename"]: r for r in wp.rows(manifest, version)}

                groups = self._compute_instruction_groups(manifest, version)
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

                leftover = [f for f in sorted(manifest) if f not in grouped]
                if leftover:
                        self._add_sound_group(layout, "Other", leftover, meta_rows)

                layout.addStretch(1)
                self._update_count_label()

        def _compute_instruction_groups(self, manifest, version):
                """Return ordered ``[(instruction_name, [filenames])]`` for the project."""
                from rwav_extract import merge_yaml_rules
                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                allow_cutscenes = self.read_cutscenes_flag(project_dir)
                instructions_yaml = os.path.join(project_dir, "instructions.yaml")

                selected = []
                if os.path.isfile(instructions_yaml):
                        try:
                                with open(instructions_yaml, "r", encoding="utf-8") as f:
                                        selected = yaml.safe_load(f) or []
                        except Exception:
                                selected = []

                groups = []
                for name in selected:
                        name = str(name).strip()
                        if not name:
                                continue
                        try:
                                instr = merge_yaml_rules(self.working_directory, [name], allow_cutscenes)
                        except Exception:
                                instr = {}
                        filenames = wp.filenames_for_instructions(version, instr, manifest)
                        groups.append((name, filenames))
                return groups

        def _add_sound_group(self, layout, name, filenames, meta_rows):
                header = QPushButton()
                self.hook_hover(header, "sound_group_header")
                header.setCheckable(True)
                header.setChecked(True)
                header.setStyleSheet(
                        "QPushButton { text-align: left; padding: 4px 6px; font-weight: bold; "
                        "background-color: #2a2a2a; border: none; }"
                )
                container = QWidget()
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
                btn.setToolTip(row["display_name"])
                btn.setCheckable(True)
                btn.setIcon(self._status_icon(has_mod))
                btn.setStyleSheet("QPushButton { text-align: left; padding: 3px 6px; }")
                btn.clicked.connect(lambda _=False, fn=filename: self.select_sound(fn))
                self._row_group.addButton(btn)
                self._row_buttons.setdefault(filename, []).append(btn)
                self._row_meta.setdefault(filename, {
                        "original_size": row["original_size"],
                        "orig_path": os.path.join(self._original_dir, filename),
                        "mod_path": mod_path,
                        "keys": self._manifest[filename],
                })
                return btn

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

        def select_sound(self, filename):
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

                self._load_media(autoplay=self.settings["auto_play_on_click"])

        def _set_source(self, source):
                # Only switches which version will play; it does not auto-play.
                self._source = source
                if self.selected_filename:
                        self._load_media(autoplay=False)

        def _load_media(self, autoplay=False):
                if not self.selected_filename:
                        return
                meta = self._row_meta[self.selected_filename]
                if self._source == "modified" and os.path.isfile(meta["mod_path"]):
                        path = meta["mod_path"]
                else:
                        path = meta["orig_path"]
                self.media_player.stop()
                self.media_player.setSource(QUrl.fromLocalFile(os.path.abspath(path)))
                self._update_time_label()
                if autoplay:
                        self.media_player.play()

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

        def _refresh_row_icon(self, filename):
                if filename not in self._row_meta:
                        return
                has_mod = os.path.isfile(self._row_meta[filename]["mod_path"])
                for btn in self._row_buttons.get(filename, []):
                        btn.setIcon(self._status_icon(has_mod))

        def _replace_selected(self):
                if not self.selected_filename:
                        return
                filename = self.selected_filename
                stem = os.path.splitext(filename)[0]
                meta = self._row_meta[filename]
                keys = meta["keys"]

                file_path, _ = QFileDialog.getOpenFileName(self, "Select replacement sound", "", SOUND_FILE_FILTER)
                if not file_path:
                        return

                # Any sound file works: it is converted to a 16-bit WAV here.
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                        wav_bytes, sample_rate, total_samples = read_sound_as_wav(file_path)
                except Exception as e:
                        QApplication.restoreOverrideCursor()
                        QMessageBox.critical(self, "Unreadable Sound",
                                f"Could not read that sound file:\n{e}")
                        return
                QApplication.restoreOverrideCursor()

                # Let the user keep the whole sound or pick a slice of it.
                self.media_player.pause()
                dialog = CropDialog(wav_bytes, sample_rate, total_samples, self)
                if dialog.exec() != QDialog.Accepted or dialog.result_wav is None:
                        return
                wav_bytes = dialog.result_wav

                try:
                        rwav_bytes = rwav_converter.wav_bytes_to_rwav(wav_bytes)
                except Exception as e:
                        QMessageBox.critical(self, "Unreadable Sound",
                                f"Could not encode that sound:\n{e}")
                        return

                # Any size is allowed: the patch rebuilds the WZSound to fit.

                project_dir = os.path.join(self.working_directory, "Projects", self.project_name)
                modified_dir = os.path.join(project_dir, wp.MODIFIED_DIR)
                os.makedirs(modified_dir, exist_ok=True)
                # The player may have the old replacement open; release it before overwriting.
                self.media_player.stop()
                self.media_player.setSource(QUrl())
                try:
                        # The WAV (for playback) and the pre-encoded ADPCM rwav (for patching).
                        with open(meta["mod_path"], "wb") as f:
                                f.write(wav_bytes)
                        wp.save_modified_rwav(project_dir, stem, keys, rwav_bytes)
                except Exception as e:
                        QMessageBox.critical(self, "Error", f"Failed to save replacement:\n{e}")
                        self._load_media(autoplay=False)
                        return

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
                project_path = os.path.join(self.working_directory, "Projects", self.project_name)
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


        def _sd_wzsound_file(self):
                return wp.wzsound_source_path(self.working_directory, "SD")

        def _hd_wzsound_file(self):
                return wp.wzsound_source_path(self.working_directory, "HD")

        def _has_wzsound(self, version):
                path = self._sd_wzsound_file() if version == "SD" else self._hd_wzsound_file()
                return os.path.exists(path)

        def _has_any_wzsound(self):
                return self._has_wzsound("SD") or self._has_wzsound("HD")

        def update_project_buttons_state(self):
                has_any_wzsound = self._has_any_wzsound()

                # Gate top-level actions on having at least one WZSound uploaded.
                self.ui.button_create_project.setEnabled(has_any_wzsound)
                self.ui.button_load_project.setEnabled(has_any_wzsound)
                self.ui.button_convert_project.setEnabled(has_any_wzsound)

                is_enabled = bool(self.project_name) and bool(self.working_directory)

                self.ui.button_move.setEnabled(is_enabled)

                if is_enabled:
                        working_directory = self.working_directory
                        project_name = self.project_name

                        # Paths
                        original_dir = os.path.join(working_directory, "Projects", project_name, wp.ORIGINAL_DIR)
                        modified_dir = os.path.join(working_directory, "Projects", project_name, wp.MODIFIED_DIR)
                        instructions_path = os.path.join(working_directory, "Projects", project_name, "instructions.yaml")
                        hd_wzsound_path = os.path.join(working_directory, "Projects", project_name, "ModifiedWZSoundHD", "WZSound.brsar")
                        sd_wzsound_path = os.path.join(working_directory, "Projects", project_name, "ModifiedWZSoundSD", "WZSound.brsar")

                        # Existence checks
                        sounds_exist = bool(wd.load_manifest(original_dir))
                        rwav_dir = os.path.join(working_directory, "Projects", project_name, wp.MODIFIED_RWAV_DIR)
                        has_modified = os.path.isdir(rwav_dir) and any(
                                f.lower().endswith(".rwav") for f in os.listdir(rwav_dir)
                        )
                        hd_exists = os.path.exists(hd_wzsound_path)
                        sd_exists = os.path.exists(sd_wzsound_path)

                        instructions_exists = False
                        if os.path.exists(instructions_path):
                                with open(instructions_path, "r", encoding="utf-8") as f:
                                        content = f.read().strip()
                                        if content and content != "[]":
                                                instructions_exists = True

                        self.ui.button_load_brwsd_folder.setEnabled(sounds_exist)
                        self.ui.patch_hd.setEnabled(sounds_exist and has_modified and self._has_wzsound("HD"))
                        self.ui.patch_sd.setEnabled(sounds_exist and has_modified and self._has_wzsound("SD"))
                        self.ui.load_sd.setEnabled(sd_exists)
                        self.ui.load_hd.setEnabled(hd_exists)

                        self.ui.button_create_brwsd.setEnabled(instructions_exists)

                else:
                        # Disable all dependent buttons if project_name or working_directory is None
                        self.ui.button_load_brwsd_folder.setEnabled(False)
                        self.ui.patch_hd.setEnabled(False)
                        self.ui.patch_sd.setEnabled(False)
                        self.ui.load_sd.setEnabled(False)
                        self.ui.load_hd.setEnabled(False)
                        self.ui.button_create_brwsd.setEnabled(False)

if __name__ == "__main__":
        app = QApplication(sys.argv)

        # Get the parent directory of the current script file
        test_working_directory = os.path.abspath(os.path.join(os.path.dirname(__file__), "Test"))

        # Pass it into your main window
        widget = WZSPI_MainWindow(test_working_directory)
        widget.show()

        sys.exit(app.exec())
