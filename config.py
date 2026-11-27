# ==========================================
# AURA - Eye Tracking Control Hub v3.1 PRO
# Global Configuration & Constants
# Auto-Screen Detection + DPI Fix + Neon Glassmorphism Theme
# ==========================================

import os
import tkinter as tk
from pathlib import Path
import ctypes

# ─── DPI Fix (MUST be first before any tkinter window) ─────────────────────
import ctypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass

# ─── Base Paths ────────────────────────────────────────────────────────────
BASE_DIR = Path(os.path.dirname(os.path.abspath(__file__))).resolve()
MODELS_DIR = BASE_DIR / "models"
ICONS_DIR = BASE_DIR / "icons"
ASSETS_DIR = BASE_DIR / "assets"
LOGS_DIR = BASE_DIR / "logs"
STATE_DIR = ASSETS_DIR / "state"
CALIBRATION_DIR = ASSETS_DIR / "calibration"
ANALYTICS_DIR = ASSETS_DIR / "analytics"
PROFILES_DIR = ASSETS_DIR / "profiles"
LOCALES_DIR = ASSETS_DIR / "locales"

for d in [MODELS_DIR, ICONS_DIR, ASSETS_DIR, LOGS_DIR, STATE_DIR, CALIBRATION_DIR, ANALYTICS_DIR, PROFILES_DIR, LOCALES_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ─── Auto Screen Detection (with DPI fix) ─────────────────────────────────
def get_screen_size():
    try:
        # استخدام Windows API للحصول على الأبعاد الدقيقة متضمنة الـ DPI
        user32 = ctypes.windll.user32
        user32.SetProcessDPIAware()
        w = user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(1)
        return w, h
    except Exception:
        # حل بديل عبر tkinter لو الطريقة الأولى فشلت
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        w = root.winfo_screenwidth()
        h = root.winfo_screenheight()
        root.destroy()
        return w, h

# تفعيل الدالة لضبط المقاسات تلقائياً
SCREEN_WIDTH, SCREEN_HEIGHT = get_screen_size()

CENTER_X = SCREEN_WIDTH // 2
CENTER_Y = SCREEN_HEIGHT // 2

# (احذفي السطرين القدام دول اللي كانوا 1920 و 1080)

# ─── DPI Scaling Factor ────────────────────────────────────────────────────
# Calculate actual scaling factor
try:
    import ctypes
    hdc = ctypes.windll.user32.GetDC(0)
    dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
    ctypes.windll.user32.ReleaseDC(0, hdc)
    DPI_SCALE = dpi / 96.0  # 96 is default DPI
except Exception:
    DPI_SCALE = 1.0

# Force DPI scale to 1.0 for consistent sizing (ignore Windows scaling)
DPI_SCALE = 1.0

# ─── Camera Settings ────────────────────────────────────────────────────────
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FLIP = 1
TARGET_FPS = 30
FRAME_DELAY = 1 / TARGET_FPS

CAMERA_WATCHDOG_TIMEOUT = 2.0
CAMERA_RESTART_DELAY = 1.5
CAMERA_MAX_RESTART_ATTEMPTS = 5

# ─── Model Paths ────────────────────────────────────────────────────────────
L2CS_WEIGHTS_PATH = str(MODELS_DIR / "L2CSNet_gaze360.pkl")
ONNX_MODEL_PATH = str(MODELS_DIR / "L2CSNet_gaze360.onnx")
USE_ONNX = False

# ─── Calibration Persistence ────────────────────────────────────────────────
CALIBRATION_FILE = str(CALIBRATION_DIR / "user_calibration.json")
CALIBRATION_POINTS = [
    ("cal_tl", 0.10, 0.15), ("cal_tr", 0.90, 0.15),
    ("cal_c", 0.50, 0.50),
    ("cal_bl", 0.10, 0.85), ("cal_br", 0.90, 0.85),
]
CALIBRATION_SAMPLES = 30

# ─── Gaze Processing ────────────────────────────────────────────────────────
BUFFER_SIZE = 3
# 🔧 خفض الحساسيات لتتناسب مع زوايا MediaPipe (كانت 1200,1800)
YAW_SENSITIVITY = 800
PITCH_SENSITIVITY = 1000

# ─── Head-Pose / Gaze Fusion Weights ────────────────────────────────────────
HEAD_YAW_WEIGHT = 0.35
HEAD_PITCH_WEIGHT = 0.35

# ─── Angular Dead Zone ──────────────────────────────────────────────────────
DEAD_ZONE_YAW_DEG = 0.0
DEAD_ZONE_PITCH_DEG = 0.0

# ─── Zone Anchor (cursor lock during dwell) ─────────────────────────────────
ZONE_ANCHOR_ENABLED = False
ZONE_ANCHOR_RAMP_S = 0.05

# ─── Dwell-Time Settings ────────────────────────────────────────────────────
ZONE_DWELL = {
    "sos": 3.0, "pain": 1.5, "light": 3.0, "door": 3.0,
    "water": 3.0, "toilet": 3.0, "sleep": 3.0, "curtain": 3.0, "call": 3.0,
    "up": 1.0, "down": 1.0, "left": 1.0, "right": 1.0,
    "ch_up": 1.0, "ch_down": 1.0, "vol_up": 1.0, "vol_down": 1.0,
    "cal_tl": 2.0, "cal_tr": 2.0, "cal_bl": 2.0, "cal_br": 2.0, "cal_c": 2.0,
}
DEFAULT_DWELL = 3.0

# ─── Per-Zone Cooldown ──────────────────────────────────────────────────────
COOLDOWN_TOGGLE = 5.0
COOLDOWN_ACTION = 5.0
COOLDOWN_ARROW = 0.5
COOLDOWN_NAV = 1.5

ZONE_COOLDOWN = {
    "light": COOLDOWN_TOGGLE, "door": COOLDOWN_TOGGLE, "sos": COOLDOWN_ACTION,
    "water": COOLDOWN_ACTION, "toilet": COOLDOWN_ACTION, "pain": COOLDOWN_ACTION,
    "ac": COOLDOWN_NAV, "tv": COOLDOWN_NAV, "sleep": COOLDOWN_NAV, "curtain": COOLDOWN_TOGGLE, "call": COOLDOWN_ACTION,
    "up": COOLDOWN_ARROW, "down": COOLDOWN_ARROW, "back": COOLDOWN_NAV,
    "left": COOLDOWN_ARROW, "right": COOLDOWN_ARROW, "wake": COOLDOWN_NAV,
}
DEFAULT_COOLDOWN = COOLDOWN_TOGGLE

# ─── Sub-screen Idle Timeout ─────────────────────────────────────────────────
SUB_SCREEN_TIMEOUT = 5 * 60  # 5 minutes auto-return to main

# ─── LED Indicator ───────────────────────────────────────────────────────────
LED_VISIBLE_SEC = 3.0

# ─── UI ──────────────────────────────────────────────────────────────────────
UI_REFRESH_MS = 16
FULLSCREEN = False
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
ESCAPE_KEY = "<Escape>"

# ─── Smoothing ───────────────────────────────────────────────────────────────
EMA_ALPHA = 0.85

# ─── Neon Glassmorphism Theme Colors ───────────────────────────────────────
COLORS = {
    "bg_dark": "#050914",
    "panel_bg": "#0B1320",
    "border": "#1E3A5F",
    "accent": "#00D4FF",
    "text_primary": "#FFFFFF",
    "text_secondary": "#94A3B8",
    "success": "#00FF00",
    "warning": "#FFB300",
    "danger": "#FF0000",
    "sleep_bg": "#050914",
    "dwell_highlight": "#00D4FF",
    "cooldown_dim": "#1A2332",
    "status_l2cs": "#00FF88",
    "status_mp": "#FFB300",
    "status_none": "#FF3333",
    "cal_point": "#00FFFF",
    "cal_active": "#FF00FF",
    "cal_done": "#00FF00",
    "light_on": "#FCD34D",
    "door_color": "#F59E0B",
    "sos_color": "#EF4444",
    "water_color": "#22D3EE",
    "toilet_color": "#A855F7",
    "pain_color": "#D97706",
    "sleep_color": "#6366F1",
    "curtain_color": "#10B981",
    "call_color": "#14B8A6",
    "ac_color": "#38BDF8",
    "tv_color": "#FB923C",
}

# ─── Device Defaults ─────────────────────────────────────────────────────────
AC_TEMP_MIN = 16
AC_TEMP_MAX = 30
AC_TEMP_DEFAULT = 23
TV_VOL_MIN = 0
TV_VOL_MAX = 100
TV_VOL_DEFAULT = 15
TV_CH_DEFAULT = 1

# ─── Device State Persistence ───────────────────────────────────────────────
DEVICE_STATE_FILE = str(STATE_DIR / "device_state.json")

# ─── MQTT Settings ───────────────────────────────────────────────────────────
ENABLE_MQTT = False

MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_KEEPALIVE = 60
MQTT_QOS = 1
MQTT_CLIENT_ID = "AURA_Hub_v3"

MQTT_USE_TLS = False
MQTT_TLS_CA_CERTS = None
MQTT_TLS_CERTFILE = None
MQTT_TLS_KEYFILE = None
MQTT_TLS_INSECURE = False

MQTT_USERNAME = None  
MQTT_PASSWORD = None

MQTT_TOPICS = {
    "light": "aura/home/light", "door": "aura/home/door",
    "ac_temp": "aura/home/ac/temperature", "tv_ch": "aura/home/tv/channel",
    "tv_vol": "aura/home/tv/volume", "alert": "aura/home/alert",
    "request": "aura/home/request", "system": "aura/system/status",
    "analytics": "aura/analytics/event",
}

# ─── Analytics ───────────────────────────────────────────────────────────────
ANALYTICS_MAX_EVENTS = 5000
ANALYTICS_EXPORT_DIR = str(ANALYTICS_DIR)

# ─── Memory Management ────────────────────────────────────────────────────────
GC_COLLECTION_INTERVAL = 3600
RAM_MONITOR_INTERVAL = 300
RAM_WARNING_THRESHOLD_MB = 500
RAM_CRITICAL_THRESHOLD_MB = 800

# ─── Audio Feedback ──────────────────────────────────────────────────────────
AUDIO_ENABLED = True
AUDIO_CLICK_PATH = str(ASSETS_DIR / "click.wav")
AUDIO_SOS_PATH = str(ASSETS_DIR / "sos_alert.wav")

# ─── Blink Tolerance ─────────────────────────────────────────────────────────
BLINK_TOLERANCE_SEC = 0.4

# ─── Frame Skipping for L2CS ─────────────────────────────────────────────────
L2CS_FRAME_SKIP = 1

# ─── Settings File ───────────────────────────────────────────────────────────
SETTINGS_FILE = str(ASSETS_DIR / "settings.json")