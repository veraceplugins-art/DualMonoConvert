#!/usr/bin/env python3
"""
DualMonoConvert v2.5
Changelog v2.5:
- Fix: convert_mp3_to_mono() bypassa pydub completamente, usa subprocess ffmpeg diretto
- Fix: rimossa dipendenza da ffprobe per la conversione MP3
- Fix: PATH injection mantenuta per robustezza generale
- Fix: bitrate MP3 export 320k (fix v2.4 mantenuto)
"""

import os
import sys
import subprocess
import platform
import webbrowser

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QPushButton, QLabel, QTableWidget, QTableWidgetItem,
    QFileDialog, QTextEdit, QProgressBar, QHeaderView, QCheckBox,
    QMessageBox,
    QDialog, QFrame
)

from PyQt6.QtCore import Qt, QThread, pyqtSignal, QPoint
from PyQt6.QtGui import (
    QDragEnterEvent, QDropEvent, QCursor,
    QPainter, QColor, QPen, QBrush, QIcon
)

import numpy as np
import soundfile as sf

# ============================================================================
# CONSTANTS
# ============================================================================

SUPPORTED_EXTENSIONS = {'.wav', '.aif', '.aiff', '.mp3'}
PLANAR_URL = "https://www.planaraudio.com/"

ACCENT = "#aaff00"
BG_MAIN = "#1a1a1a"
BG_SECONDARY = "#222222"
BG_ALT_ROW = "#262626"
BG_HEADER = "#2a2a2a"
BORDER = "#333333"
TEXT = "#e0e0e0"
TEXT_MUTED = "#888888"
LINK_COLOR = "#64b5f6"

# ============================================================================
# DARK STYLESHEET
# ============================================================================

DARK_STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {BG_MAIN};
    color: {TEXT};
    font-family: -apple-system, 'SF Pro Display', 'Helvetica Neue', Arial, sans-serif;
}}
QTableWidget {{
    background-color: {BG_SECONDARY};
    alternate-background-color: {BG_ALT_ROW};
    color: {TEXT};
    gridline-color: transparent;
    border: 1px solid {BORDER};
    border-radius: 8px;
    font-size: 11pt;
    outline: none;
}}
QTableWidget::item {{
    padding: 4px 8px;
    border: none;
}}
QTableWidget::item:selected {{
    background-color: #1e2e00;
    color: {ACCENT};
}}
QHeaderView::section {{
    background-color: {BG_HEADER};
    color: {TEXT_MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 8px;
    font-size: 9pt;
    font-weight: bold;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}}
QScrollBar:vertical {{
    background-color: {BG_SECONDARY};
    width: 6px;
    border-radius: 3px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background-color: #444444;
    border-radius: 3px;
    min-height: 20px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QProgressBar {{
    background-color: {BG_SECONDARY};
    border: none;
    border-radius: 3px;
    height: 6px;
}}
QProgressBar::chunk {{
    background-color: {ACCENT};
    border-radius: 3px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid #555;
    border-radius: 3px;
    background-color: {BG_SECONDARY};
}}
QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border-color: {ACCENT};
}}
QMessageBox {{
    background-color: {BG_MAIN};
    color: {TEXT};
}}
QMessageBox QPushButton {{
    background-color: {BG_SECONDARY};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 20px;
    min-width: 80px;
    font-size: 11pt;
}}
QMessageBox QPushButton:hover {{
    border-color: {ACCENT};
    color: {ACCENT};
}}
"""

# ============================================================================
# CORE LOGIC
# ============================================================================

def _setup_frozen_path():
    """Inietta sys._MEIPASS/bin in PATH nel bundle PyInstaller."""
    if getattr(sys, 'frozen', False):
        bin_dir = os.path.join(sys._MEIPASS, 'bin')
        current_path = os.environ.get('PATH', '')
        if bin_dir not in current_path:
            os.environ['PATH'] = bin_dir + os.pathsep + current_path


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

        if ext in ('.aif', '.aiff'):
            sf.write(tmp, mono_data, samplerate, format='AIFF')
        else:
            sf.write(tmp, mono_data, samplerate)

        os.replace(tmp, filepath)
        return True, "Converted to mono"

    except Exception as e:
        return False, f"Error: {e}"


def get_ffmpeg_path():
    """Cerca ffmpeg/ffprobe nel bundle PyInstaller, poi nel sistema."""
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS
        ffmpeg = os.path.join(base, 'bin', 'ffmpeg')
        ffprobe = os.path.join(base, 'bin', 'ffprobe')
        if platform.system() == 'Windows':
            ffmpeg += '.exe'
            ffprobe += '.exe'
        return ffmpeg, ffprobe
    else:
        import shutil
        ffmpeg = shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg'
        ffprobe = shutil.which('ffprobe') or '/opt/homebrew/bin/ffprobe'
        return ffmpeg, ffprobe


def convert_mp3_to_mono(filepath):
    """
    Conversione MP3 → mono via subprocess ffmpeg diretto.
    Bypassa pydub completamente: nessuna chiamata a ffprobe.
    """
    try:
        ffmpeg_path, _ = get_ffmpeg_path()
        tmp = filepath + '.tmp.mp3'

        cmd = [
            ffmpeg_path,
            '-y',
            '-i', filepath,
            '-af', 'pan=mono|c0=FL',
            '-b:a', '320k',
            tmp
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True
        )

        if result.returncode != 0:
            return False, f"ffmpeg error: {result.stderr[-300:]}"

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


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About DualMonoConvert")
        self.setFixedSize(500, 380)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(10)

        # Titolo + versione
        title = QLabel("DualMonoConvert")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #b3ff00; letter-spacing: -0.3px;")
        layout.addWidget(title)

        ver_label = QLabel("Version 2.5")
        ver_label.setStyleSheet("font-size: 11px; color: #555555;")
        layout.addWidget(ver_label)

        copyright_label = QLabel("© 2026 Planar Audio. All rights reserved.")
        copyright_label.setStyleSheet("font-size: 12px; color: #888888;")
        layout.addWidget(copyright_label)

        layout.addSpacing(6)

        sep1 = QFrame()
        sep1.setFrameShape(QFrame.Shape.HLine)
        sep1.setStyleSheet("color: #2a2a2a;")
        layout.addWidget(sep1)

        layout.addSpacing(4)

        # Link Planar Audio
        planar_label = QLabel(
            'Developed by <a href="https://www.planaraudio.com" style="color:#b3ff00; text-decoration:none;">'
            'Planar Audio</a> — audio tools for music producers.'
        )
        planar_label.setOpenExternalLinks(True)
        planar_label.setWordWrap(True)
        planar_label.setStyleSheet("font-size: 12px; color: #aaaaaa;")
        layout.addWidget(planar_label)

        layout.addSpacing(10)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("color: #2a2a2a;")
        layout.addWidget(sep2)

        layout.addSpacing(4)

        # Open Source Components
        oss_label = QLabel("Open Source Components")
        oss_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #cccccc;")
        layout.addWidget(oss_label)

        ffmpeg_text = QLabel(
            'This software uses <b>FFmpeg</b> '
            '(<a href="https://ffmpeg.org" style="color:#b3ff00; text-decoration:none;">ffmpeg.org</a>), '
            'licensed under the GNU Lesser General Public License v2.1 (LGPLv2.1).<br>'
            'FFmpeg source code: '
            '<a href="https://ffmpeg.org/download.html" style="color:#b3ff00; text-decoration:none;">'
            'ffmpeg.org/download.html</a>'
        )
        ffmpeg_text.setOpenExternalLinks(True)
        ffmpeg_text.setWordWrap(True)
        ffmpeg_text.setStyleSheet("font-size: 12px; color: #aaaaaa;")
        layout.addWidget(ffmpeg_text)

        layout.addSpacing(6)

        lgpl_note = QLabel(
            "A copy of the LGPLv2.1 license is included in this distribution "
            "as <i>COPYING.LGPLv2.1</i>."
        )
        lgpl_note.setWordWrap(True)
        lgpl_note.setStyleSheet("font-size: 11px; color: #555555;")
        layout.addWidget(lgpl_note)

        layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setFixedWidth(100)
        close_btn.setFixedHeight(30)
        close_btn.clicked.connect(self.accept)
        close_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close_btn.setStyleSheet("""
            QPushButton {
                background: #222222;
                color: #cccccc;
                border: 1px solid #444444;
                border-radius: 4px;
                padding: 4px 16px;
                font-size: 12px;
            }
            QPushButton:hover {
                background: #2a2a2a;
                border-color: #b3ff00;
                color: #b3ff00;
            }
        """)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self.setStyleSheet("QDialog { background-color: #1a1a1a; }")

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
        total_dual = 0

        self.log.emit(f"Found {total_files} audio file(s) to check\n")

        for idx, filepath in enumerate(self.files_list, 1):
            filename = os.path.basename(filepath)
            self.progress.emit(idx, total_files)
            result, reason = is_dual_mono(filepath)

            if result is None:
                self.log.emit(f"⚠️ ERROR: {filename} — {reason}\n")
            elif result:
                total_dual += 1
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

        self.log.emit(f"\n{'='*50}\n📊 SCAN RESULTS\n{'='*50}\n")
        self.log.emit(f"Files scanned: {total_files}\n")
        self.log.emit(f"Dual mono found: {total_dual}\n")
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

        self.log.emit(f"\n{'='*50}\n🔄 CONVERSION DUAL MONO → MONO\n{'='*50}\n")
        self.log.emit(f"Files to convert: {total_files}\n")
        self.log.emit(f"⚠️ Original files will be overwritten\n\n")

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

        self.log.emit(f"\n{'='*50}\n📊 CONVERSION RESULTS\n{'='*50}\n")
        self.log.emit(f"Converted: {total_ok}\nErrors: {total_error}\n")
        self.log.emit(f"\n✅ Conversion complete!\n")
        self.finished.emit(total_ok, total_error)


# ============================================================================
# UI COMPONENTS
# ============================================================================




class DividerResizeHeader(QHeaderView):
    _MARGIN         = 8
    _MIN_COL_W      = 40
    _MIN_FILENAME_W = 100

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setMouseTracking(True)
        self._active   = False
        self._rsec     = -1
        self._start_x  = 0
        self._start_rw = 0

    def _active_dividers(self):
        IM = QHeaderView.ResizeMode.Interactive
        divs = []
        for i in range(2, self.count() - 1):
            if self.sectionResizeMode(i + 1) == IM:
                x = self.sectionViewportPosition(i) + self.sectionSize(i)
                divs.append((x, i + 1))
        return divs

    def _divider_hit(self, x):
        for div_x, rsec in self._active_dividers():
            if abs(x - div_x) <= self._MARGIN:
                return rsec
        return -1

    def paintSection(self, painter, rect, logical_index):
        super().paintSection(painter, rect, logical_index)
        IM = QHeaderView.ResizeMode.Interactive
        if logical_index >= 2 and logical_index < self.count() - 1:
            if self.sectionResizeMode(logical_index + 1) == IM:
                painter.save()
                painter.setPen(QPen(QColor(80, 80, 80), 1))
                painter.drawLine(rect.right(), rect.top() + 4, rect.right(), rect.bottom() - 4)
                painter.restore()

    def mouseMoveEvent(self, event):
        x = event.pos().x()
        if self._active:
            delta  = x - self._start_x
            fw     = self.sectionSize(2)
            new_rw = max(self._MIN_COL_W, self._start_rw - delta)
            change = new_rw - self._start_rw
            if fw - change < self._MIN_FILENAME_W:
                allowed = fw - self._MIN_FILENAME_W
                new_rw  = max(self._MIN_COL_W, self._start_rw + allowed)
            self.resizeSection(self._rsec, new_rw)
            event.accept()
            return
        super().mouseMoveEvent(event)
        if self._divider_hit(x) >= 0:
            self.setCursor(Qt.CursorShape.SizeHorCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            rs = self._divider_hit(event.pos().x())
            if rs >= 0:
                self._active   = True
                self._rsec     = rs
                self._start_x  = event.pos().x()
                self._start_rw = self.sectionSize(rs)
                event.accept()
                return
        self._active = False
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._active:
            self._active = False
            self._rsec   = -1
            event.accept()
            return
        super().mouseReleaseEvent(event)


class LogoLabel(QLabel):
    def __init__(self, size="large"):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Visit planaraudio.com")
        fs = "22pt" if size == "large" else "13pt"
        self.setText("Planar Audio")
        self.setStyleSheet(
            f"color: {ACCENT}; font-size: {fs}; font-weight: bold; "
            f"letter-spacing: -0.5px; background: transparent;"
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            webbrowser.open(PLANAR_URL)


class ClickableFilename(QLabel):
    clicked = pyqtSignal(str)

    def __init__(self, text, filepath):
        super().__init__()
        self.filepath = filepath
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setText(
            f'<span style="color:{LINK_COLOR}; text-decoration:underline;">{text}</span>'
        )
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.filepath)


def _transparent_cell(inner_widget):
    w = QWidget()
    w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    w.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(w)
    lay.addWidget(inner_widget)
    lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.setContentsMargins(0, 0, 0, 0)
    return w


def _transparent_cell_left(inner_widget):
    w = QWidget()
    w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    w.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(w)
    lay.addWidget(inner_widget)
    lay.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    lay.setContentsMargins(8, 0, 0, 0)
    return w


class DropCircleLarge(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(180, 180)
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def enterEvent(self, event):
        self._hovered = True
        self.update()

    def leaveEvent(self, event):
        self._hovered = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill = QColor("#2e2e2e") if self._hovered else QColor("#282828")
        p.setBrush(QBrush(fill))
        p.setPen(QPen(QColor("#484848"), 1.5))
        p.drawEllipse(8, 8, 164, 164)
        cx, cy, arm = 90, 90, 30
        pen = QPen(QColor("#aaaaaa"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(cx - arm, cy, cx + arm, cy)
        p.drawLine(cx, cy - arm, cx, cy + arm)


class DropCircleSmall(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(38, 38)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(QColor("#282828")))
        p.setPen(QPen(QColor("#444444"), 1))
        p.drawEllipse(2, 2, 34, 34)
        cx, cy, arm = 19, 19, 8
        p.setPen(QPen(QColor("#888888"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(cx - arm, cy, cx + arm, cy)
        p.drawLine(cx, cy - arm, cx, cy + arm)


def _collect_files(urls):
    collected = []
    for url in urls:
        path = url.toLocalFile()
        if os.path.isdir(path):
            for root, _, files in os.walk(path):
                for f in files:
                    if os.path.splitext(f)[1].lower() in SUPPORTED_EXTENSIONS:
                        collected.append(os.path.join(root, f))
        elif os.path.isfile(path):
            if os.path.splitext(path)[1].lower() in SUPPORTED_EXTENSIONS:
                collected.append(path)
    return list(dict.fromkeys(collected))


class FullDropZone(QWidget):
    files_dropped = pyqtSignal(list)
    browse_clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)

        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        grid = QGridLayout()
        grid.setSpacing(0)
        grid.setContentsMargins(40, 0, 40, 0)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 0)
        grid.setColumnStretch(2, 1)

        self.logo = LogoLabel(size="large")
        grid.addWidget(
            self.logo, 0, 0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.circle = DropCircleLarge()
        circle_wrap = QWidget()
        circle_wrap.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        cw_lay = QHBoxLayout(circle_wrap)
        cw_lay.setContentsMargins(32, 0, 32, 0)
        cw_lay.addWidget(self.circle)
        grid.addWidget(
            circle_wrap, 0, 1,
            Qt.AlignmentFlag.AlignCenter
        )

        right_text = QLabel("Add or Drop\nAudio Files\nand Folders")
        right_text.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 13pt; line-height: 1.6; background: transparent;"
        )
        right_text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(
            right_text, 0, 2,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        outer.addLayout(grid)

        hint = QLabel(" or click anywhere to browse ")
        hint.setStyleSheet(f"color: #404040; font-size: 10pt; background: transparent;")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addSpacing(24)
        outer.addWidget(hint)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle_center = self.circle.mapTo(self, QPoint(90, 90))
        cx, cy = circle_center.x(), circle_center.y()
        p.setPen(QPen(QColor(50, 50, 50, 80), 1))
        for r in range(110, 720, 90):
            p.drawEllipse(cx - r, cy - r, r * 2, r * 2)

    def mousePressEvent(self, event):
        self.browse_clicked.emit()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        files = _collect_files(event.mimeData().urls())
        if files:
            self.files_dropped.emit(files)


class CompactDropStrip(QWidget):
    files_dropped = pyqtSignal(list)
    browse_clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setFixedHeight(52)
        self.setStyleSheet(f"""
            CompactDropStrip {{
                background-color: #202020;
                border: 1px solid {BORDER};
                border-radius: 8px;
            }}
        """)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(10)
        row.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        row.addWidget(DropCircleSmall())

        label = QLabel("Add or Drop Audio Files and Folders")
        label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11pt; background: transparent;")
        row.addWidget(label)
        row.addStretch()

    def mousePressEvent(self, event):
        self.browse_clicked.emit()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        files = _collect_files(event.mimeData().urls())
        if files:
            self.files_dropped.emit(files)


# ============================================================================
# MAIN WINDOW
# ============================================================================

class DualMonoConvertApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.scan_results = []
        self.pending_files = []
        self.scan_thread = None
        self.convert_thread = None
        self._init_ui()

    def _init_ui(self):
        self.setWindowTitle("DualMonoConvert")
        self.setMinimumSize(960, 680)
        self.setStyleSheet(DARK_STYLESHEET)
        self.setAcceptDrops(True)

        central = QWidget()
        self.setCentralWidget(central)
        self._root = QVBoxLayout(central)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)

        self.full_drop = FullDropZone()
        self.full_drop.files_dropped.connect(self._on_files_received)
        self.full_drop.browse_clicked.connect(self._browse)
        self._root.addWidget(self.full_drop)

        self.post_panel = QWidget()
        self.post_panel.setVisible(False)

        pl = QVBoxLayout(self.post_panel)
        pl.setContentsMargins(20, 14, 20, 16)
        pl.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)

        self.home_btn = QPushButton("← Home")
        self.home_btn.setFixedHeight(32)
        self.home_btn.setFixedWidth(90)
        self.home_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.home_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {TEXT_MUTED};
                border: 1px solid {BORDER};
                border-radius: 6px;
                font-size: 10pt;
            }}
            QPushButton:hover {{
                color: {ACCENT};
                border-color: {ACCENT};
            }}
        """)
        self.home_btn.clicked.connect(self._go_home)
        top_row.addWidget(self.home_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        top_row.addStretch()

        self.top_logo = LogoLabel(size="large")
        top_row.addWidget(self.top_logo, alignment=Qt.AlignmentFlag.AlignVCenter)

        top_row.addStretch()

        spacer_right = QWidget()
        spacer_right.setFixedWidth(90)
        spacer_right.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.about_btn = QPushButton("About")
        self.about_btn.setFixedHeight(32)
        self.about_btn.setFixedWidth(70)
        self.about_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.about_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: #888888;
                border: 1px solid #333333;
                border-radius: 4px;
                font-size: 12px;
                padding: 0 10px;
            }}
            QPushButton:hover {{
                color: #b3ff00;
                border-color: #b3ff00;
            }}
        """)
        self.about_btn.clicked.connect(self._open_about)
        top_row.addWidget(self.about_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        pl.addLayout(top_row)

        self.strip = CompactDropStrip()
        self.strip.files_dropped.connect(self._on_files_received)
        self.strip.browse_clicked.connect(self._browse)
        pl.addWidget(self.strip)

        toolbar_row = QHBoxLayout()
        toolbar_row.setContentsMargins(2, 0, 2, 0)

        self.select_all_btn = QPushButton("Select All")
        self.select_all_btn.setFixedHeight(28)
        self.select_all_btn.setFixedWidth(110)
        self.select_all_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.select_all_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {TEXT_MUTED};
                border: 1px solid {BORDER};
                border-radius: 5px;
                font-size: 9pt;
            }}
            QPushButton:hover {{
                color: {ACCENT};
                border-color: {ACCENT};
            }}
        """)
        self.select_all_btn.clicked.connect(self._toggle_select_all)
        toolbar_row.addWidget(self.select_all_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        toolbar_row.addStretch()
        pl.addLayout(toolbar_row)

        self.table = QTableWidget()
        _hdr = DividerResizeHeader(self.table)
        self.table.setHorizontalHeader(_hdr)
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["", "▶", "Filename", "Format", "Size KB", "Reason"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 48)
        self.table.setColumnWidth(1, 44)
        self.table.setColumnWidth(3, 80)
        self.table.setColumnWidth(4, 90)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pl.addWidget(self.table)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setFixedHeight(5)
        self.progress.setTextVisible(False)
        pl.addWidget(self.progress)

        self.convert_btn = QPushButton("Convert Selected to Mono")
        self.convert_btn.setFixedHeight(48)
        self.convert_btn.setEnabled(False)
        self.convert_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.convert_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {BG_SECONDARY};
                color: {ACCENT};
                border: 1.5px solid {ACCENT};
                border-radius: 8px;
                font-size: 13pt;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #1c2d00;
            }}
            QPushButton:disabled {{
                color: #3a3a3a;
                border-color: #333333;
            }}
        """)
        self.convert_btn.clicked.connect(self._start_convert)
        pl.addWidget(self.convert_btn)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(140)
        self.log.setStyleSheet(f"""
            QTextEdit {{
                background-color: #0d0d0d;
                color: #bbbbbb;
                font-family: 'SF Mono', 'Menlo', 'Monaco', 'Courier New', monospace;
                font-size: 10pt;
                border: 1px solid {BORDER};
                border-radius: 6px;
                padding: 8px;
            }}
        """)
        pl.addWidget(self.log)

        self._root.addWidget(self.post_panel)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        files = _collect_files(event.mimeData().urls())
        if files:
            self._on_files_received(files)

    def _open_about(self):
        dlg = AboutDialog(self)
        dlg.exec()

    def _go_home(self):
        self.post_panel.setVisible(False)
        self.full_drop.setVisible(True)
        self.scan_results = []
        self.pending_files = []
        self.table.setRowCount(0)
        self.log.clear()
        self.convert_btn.setEnabled(False)
        self.progress.setVisible(False)
        self.select_all_btn.setText("Select All")

    def _show_post(self):
        self.full_drop.setVisible(False)
        self.post_panel.setVisible(True)

    def _on_files_received(self, files):
        existing = set(self.pending_files)
        new_files = [f for f in files if f not in existing]
        self.pending_files.extend(new_files)
        self._show_post()
        self._log(f"✅ Loaded {len(new_files)} new file(s) — total queued: {len(self.pending_files)}\n")
        self._start_scan()

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Scan")
        if folder:
            collected = []
            for root, _, files in os.walk(folder):
                for f in files:
                    if os.path.splitext(f)[1].lower() in SUPPORTED_EXTENSIONS:
                        collected.append(os.path.join(root, f))
            if collected:
                self._on_files_received(collected)
            else:
                self._log("⚠️ No supported audio files found in selected folder.\n")

    def _toggle_select_all(self):
        all_checked = all(
            self._get_checkbox(row).isChecked()
            for row in range(self.table.rowCount())
        )
        new_state = not all_checked
        for row in range(self.table.rowCount()):
            self._get_checkbox(row).setChecked(new_state)
        self.select_all_btn.setText("Deselect All" if new_state else "Select All")

    def _get_checkbox(self, row):
        return self.table.cellWidget(row, 0).findChild(QCheckBox)

    def _start_scan(self):
        if not self.pending_files:
            return
        self.convert_btn.setEnabled(False)
        self.table.setRowCount(0)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.select_all_btn.setText("Select All")
        self._log(f"🔍 Scanning {len(self.pending_files)} file(s)...\n")

        self.scan_thread = ScanThread(self.pending_files)
        self.scan_thread.progress.connect(self._update_progress)
        self.scan_thread.log.connect(self._log)
        self.scan_thread.finished.connect(self._scan_done)
        self.scan_thread.start()

    def _scan_done(self, results):
        self.scan_results = results
        self._populate_table(results)
        self.progress.setVisible(False)
        if results:
            self.convert_btn.setEnabled(True)
            self.select_all_btn.setText("Deselect All")
        else:
            QMessageBox.information(self, "No Dual Mono Files",
                                    "No dual mono files found in selection.")

    def _populate_table(self, results):
        self.table.setRowCount(len(results))

        for row, item in enumerate(results):
            self.table.setRowHeight(row, 36)
            filepath = item['filepath']
            filename = item['filename']

            cb = QCheckBox()
            cb.setChecked(item['convert'])
            self.table.setCellWidget(row, 0, _transparent_cell(cb))

            pb = QPushButton("▶")
            pb.setFixedSize(26, 26)
            pb.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    border: 1px solid #444;
                    border-radius: 13px;
                    color: {TEXT_MUTED};
                    font-size: 7pt;
                }}
                QPushButton:hover {{
                    background-color: {ACCENT};
                    border-color: {ACCENT};
                    color: #000000;
                }}
            """)
            pb.clicked.connect(lambda _, fp=filepath: open_with_default_app(fp))
            self.table.setCellWidget(row, 1, _transparent_cell(pb))

            fn_lbl = ClickableFilename(filename, filepath)
            fn_lbl.clicked.connect(reveal_in_finder)
            self.table.setCellWidget(row, 2, _transparent_cell_left(fn_lbl))

            fmt = QTableWidgetItem(item['format'])
            fmt.setForeground(QColor(TEXT_MUTED))
            self.table.setItem(row, 3, fmt)

            size_item = QTableWidgetItem(f"{item['size_bytes'] / 1024:.1f}")
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            size_item.setForeground(QColor(TEXT_MUTED))
            self.table.setItem(row, 4, size_item)

            reason_item = QTableWidgetItem(item['reason'])
            reason_item.setForeground(QColor(TEXT_MUTED))
            self.table.setItem(row, 5, reason_item)

    def _start_convert(self):
        to_convert = []
        for row in range(self.table.rowCount()):
            cb = self._get_checkbox(row)
            if cb and cb.isChecked():
                to_convert.append(self.scan_results[row]['filepath'])

        if not to_convert:
            QMessageBox.warning(self, "No Files Selected",
                                "Check at least one file to convert.")
            return

        reply = QMessageBox.question(
            self, "Confirm Conversion",
            f"Convert {len(to_convert)} file(s) to mono?\n\n⚠️ Original files will be overwritten!",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        self.convert_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)

        self.convert_thread = ConvertThread(to_convert)
        self.convert_thread.progress.connect(self._update_progress)
        self.convert_thread.log.connect(self._log)
        self.convert_thread.finished.connect(self._convert_done)
        self.convert_thread.start()

    def _convert_done(self, success, errors):
        self.progress.setVisible(False)
        if errors == 0:
            QMessageBox.information(self, "Done",
                                    f"✅ All {success} file(s) converted successfully!")
        else:
            QMessageBox.warning(self, "Completed with Errors",
                                f"Converted: {success}\nErrors: {errors}\n\nCheck log for details.")
        self.table.setRowCount(0)
        self.scan_results = []
        self.pending_files = []
        self.convert_btn.setEnabled(False)
        self.select_all_btn.setText("Select All")

    def _update_progress(self, current, total):
        self.progress.setMaximum(total)
        self.progress.setValue(current)

    def _log(self, text):
        self.log.append(text.rstrip())
        self.log.verticalScrollBar().setValue(
            self.log.verticalScrollBar().maximum()
        )


# ============================================================================
# ENTRY POINT
# ============================================================================

def main():
    _setup_frozen_path()

    missing = []
    for lib in ['numpy', 'soundfile']:
        try:
            __import__(lib)
        except ImportError:
            missing.append(lib)
    try:
        from PyQt6 import QtWidgets
    except ImportError:
        missing.append('PyQt6')

    if missing:
        print(f"❌ Missing libraries: {', '.join(missing)}")
        print(f" pip install {' '.join(missing)}")
        sys.exit(1)

    app = QApplication(sys.argv)
    app.setApplicationName("DualMonoConvert")

    # Icona app: usa .icns su macOS, .ico su Windows
    if platform.system() == "Darwin":
        icon_path = "/Users/vincenzofenudi/Desktop/DUALMONOCONVERT/SOURCE CODE/GRAPHICS/DualMonoConvert.icns"
    else:
        icon_path = "/Users/vincenzofenudi/Desktop/DUALMONOCONVERT/SOURCE CODE/GRAPHICS/DualMonoConvert.ico"

    app.setWindowIcon(QIcon(icon_path))
    window = DualMonoConvertApp()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()

