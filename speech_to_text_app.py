"""Speech-to-Text Desktop App (PySide6)

A modern Qt-based application that records audio from the microphone and
transcribes it using OpenAI Whisper (local). Features dual-mode UI
(compact floating bar + expanded view), push-to-talk with global hotkey
(Ctrl+Super), Vibe Code mode via Grok API, and system tray integration.
"""

import math
import os
import sys
import threading
import time as _time

from PySide6.QtCore import Qt, QTimer, Signal, QObject, QSize
from PySide6.QtGui import QIcon, QColor, QPainter, QAction, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QPlainTextEdit, QSystemTrayIcon,
    QMenu, QMessageBox, QFrame,
)

try:
    import numpy as np
    import sounddevice as sd
    import whisper

    _DEPS_AVAILABLE = True
    _DEPS_ERROR = ""
except ImportError as e:
    _DEPS_AVAILABLE = False
    _DEPS_ERROR = str(e)

try:
    import pyautogui
    _PYAUTOGUI_AVAILABLE = True
except ImportError:
    _PYAUTOGUI_AVAILABLE = False

try:
    from openai import OpenAI
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False

try:
    from pynput import keyboard as pynput_keyboard
    _PYNPUT_AVAILABLE = True
except ImportError:
    _PYNPUT_AVAILABLE = False

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large"]
DEFAULT_MODEL = "base"
SAMPLE_RATE = 16000
MIN_RECORDING_SEC = 0.1
AUDIO_LEVEL_SCALE = 10.0
METER_MIN_THRESHOLD = 0.01
METER_DANGER_THRESHOLD = 0.8

EXPANDED_SIZE = (550, 480)
COMPACT_SIZE = (380, 60)
MIN_EXPANDED_SIZE = (450, 350)

REC_TIMER_MS = 100
LEVEL_POLL_MS = 50
PULSE_ANIM_MS = 50
PASTE_DELAY_MS = 100
STATUS_RESET_MS = 2000

VIBE_API_MODEL = "grok-3-mini-fast"
VIBE_MAX_TOKENS = 1024
VIBE_SYSTEM_PROMPT = (
    "You are a prompt formatter for AI coding tools. Take the user's spoken "
    "transcription and rewrite it as a clean, well-structured coding prompt. "
    "Fix filler words, hesitations, and grammar. Keep the user's intent exactly. "
    "Output only the formatted prompt, nothing else."
)

# ---------------------------------------------------------------------------
# Theme definitions
# ---------------------------------------------------------------------------

DARK_THEME = {
    "name": "dark",
    "bg": "#1a1a2e",
    "surface": "#16213e",
    "surface2": "#0f3460",
    "accent": "#00b4d8",
    "accent_hover": "#0096c7",
    "danger": "#e63946",
    "danger_glow": "#ff1744",
    "text": "#e0e0e0",
    "text_dim": "#8892a0",
    "border": "#2a2a4a",
    "input_bg": "#0d1b2a",
}

LIGHT_THEME = {
    "name": "light",
    "bg": "#f0f2f5",
    "surface": "#ffffff",
    "surface2": "#e8ecf1",
    "accent": "#0077b6",
    "accent_hover": "#005f99",
    "danger": "#d62828",
    "danger_glow": "#e63946",
    "text": "#1a1a2e",
    "text_dim": "#6b7280",
    "border": "#d1d5db",
    "input_bg": "#ffffff",
}


def build_stylesheet(t):
    return f"""
    QMainWindow, QWidget#central {{
        background-color: {t['bg']};
    }}
    QLabel {{
        color: {t['text']};
        font-size: 13px;
    }}
    QLabel#statusLabel {{
        color: {t['text_dim']};
        font-size: 12px;
        padding: 4px 8px;
    }}
    QLabel#timerLabel {{
        color: {t['text']};
        font-family: 'Consolas', 'Courier New', monospace;
        font-size: 16px;
        font-weight: bold;
    }}
    QPushButton {{
        background-color: {t['surface2']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 8px 16px;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {t['accent']};
        color: white;
        border-color: {t['accent']};
    }}
    QPushButton:pressed {{
        background-color: {t['accent_hover']};
    }}
    QPushButton:disabled {{
        background-color: {t['surface']};
        color: {t['text_dim']};
        border-color: {t['border']};
    }}
    QPushButton#recordBtn {{
        background-color: {t['accent']};
        color: white;
        border: none;
        border-radius: 8px;
        padding: 10px 20px;
        font-size: 14px;
        font-weight: bold;
    }}
    QPushButton#recordBtn:hover {{
        background-color: {t['accent_hover']};
    }}
    QPushButton#recordBtnActive {{
        background-color: {t['danger']};
        color: white;
        border: 2px solid {t['danger_glow']};
        border-radius: 8px;
        padding: 10px 20px;
        font-size: 14px;
        font-weight: bold;
    }}
    QPushButton#pttBtn {{
        border-radius: 8px;
        padding: 8px 14px;
    }}
    QPushButton#pttBtnActive {{
        background-color: {t['accent']};
        color: white;
        border: 1px solid {t['accent']};
        border-radius: 8px;
        padding: 8px 14px;
    }}
    QPushButton#vibeBtn {{
        border-radius: 8px;
        padding: 8px 14px;
    }}
    QPushButton#vibeBtnActive {{
        background-color: #9c27b0;
        color: white;
        border: 1px solid #9c27b0;
        border-radius: 8px;
        padding: 8px 14px;
    }}
    QPushButton#themeBtn {{
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 16px;
    }}
    QPlainTextEdit {{
        background-color: {t['input_bg']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 12px;
        font-family: 'Consolas', 'Courier New', monospace;
        font-size: 13px;
        selection-background-color: {t['accent']};
    }}
    QComboBox {{
        background-color: {t['surface2']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 13px;
        min-width: 80px;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        selection-background-color: {t['accent']};
    }}
    QFrame#separator {{
        background-color: {t['border']};
        max-height: 1px;
    }}
    QMenu {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 4px;
        padding: 4px;
    }}
    QMenu::item:selected {{
        background-color: {t['accent']};
        color: white;
    }}
    """


# ---------------------------------------------------------------------------
# Signal bridge for thread-safe communication
# ---------------------------------------------------------------------------

class SignalBridge(QObject):
    status_changed = Signal(str)
    transcription_done = Signal(str)
    transcription_error = Signal(str)


# ---------------------------------------------------------------------------
# Audio level meter widget
# ---------------------------------------------------------------------------

class AudioLevelMeter(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = 0.0
        self._theme = DARK_THEME
        self.setFixedHeight(8)
        self.setMinimumWidth(100)

    def set_level(self, level):
        self._level = max(0.0, min(1.0, level))
        self.update()

    def set_theme(self, theme):
        self._theme = theme
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.setBrush(QColor(self._theme["surface"]))
        painter.setPen(QColor(self._theme["border"]))
        painter.drawRoundedRect(0, 0, w, h, 4, 4)
        if self._level > METER_MIN_THRESHOLD:
            fill_w = int(w * self._level)
            color = (self._theme["accent"] if self._level < METER_DANGER_THRESHOLD
                     else self._theme["danger"])
            painter.setBrush(QColor(color))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(0, 0, fill_w, h, 4, 4)
        painter.end()


# ---------------------------------------------------------------------------
# Recording pulse indicator
# ---------------------------------------------------------------------------

class PulseIndicator(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._opacity = 1.0
        self._active = False
        self._theme = DARK_THEME
        self.setFixedSize(14, 14)
        self._timer = QTimer(self)
        self._timer.setInterval(PULSE_ANIM_MS)
        self._timer.timeout.connect(self._animate)
        self._phase = 0.0

    def set_active(self, active):
        self._active = active
        if active:
            self._phase = 0.0
            self._timer.start()
        else:
            self._timer.stop()
            self._opacity = 1.0
        self.update()

    def set_theme(self, theme):
        self._theme = theme
        self.update()

    def _animate(self):
        self._phase += 0.15
        self._opacity = 0.4 + 0.6 * abs(math.sin(self._phase))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._active:
            color = QColor(self._theme["danger"])
            color.setAlphaF(self._opacity)
        else:
            color = QColor(self._theme["text_dim"])
            color.setAlphaF(0.3)
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(1, 1, 12, 12)
        painter.end()


# ---------------------------------------------------------------------------
# Audio recorder with thread-safe frame access
# ---------------------------------------------------------------------------

class AudioRecorder:
    """Manages audio recording with thread-safe frame accumulation."""

    def __init__(self):
        self._lock = threading.Lock()
        self._frames: list = []
        self._stream = None
        self._recording = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self):
        """Start recording. Raises on microphone failure."""
        with self._lock:
            self._frames = []
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=self._callback,
        )
        self._stream.start()
        self._recording = True

    def stop(self):
        """Stop recording. Returns audio ndarray or None if too short."""
        self._recording = False
        try:
            if self._stream:
                self._stream.stop()
                self._stream.close()
        finally:
            self._stream = None
        with self._lock:
            frames = list(self._frames)
            self._frames = []
        if not frames:
            return None
        audio = np.concatenate(frames, axis=0).flatten()
        if len(audio) < SAMPLE_RATE * MIN_RECORDING_SEC:
            return None
        return audio

    def get_latest_level(self) -> float:
        """Return current RMS level (0.0-1.0) for meter display."""
        with self._lock:
            if not self._frames:
                return 0.0
            latest = self._frames[-1]
        rms = float(np.sqrt(np.mean(latest ** 2)))
        return min(1.0, rms * AUDIO_LEVEL_SCALE)

    def _callback(self, indata, frames, time_info, status):
        with self._lock:
            self._frames.append(indata.copy())


# ---------------------------------------------------------------------------
# Transcription engine (Whisper + optional Vibe Code formatting)
# ---------------------------------------------------------------------------

class TranscriptionEngine:
    """Handles Whisper transcription and optional Vibe Code formatting."""

    def __init__(self, signals: SignalBridge):
        self._model_cache: dict = {}
        self._signals = signals

    def transcribe_async(self, audio_data, model_name: str, vibe_mode: bool):
        """Run transcription in a background thread."""
        thread = threading.Thread(
            target=self._run, args=(audio_data, model_name, vibe_mode),
            daemon=True,
        )
        thread.start()

    def _run(self, audio_data, model_name, vibe_mode):
        try:
            if model_name not in self._model_cache:
                self._signals.status_changed.emit(f"Loading '{model_name}' model...")
                self._model_cache[model_name] = whisper.load_model(model_name)
            model = self._model_cache[model_name]

            self._signals.status_changed.emit("Transcribing...")
            result = model.transcribe(audio_data, fp16=False)
            text = result["text"].strip()

            if not text:
                self._signals.transcription_done.emit("(no speech detected)")
                return

            if vibe_mode:
                self._signals.status_changed.emit("Formatting prompt...")
                text = self._format_prompt(text)

            self._signals.transcription_done.emit(text)
        except Exception as e:
            self._signals.transcription_error.emit(str(e))

    @staticmethod
    def _format_prompt(raw_text: str) -> str:
        try:
            client = OpenAI(
                api_key=os.environ.get("XAI_API_KEY"),
                base_url="https://api.x.ai/v1",
            )
            response = client.chat.completions.create(
                model=VIBE_API_MODEL,
                max_tokens=VIBE_MAX_TOKENS,
                messages=[
                    {"role": "system", "content": VIBE_SYSTEM_PROMPT},
                    {"role": "user", "content": raw_text},
                ],
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return raw_text


# ---------------------------------------------------------------------------
# Compact floating bar widget
# ---------------------------------------------------------------------------

class CompactBar(QWidget):
    """Floating compact recording bar with its own widgets."""

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.setObjectName("central")
        self.setGeometry(0, 0, *COMPACT_SIZE)
        self._build(theme)

    def _build(self, theme):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        self.pulse = PulseIndicator()
        self.pulse.set_theme(theme)
        layout.addWidget(self.pulse)

        self.rec_btn = QPushButton("REC")
        self.rec_btn.setObjectName("recordBtn")
        self.rec_btn.setFixedSize(60, 34)
        layout.addWidget(self.rec_btn)

        self.meter = AudioLevelMeter()
        self.meter.set_theme(theme)
        layout.addWidget(self.meter, 1)

        self.timer_label = QLabel("0:00")
        self.timer_label.setObjectName("timerLabel")
        self.timer_label.setFixedWidth(50)
        layout.addWidget(self.timer_label)

        self.copy_btn = QPushButton("\U0001f4cb")
        self.copy_btn.setFixedSize(34, 34)
        layout.addWidget(self.copy_btn)

        self.expand_btn = QPushButton("\u2b1c")
        self.expand_btn.setFixedSize(34, 34)
        layout.addWidget(self.expand_btn)

        self.setStyleSheet(build_stylesheet(theme))

    def sync_recording_state(self, recording: bool):
        """Update all compact widgets to match recording state."""
        self.rec_btn.setText("STOP" if recording else "REC")
        self.rec_btn.setObjectName("recordBtnActive" if recording else "recordBtn")
        self.rec_btn.setStyle(self.rec_btn.style())
        self.pulse.set_active(recording)
        if not recording:
            self.meter.set_level(0)

    def update_timer(self, text: str):
        self.timer_label.setText(text)

    def update_level(self, level: float):
        self.meter.set_level(level)

    def apply_theme(self, theme):
        self.pulse.set_theme(theme)
        self.meter.set_theme(theme)
        self.setStyleSheet(build_stylesheet(theme))


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------

class SpeechToTextApp(QMainWindow):
    def __init__(self, start_minimized=False):
        super().__init__()

        if not _DEPS_AVAILABLE:
            QMessageBox.critical(
                None, "Missing Dependencies",
                f"Required packages are missing:\n{_DEPS_ERROR}\n\n"
                "Install with:\npip install openai-whisper sounddevice numpy",
            )
            sys.exit(1)

        self._theme = DARK_THEME
        self._ptt_mode = False
        self._vibe_mode = False
        self._pressed_keys = set()
        self._global_ptt_active = False
        self._kb_listener = None
        self._record_start_time = 0.0
        self._expanded_size = QSize(*EXPANDED_SIZE)
        self._expanded_pos = None
        self._compact_bar = None

        # Core components
        self._recorder = AudioRecorder()
        self._signals = SignalBridge()
        self._engine = TranscriptionEngine(self._signals)

        # Connect signals
        self._signals.status_changed.connect(self._set_status)
        self._signals.transcription_done.connect(self._on_transcription_done)
        self._signals.transcription_error.connect(self._on_transcription_error)

        self._setup_window()
        self._build_ui()
        self._apply_theme()
        self._setup_tray()

        if _PYNPUT_AVAILABLE:
            self._start_kb_listener()

        # Timers
        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(REC_TIMER_MS)
        self._rec_timer.timeout.connect(self._update_timer)

        self._level_timer = QTimer(self)
        self._level_timer.setInterval(LEVEL_POLL_MS)
        self._level_timer.timeout.connect(self._poll_audio_level)

        # Show warnings for missing optional deps
        missing = []
        if not _PYNPUT_AVAILABLE:
            missing.append("pynput")
        if not _PYAUTOGUI_AVAILABLE:
            missing.append("pyautogui")
        if missing:
            self._set_status(f"Missing optional: {', '.join(missing)}")

        if start_minimized:
            self.hide()
        else:
            self.show()

    def _setup_window(self):
        self.setWindowTitle("Speech to Text")
        self.setMinimumSize(*MIN_EXPANDED_SIZE)
        self.resize(self._expanded_size)

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Top bar
        top_bar = QHBoxLayout()
        title = QLabel("Speech to Text")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        top_bar.addWidget(title)
        top_bar.addStretch()

        self._compact_btn = QPushButton("Compact")
        self._compact_btn.setFixedHeight(32)
        self._compact_btn.clicked.connect(self._toggle_compact)
        top_bar.addWidget(self._compact_btn)

        self._theme_btn = QPushButton()
        self._theme_btn.setObjectName("themeBtn")
        self._theme_btn.setFixedSize(36, 36)
        self._theme_btn.clicked.connect(self._toggle_theme)
        top_bar.addWidget(self._theme_btn)
        layout.addLayout(top_bar)

        # Recording controls
        rec_row = QHBoxLayout()
        rec_row.setSpacing(10)
        self._pulse = PulseIndicator()
        rec_row.addWidget(self._pulse)

        self._record_btn = QPushButton("Record")
        self._record_btn.setObjectName("recordBtn")
        self._record_btn.setFixedHeight(40)
        self._record_btn.clicked.connect(self._toggle_record)
        rec_row.addWidget(self._record_btn)

        self._timer_label = QLabel("0:00")
        self._timer_label.setObjectName("timerLabel")
        self._timer_label.setFixedWidth(60)
        self._timer_label.setAlignment(Qt.AlignCenter)
        rec_row.addWidget(self._timer_label)

        self._audio_meter = AudioLevelMeter()
        rec_row.addWidget(self._audio_meter, 1)
        layout.addLayout(rec_row)

        # Mode buttons
        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)

        self._ptt_btn = QPushButton("PTT")
        self._ptt_btn.setObjectName("pttBtn")
        self._ptt_btn.setFixedHeight(34)
        self._ptt_btn.clicked.connect(self._toggle_ptt)
        mode_row.addWidget(self._ptt_btn)

        self._vibe_btn = QPushButton("Vibe Code")
        self._vibe_btn.setObjectName("vibeBtn")
        self._vibe_btn.setFixedHeight(34)
        self._vibe_btn.clicked.connect(self._toggle_vibe)
        mode_row.addWidget(self._vibe_btn)

        mode_row.addStretch()
        mode_row.addWidget(QLabel("Model:"))
        self._model_combo = QComboBox()
        self._model_combo.addItems(WHISPER_MODELS)
        self._model_combo.setCurrentText(DEFAULT_MODEL)
        mode_row.addWidget(self._model_combo)
        layout.addLayout(mode_row)

        # Separator
        sep = QFrame()
        sep.setObjectName("separator")
        sep.setFrameShape(QFrame.HLine)
        layout.addWidget(sep)

        # Transcript area
        self._text_area = QPlainTextEdit()
        self._text_area.setReadOnly(True)
        self._text_area.setPlaceholderText(
            "Your transcription will appear here...\n\n"
            "Click Record or toggle PTT and hold Ctrl+Win to speak."
        )
        layout.addWidget(self._text_area, 1)

        # Bottom action bar
        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self._copy_btn = QPushButton("Copy")
        self._copy_btn.setFixedHeight(34)
        self._copy_btn.clicked.connect(self._copy_to_clipboard)
        action_row.addWidget(self._copy_btn)

        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setFixedHeight(34)
        self._clear_btn.clicked.connect(self._clear_text)
        action_row.addWidget(self._clear_btn)

        action_row.addStretch()
        self._status_label = QLabel("Ready")
        self._status_label.setObjectName("statusLabel")
        action_row.addWidget(self._status_label)
        layout.addLayout(action_row)

    # --- Theme ---

    def _toggle_theme(self):
        self._theme = LIGHT_THEME if self._theme["name"] == "dark" else DARK_THEME
        self._apply_theme()

    def _apply_theme(self):
        t = self._theme
        self.setStyleSheet(build_stylesheet(t))
        self._theme_btn.setText("\u2600" if t["name"] == "dark" else "\U0001f319")
        self._pulse.set_theme(t)
        self._audio_meter.set_theme(t)
        if hasattr(self, "_tray_icon") and self._tray_icon:
            self._tray_icon.setIcon(self._create_tray_pixmap_icon())
        if self._compact_bar:
            self._compact_bar.apply_theme(t)

    # --- Compact mode ---

    def _toggle_compact(self):
        if self._compact_bar:
            self._exit_compact()
        else:
            self._enter_compact()

    def _enter_compact(self):
        self._expanded_size = self.size()
        self._expanded_pos = self.pos()
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedSize(*COMPACT_SIZE)
        self.centralWidget().hide()

        self._compact_bar = CompactBar(self._theme, parent=self)
        self._compact_bar.rec_btn.clicked.connect(self._toggle_record)
        self._compact_bar.copy_btn.clicked.connect(self._copy_to_clipboard)
        self._compact_bar.expand_btn.clicked.connect(self._exit_compact)
        self._compact_bar.sync_recording_state(self._recorder.is_recording)
        self._compact_bar.show()
        self.show()

    def _exit_compact(self):
        if self._compact_bar:
            self._compact_bar.deleteLater()
            self._compact_bar = None
        self.setWindowFlags(Qt.Window)
        self.setMinimumSize(*MIN_EXPANDED_SIZE)
        self.setMaximumSize(16777215, 16777215)
        self.resize(self._expanded_size)
        if self._expanded_pos:
            self.move(self._expanded_pos)
        self.centralWidget().show()
        self._apply_theme()
        self.show()

    # --- System tray ---

    def _create_tray_pixmap_icon(self):
        pixmap = QPixmap(64, 64)
        pixmap.fill(QColor(self._theme["accent"]))
        return QIcon(pixmap)

    def _setup_tray(self):
        self._tray_icon = QSystemTrayIcon(self._create_tray_pixmap_icon(), self)
        self._tray_icon.setToolTip("Speech to Text")
        tray_menu = QMenu()
        show_action = QAction("Show", self)
        show_action.triggered.connect(self._tray_show)
        tray_menu.addAction(show_action)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._quit_app)
        tray_menu.addAction(quit_action)
        self._tray_icon.setContextMenu(tray_menu)
        self._tray_icon.activated.connect(self._on_tray_activated)
        self._tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self._tray_show()

    def _tray_show(self):
        if self._compact_bar:
            self.show()
        else:
            self.showNormal()
        self.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def _quit_app(self):
        if self._recorder.is_recording:
            self._recorder.stop()
        if self._kb_listener:
            self._kb_listener.stop()
        if self._tray_icon:
            self._tray_icon.hide()
        QApplication.quit()

    # --- PTT ---

    def _toggle_ptt(self):
        self._ptt_mode = not self._ptt_mode
        if self._ptt_mode:
            self._ptt_btn.setObjectName("pttBtnActive")
            self._set_status("PTT ON \u2014 hold Ctrl+Win to speak")
        else:
            self._ptt_btn.setObjectName("pttBtn")
            self._pressed_keys.clear()
            self._global_ptt_active = False
            self._set_status("Ready")
        self._ptt_btn.setStyle(self._ptt_btn.style())
        self._apply_theme()

    def _ptt_press(self):
        if not self._recorder.is_recording:
            self._start_recording()

    def _ptt_release(self):
        if self._recorder.is_recording:
            self._stop_recording()

    # --- Global keyboard PTT ---

    def _start_kb_listener(self):
        try:
            self._kb_listener = pynput_keyboard.Listener(
                on_press=self._on_global_key_press,
                on_release=self._on_global_key_release,
            )
            self._kb_listener.daemon = True
            self._kb_listener.start()
        except Exception:
            self._set_status("Global hotkey unavailable")

    @staticmethod
    def _is_super_key(key):
        return key in (
            pynput_keyboard.Key.cmd,
            pynput_keyboard.Key.cmd_l,
            pynput_keyboard.Key.cmd_r,
        )

    @staticmethod
    def _is_ctrl_key(key):
        return key in (
            pynput_keyboard.Key.ctrl,
            pynput_keyboard.Key.ctrl_l,
            pynput_keyboard.Key.ctrl_r,
        )

    def _on_global_key_press(self, key):
        if not self._ptt_mode:
            return
        self._pressed_keys.add(key)
        ctrl_held = any(self._is_ctrl_key(k) for k in self._pressed_keys)
        super_held = any(self._is_super_key(k) for k in self._pressed_keys)
        if ctrl_held and super_held and not self._global_ptt_active:
            self._global_ptt_active = True
            QTimer.singleShot(0, self._ptt_press)

    def _on_global_key_release(self, key):
        self._pressed_keys.discard(key)
        if self._global_ptt_active:
            ctrl_held = any(self._is_ctrl_key(k) for k in self._pressed_keys)
            super_held = any(self._is_super_key(k) for k in self._pressed_keys)
            if not (ctrl_held and super_held):
                self._global_ptt_active = False
                QTimer.singleShot(0, self._ptt_release)

    # --- Vibe Code ---

    def _toggle_vibe(self):
        if not _OPENAI_AVAILABLE:
            QMessageBox.warning(self, "Missing Dependency",
                                "Install with: pip install openai")
            return
        if not os.environ.get("XAI_API_KEY"):
            QMessageBox.warning(self, "API Key Missing",
                                "Set XAI_API_KEY environment variable.")
            return
        self._vibe_mode = not self._vibe_mode
        if self._vibe_mode:
            self._vibe_btn.setObjectName("vibeBtnActive")
            self._set_status("Vibe Code ON")
        else:
            self._vibe_btn.setObjectName("vibeBtn")
            self._set_status("Ready")
        self._vibe_btn.setStyle(self._vibe_btn.style())
        self._apply_theme()

    # --- Recording orchestration ---

    def _toggle_record(self):
        if self._recorder.is_recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self):
        try:
            self._recorder.start()
        except Exception as e:
            QMessageBox.critical(self, "Recording Error",
                                 f"Could not open microphone:\n{e}")
            return

        self._record_start_time = _time.time()
        self._sync_recording_ui(True)
        self._rec_timer.start()
        self._level_timer.start()
        self._set_status("Recording...")

    def _stop_recording(self):
        audio_data = self._recorder.stop()
        self._rec_timer.stop()
        self._level_timer.stop()
        self._sync_recording_ui(False)

        if audio_data is None:
            self._set_status("Recording too short")
            return

        # Read model name on main thread before spawning background thread
        model_name = self._model_combo.currentText()
        self._record_btn.setEnabled(False)
        self._set_status("Transcribing...")
        self._engine.transcribe_async(audio_data, model_name, self._vibe_mode)

    def _sync_recording_ui(self, recording: bool):
        """Update all recording-related UI in both expanded and compact modes."""
        self._record_btn.setText("Stop" if recording else "Record")
        self._record_btn.setObjectName("recordBtnActive" if recording else "recordBtn")
        self._record_btn.setStyle(self._record_btn.style())
        self._pulse.set_active(recording)
        if not recording:
            self._audio_meter.set_level(0)
        if self._compact_bar:
            self._compact_bar.sync_recording_state(recording)
        self._apply_theme()

    def _update_timer(self):
        elapsed = _time.time() - self._record_start_time
        text = f"{int(elapsed) // 60}:{int(elapsed) % 60:02d}"
        self._timer_label.setText(text)
        if self._compact_bar:
            self._compact_bar.update_timer(text)

    def _poll_audio_level(self):
        level = self._recorder.get_latest_level()
        self._audio_meter.set_level(level)
        if self._compact_bar:
            self._compact_bar.update_level(level)

    # --- Transcription callbacks ---

    def _on_transcription_done(self, text):
        self._record_btn.setEnabled(True)
        self._append_text(text)
        self._set_status("Done")
        self._timer_label.setText("0:00")
        if self._ptt_mode:
            self._auto_paste(text)

    def _on_transcription_error(self, error_msg):
        self._record_btn.setEnabled(True)
        self._set_status("Error")
        QMessageBox.critical(self, "Transcription Error", error_msg)

    # --- Auto-paste ---

    def _auto_paste(self, text):
        QApplication.clipboard().setText(text)
        if _PYAUTOGUI_AVAILABLE:
            QTimer.singleShot(PASTE_DELAY_MS, self._simulate_paste)
        else:
            self._set_status("Copied to clipboard")

    @staticmethod
    def _simulate_paste():
        try:
            pyautogui.hotkey("ctrl", "v")
        except Exception:
            pass

    # --- Clipboard / text area ---

    def _copy_to_clipboard(self):
        text = self._text_area.toPlainText()
        if not text.strip():
            return
        QApplication.clipboard().setText(text)
        self._set_status("Copied to clipboard")
        QTimer.singleShot(STATUS_RESET_MS, lambda: self._set_status("Ready"))

    def _clear_text(self):
        self._text_area.clear()
        self._set_status("Ready")

    def _append_text(self, text):
        if self._text_area.toPlainText().strip():
            self._text_area.appendPlainText("")
        self._text_area.appendPlainText(text)

    def _set_status(self, msg):
        self._status_label.setText(msg)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    start_minimized = "--minimized" in sys.argv

    app = QApplication(sys.argv)
    app.setApplicationName("Speech to Text")
    app.setQuitOnLastWindowClosed(False)

    window = SpeechToTextApp(start_minimized=start_minimized)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
