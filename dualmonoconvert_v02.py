#!/usr/bin/env python3
"""
DualMonoConvert v1.2
Unified GUI application for scanning and converting dual mono audio files.
Supports WAV, AIFF, MP3 formats on macOS and Windows.

Changelog v1.2:
- Auto-scan on folder/file load (drag & drop and browse)
- Scan button kept for manual re-scan after adding new files

Changelog v1.1:
- Log area: black background, white text
- Drag & drop supports single/multiple audio files in addition to folders
- Filename is a clickable link → reveals file in Finder (macOS) / Explorer (Windows)
- Play button per row → opens file with default app (QuickTime / WMP)
"""

import os
import sys
import subprocess
import platform

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QTableWidget, QTableWidgetItem,
    QFileDialog, QTextEdit, QProgressBar, QHeaderView, QCheckBox,
    QMessageBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QCursor

import numpy as np
import soundfile as sf


# ============================================================================
# CORE LOGIC
# ============================================================================

SUPPORTED_EXTENSIONS = {'.wav', '.aif', '.aiff', '.mp3'}


def is_dual_mono(filepath):
    try:
        data, samplerate = sf.read(filepath, always_2d=True)
    except Exception as e:
        return None, f"Read error: {e}"

    if data.shape[1] != 2:
        return False, f"Not stereo ({data.shape[1]} channels)"

    left = data[:, 0]
    right = data[:, 1]

    if np.array_equal(left, right):
        return True, "Dual mono (L == R perfect)"

    max_diff = np.abs(left - right).max()
    if max_diff < 0.0001:
        return True, f"Dual mono (max diff: {max_diff:.2e})"

    return False, "True stereo"


def convert_to_mono(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == '.mp3':
            return convert_mp3_to_mono(filepath)

        data, samplerate = sf.read(filepath, always_2d=True)

        if data.shape[1] != 2:
            return False, "Not stereo, skipped"

        mono_data = data[:, 0]
        base, ext_orig = os.path.splitext(filepath)
        tmp = base + '_tmp' + ext_orig

        # Fix .aif — passa formato esplicito per evitare ambiguità estensione
        if ext in ('.aif', '.aiff'):
            sf.write(tmp, mono_data, samplerate, format='AIFF')
        else:
            sf.write(tmp, mono_data, samplerate)

        os.replace(tmp, filepath)
        return True, "Converted to mono"

    except Exception as e:
        return False, f"Error: {e}"


def convert_mp3_to_mono(filepath):
    try:
        from pydub import AudioSegment
        import shutil

        # Trova ffmpeg/ffprobe nel PATH o nel percorso Homebrew
        ffmpeg_path = shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg'
        ffprobe_path = shutil.which('ffprobe') or '/opt/homebrew/bin/ffprobe'
        AudioSegment.converter = ffmpeg_path
        AudioSegment.ffprobe = ffprobe_path

        audio = AudioSegment.from_mp3(filepath)

        if audio.channels != 2:
            return False, "Not stereo, skipped"

        mono = audio.set_channels(1)
        tmp = filepath + '.tmp.mp3'
        mono.export(tmp, format='mp3', bitrate=f"{audio.frame_rate // 1000}k")
        os.replace(tmp, filepath)

        return True, "MP3 converted to mono"

    except Exception as e:
        return False, f"MP3 error: {e}"



def reveal_in_finder(filepath):
    if platform.system() == 'Darwin':
        subprocess.run(['open', '-R', filepath])
    elif platform.system() == 'Windows':
        subprocess.run(['explorer', '/select,', filepath])


def open_with_default_app(filepath):
    if platform.system() == 'Darwin':
        subprocess.run(['open', filepath])
    elif platform.system() == 'Windows':
        os.startfile(filepath)


# ============================================================================
# WORKER THREADS
# ============================================================================

class ScanThread(QThread):
    progress = pyqtSignal(int, int)
    log = pyqtSignal(str)
    finished = pyqtSignal(list)

    def __init__(self, files_list):
        super().__init__()
        self.files_list = files_list

    def run(self):
        results = []
        total_files = len(self.files_list)
        total_dual_mono = 0

        self.log.emit(f"Found {total_files} audio file(s) to check\n")

        for idx, filepath in enumerate(self.files_list, 1):
            filename = os.path.basename(filepath)
            self.progress.emit(idx, total_files)

            result, reason = is_dual_mono(filepath)

            if result is None:
                self.log.emit(f"⚠️ ERROR: {filename} — {reason}\n")
            elif result:
                total_dual_mono += 1
                file_size = os.path.getsize(filepath)
                ext = os.path.splitext(filename)[1].upper().replace('.', '')
                self.log.emit(f"✅ DUAL MONO: {filename}\n")
                results.append({
                    'convert': True,
                    'filepath': filepath,
                    'filename': filename,
                    'format': ext,
                    'size_bytes': file_size,
                    'reason': reason
                })

        self.log.emit(f"\n{'='*50}\n")
        self.log.emit(f"📊 SCAN RESULTS\n")
        self.log.emit(f"{'='*50}\n")
        self.log.emit(f"Files scanned:    {total_files}\n")
        self.log.emit(f"Dual mono found:  {total_dual_mono}\n")
        self.log.emit(f"\n✅ Scan complete! Review the list and click Convert.\n")

        self.finished.emit(results)


class ConvertThread(QThread):
    progress = pyqtSignal(int, int)
    log = pyqtSignal(str)
    finished = pyqtSignal(int, int)

    def __init__(self, files_to_convert):
        super().__init__()
        self.files_to_convert = files_to_convert

    def run(self):
        total_ok = 0
        total_error = 0
        total_files = len(self.files_to_convert)

        self.log.emit(f"\n{'='*50}\n")
        self.log.emit(f"🔄 CONVERSION DUAL MONO → MONO\n")
        self.log.emit(f"{'='*50}\n")
        self.log.emit(f"Files to convert: {total_files}\n")
        self.log.emit(f"⚠️  Original files will be overwritten\n\n")

        for idx, filepath in enumerate(self.files_to_convert, 1):
            filename = os.path.basename(filepath)
            self.progress.emit(idx, total_files)

            if not os.path.isfile(filepath):
                self.log.emit(f"❌ File not found: {filename}\n")
                total_error += 1
                continue

            success, reason = convert_to_mono(filepath)

            if success:
                total_ok += 1
                self.log.emit(f"✅ {filename} — {reason}\n")
            else:
                total_error += 1
                self.log.emit(f"❌ {filename} — {reason}\n")

        self.log.emit(f"\n{'='*50}\n")
        self.log.emit(f"📊 CONVERSION RESULTS\n")
        self.log.emit(f"{'='*50}\n")
        self.log.emit(f"Converted:  {total_ok}\n")
        self.log.emit(f"Errors:     {total_error}\n")
        self.log.emit(f"\n✅ Conversion complete!\n")

        self.finished.emit(total_ok, total_error)


# ============================================================================
# CLICKABLE LABEL (filename link)
# ============================================================================

class ClickableLabel(QLabel):
    clicked = pyqtSignal(str)

    def __init__(self, text, filepath):
        super().__init__()
        self.filepath = filepath
        self.setText(f'<a href="#" style="color:#4fc3f7; text-decoration:underline;">{text}</a>')
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.filepath)


# ============================================================================
# MAIN GUI
# ============================================================================

class DualMonoConvertApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.scan_results = []
        self.pending_files = []
        self.scan_thread = None
        self.convert_thread = None
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("DualMonoConvert v1.2")
        self.setMinimumSize(960, 720)
        self.setAcceptDrops(True)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(16, 16, 16, 16)

        # ===== INPUT SECTION =====
        title_label = QLabel("📁 Select Folder or Files to Scan")
        title_label.setStyleSheet("font-size: 14pt; font-weight: bold;")
        main_layout.addWidget(title_label)

        folder_row = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText("Drag & drop folder or audio files here, or click Browse...")
        self.folder_input.setReadOnly(True)
        folder_row.addWidget(self.folder_input)

        self.browse_button = QPushButton("Browse")
        self.browse_button.clicked.connect(self.browse_folder)
        folder_row.addWidget(self.browse_button)

        main_layout.addLayout(folder_row)

        self.scan_button = QPushButton("🔍  Scan for Dual Mono Files")
        self.scan_button.setStyleSheet(
            "font-size: 12pt; padding: 10px; background-color: #4CAF50; color: white; border-radius: 6px;"
        )
        self.scan_button.clicked.connect(self.start_scan)
        self.scan_button.setEnabled(False)
        main_layout.addWidget(self.scan_button)

        # ===== RESULTS TABLE =====
        results_label = QLabel("📋 Scan Results — uncheck files to exclude from conversion")
        results_label.setStyleSheet("font-size: 11pt; font-weight: bold; margin-top: 10px;")
        main_layout.addWidget(results_label)

        self.results_table = QTableWidget()
        self.results_table.setColumnCount(6)
        self.results_table.setHorizontalHeaderLabels(["Convert", "▶", "Filename", "Format", "Size (KB)", "Reason"])
        self.results_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.results_table.horizontalHeader().setDefaultSectionSize(90)
        self.results_table.setColumnWidth(0, 70)
        self.results_table.setColumnWidth(1, 40)
        self.results_table.setColumnWidth(3, 80)
        self.results_table.setColumnWidth(4, 90)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        main_layout.addWidget(self.results_table)

        # ===== CONVERT BUTTON =====
        self.convert_button = QPushButton("🔄  Convert Selected to Mono")
        self.convert_button.setStyleSheet(
            "font-size: 12pt; padding: 10px; background-color: #2196F3; color: white; border-radius: 6px;"
        )
        self.convert_button.clicked.connect(self.start_convert)
        self.convert_button.setEnabled(False)
        main_layout.addWidget(self.convert_button)

        # ===== PROGRESS BAR =====
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # ===== LOG =====
        log_label = QLabel("📝 Activity Log")
        log_label.setStyleSheet("font-size: 11pt; font-weight: bold; margin-top: 6px;")
        main_layout.addWidget(log_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumHeight(180)
        self.log_output.setStyleSheet(
            "background-color: #1e1e1e; color: #ffffff; font-family: monospace; font-size: 10pt; border-radius: 6px; padding: 6px;"
        )
        main_layout.addWidget(self.log_output)

    # ===== DRAG & DROP =====
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if not urls:
            return

        collected_files = []

        for url in urls:
            path = url.toLocalFile()

            if os.path.isdir(path):
                for root, dirs, files in os.walk(path):
                    for filename in files:
                        ext = os.path.splitext(filename)[1].lower()
                        if ext in SUPPORTED_EXTENSIONS:
                            collected_files.append(os.path.join(root, filename))

            elif os.path.isfile(path):
                ext = os.path.splitext(path)[1].lower()
                if ext in SUPPORTED_EXTENSIONS:
                    collected_files.append(path)

        if collected_files:
            seen = set()
            unique_files = []
            for f in collected_files:
                if f not in seen:
                    seen.add(f)
                    unique_files.append(f)

            self.pending_files = unique_files
            display_text = os.path.dirname(unique_files[0]) if len(unique_files) > 1 else unique_files[0]
            self.folder_input.setText(f"{display_text}  [{len(unique_files)} file(s)]")
            self.scan_button.setEnabled(True)
            self.log_output.append(f"✅ Loaded {len(unique_files)} audio file(s)\n")
            self.start_scan()  # v1.2 — auto-scan on drop
        else:
            self.log_output.append("⚠️ No supported audio files found in drop.\n")

    # ===== BROWSE FOLDER =====
    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Scan")
        if folder:
            collected_files = []
            for root, dirs, files in os.walk(folder):
                for filename in files:
                    ext = os.path.splitext(filename)[1].lower()
                    if ext in SUPPORTED_EXTENSIONS:
                        collected_files.append(os.path.join(root, filename))

            self.pending_files = collected_files
            self.folder_input.setText(folder)
            self.scan_button.setEnabled(True)
            self.log_output.append(f"✅ Folder loaded: {folder}\n")
            self.start_scan()  # v1.2 — auto-scan on browse

    # ===== START SCAN =====
    def start_scan(self):
        if not self.pending_files:
            QMessageBox.warning(self, "Error", "No audio files to scan.")
            return

        self.scan_button.setEnabled(False)
        self.browse_button.setEnabled(False)
        self.convert_button.setEnabled(False)
        self.results_table.setRowCount(0)
        self.log_output.clear()
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.log_output.append(f"🔍 Scanning {len(self.pending_files)} file(s)...\n")

        self.scan_thread = ScanThread(self.pending_files)
        self.scan_thread.progress.connect(self.update_progress)
        self.scan_thread.log.connect(self.append_log)
        self.scan_thread.finished.connect(self.scan_finished)
        self.scan_thread.start()

    # ===== SCAN FINISHED =====
    def scan_finished(self, results):
        self.scan_results = results
        self.populate_results_table(results)
        self.progress_bar.setVisible(False)
        self.scan_button.setEnabled(True)
        self.browse_button.setEnabled(True)

        if results:
            self.convert_button.setEnabled(True)
        else:
            QMessageBox.information(self, "No Dual Mono Files", "No dual mono files found.")

    # ===== POPULATE TABLE =====
    def populate_results_table(self, results):
        self.results_table.setRowCount(len(results))

        for row, item in enumerate(results):
            filepath = item['filepath']
            filename = item['filename']

            # Col 0 — Convert checkbox
            checkbox = QCheckBox()
            checkbox.setChecked(item['convert'])
            checkbox_widget = QWidget()
            cb_layout = QHBoxLayout(checkbox_widget)
            cb_layout.addWidget(checkbox)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            self.results_table.setCellWidget(row, 0, checkbox_widget)

            # Col 1 — Play button
            play_btn = QPushButton("▶")
            play_btn.setFixedSize(28, 28)
            play_btn.setStyleSheet(
                "QPushButton { border: 1px solid #555; border-radius: 4px; font-size: 10pt; }"
                "QPushButton:hover { background-color: #2196F3; color: white; }"
            )
            play_btn.clicked.connect(lambda checked, fp=filepath: open_with_default_app(fp))
            play_widget = QWidget()
            play_layout = QHBoxLayout(play_widget)
            play_layout.addWidget(play_btn)
            play_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            play_layout.setContentsMargins(0, 0, 0, 0)
            self.results_table.setCellWidget(row, 1, play_widget)

            # Col 2 — Filename as clickable link
            link_label = ClickableLabel(filename, filepath)
            link_label.clicked.connect(reveal_in_finder)
            link_widget = QWidget()
            link_layout = QHBoxLayout(link_widget)
            link_layout.addWidget(link_label)
            link_layout.setContentsMargins(6, 0, 0, 0)
            self.results_table.setCellWidget(row, 2, link_widget)

            # Col 3 — Format
            self.results_table.setItem(row, 3, QTableWidgetItem(item['format']))

            # Col 4 — Size KB
            size_kb = item['size_bytes'] / 1024
            size_item = QTableWidgetItem(f"{size_kb:.1f}")
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(row, 4, size_item)

            # Col 5 — Reason
            self.results_table.setItem(row, 5, QTableWidgetItem(item['reason']))

        self.results_table.resizeRowsToContents()

    # ===== START CONVERT =====
    def start_convert(self):
        files_to_convert = []
        for row in range(self.results_table.rowCount()):
            checkbox_widget = self.results_table.cellWidget(row, 0)
            checkbox = checkbox_widget.findChild(QCheckBox)
            if checkbox.isChecked():
                files_to_convert.append(self.scan_results[row]['filepath'])

        if not files_to_convert:
            QMessageBox.warning(self, "No Files Selected", "Please check at least one file to convert.")
            return

        reply = QMessageBox.question(
            self,
            "Confirm Conversion",
            f"Convert {len(files_to_convert)} file(s) to mono?\n\n⚠️ Original files will be overwritten!",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        self.scan_button.setEnabled(False)
        self.browse_button.setEnabled(False)
        self.convert_button.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.convert_thread = ConvertThread(files_to_convert)
        self.convert_thread.progress.connect(self.update_progress)
        self.convert_thread.log.connect(self.append_log)
        self.convert_thread.finished.connect(self.convert_finished)
        self.convert_thread.start()

    # ===== CONVERT FINISHED =====
    def convert_finished(self, success, errors):
        self.progress_bar.setVisible(False)
        self.scan_button.setEnabled(True)
        self.browse_button.setEnabled(True)

        if errors == 0:
            QMessageBox.information(self, "Success", f"All {success} file(s) converted successfully!")
        else:
            QMessageBox.warning(self, "Completed with Errors", f"Converted: {success}\nErrors: {errors}\n\nCheck log for details.")

        self.results_table.setRowCount(0)
        self.scan_results = []

    # ===== HELPERS =====
    def update_progress(self, current, total):
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)

    def append_log(self, text):
        self.log_output.append(text)
        self.log_output.verticalScrollBar().setValue(
            self.log_output.verticalScrollBar().maximum()
        )


# ============================================================================
# MAIN
# ============================================================================

def main():
    missing = []
    try:
        import numpy
    except ImportError:
        missing.append("numpy")
    try:
        import soundfile
    except ImportError:
        missing.append("soundfile")
    try:
        import pydub
    except ImportError:
        missing.append("pydub")
    try:
        from PyQt6 import QtWidgets
    except ImportError:
        missing.append("PyQt6")

    if missing:
        print(f"❌ Missing libraries: {', '.join(missing)}")
        print(f"   Install with: pip install {' '.join(missing)}")
        sys.exit(1)

    app = QApplication(sys.argv)
    window = DualMonoConvertApp()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
