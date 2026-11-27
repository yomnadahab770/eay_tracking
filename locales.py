# ==========================================
# AURA - Localization System (i18n)
# Arabic / English support
# Toast notifications in ENGLISH only
# ==========================================

import json
import os
from pathlib import Path

from config import LOCALES_DIR
from logger_setup import logger

# Default translations
DEFAULT_LOCALE = "ar"

TRANSLATIONS = {
    "ar": {
        # Main screen icons — NO text, just emoji (handled in ui_screens.py)
        "light": "",
        "door": "",
        "sos": "",
        "water": "",
        "toilet": "",
        "pain": "",
        "sleep": "",
        "curtain": "",
        "call": "",
        # Panels
        "ac": "المكيف",
        "tv": "التلفاز",
        "ac_temp": "درجة الحرارة",
        "tv_channel": "القناة",
        "tv_volume": "الصوت",
        # Buttons
        "up": "▲",
        "down": "▼",
        "left": "◀",
        "right": "▶",
        "back": "⮌",
        "ch_up": "▲",
        "ch_down": "▼",
        "vol_up": "▶",
        "vol_down": "◀",
        # Status
        "status_online": "متصل",
        "status_offline": "غير متصل",
        "face_detected": "تم اكتشاف الوجه",
        "face_not_detected": "لم يتم اكتشاف الوجه",
        # Sleep
        "sleep_mode": "وضع النوم",
        "sleep_wake_hint": "انظر للمنتصف لـ 3 ثوانٍ للاستيقاظ",
        # Calibration
        "calibration_title": "المعايرة",
        "calibration_hint": "انظر إلى النقطة الحمراء وثبت نظرك",
        "calibration_recording": "جاري التسجيل...",
        "calibration_complete": "Calibration Complete",  # ENGLISH
        # Settings
        "settings": "الإعدادات",
        "dwell_time": "وقت التركيز",
        "sensitivity": "الحساسية",
        "yaw_sens": "حساسية الاتجاه الأفقي",
        "pitch_sens": "حساسية الاتجاه الرأسي",
        "cursor_speed": "سرعة المؤشر",
        "language": "اللغة",
        "save": "حفظ",
        "cancel": "إلغاء",
        # Notifications — ALL ENGLISH
        "request_sent": "Request sent successfully",
        "sos_sent": "Emergency alert sent",
        "command_executed": "Command executed",
        "settings_saved": "Settings saved",
        # Profile
        "select_profile": "اختر المستخدم",
        "new_profile": "مستخدم جديد",
        "profile_name": "اسم المستخدم",
        # Misc
        "loading": "جاري التحميل...",
        "please_wait": "يرجى الانتظار",
        "exit": "خروج",
        "version": "الإصدار",
    },
    "en": {
        "light": "",
        "door": "",
        "sos": "",
        "water": "",
        "toilet": "",
        "pain": "",
        "sleep": "",
        "curtain": "",
        "call": "",
        "ac": "AC",
        "tv": "TV",
        "ac_temp": "Temperature",
        "tv_channel": "Channel",
        "tv_volume": "Volume",
        "up": "▲",
        "down": "▼",
        "left": "◀",
        "right": "▶",
        "back": "⮌",
        "ch_up": "▲",
        "ch_down": "▼",
        "vol_up": "▶",
        "vol_down": "◀",
        "status_online": "Online",
        "status_offline": "Offline",
        "face_detected": "Face Detected",
        "face_not_detected": "Face Not Detected",
        "sleep_mode": "Sleep Mode",
        "sleep_wake_hint": "Look at center for 3 seconds to wake",
        "calibration_title": "Calibration",
        "calibration_hint": "Look at the red dot and hold your gaze",
        "calibration_recording": "Recording...",
        "calibration_complete": "Calibration Complete",
        "settings": "Settings",
        "dwell_time": "Dwell Time",
        "sensitivity": "Sensitivity",
        "yaw_sens": "Yaw Sensitivity",
        "pitch_sens": "Pitch Sensitivity",
        "cursor_speed": "Cursor Speed",
        "language": "Language",
        "save": "Save",
        "cancel": "Cancel",
        "request_sent": "Request sent successfully",
        "sos_sent": "Emergency alert sent",
        "command_executed": "Command executed",
        "settings_saved": "Settings saved",
        "select_profile": "Select User",
        "new_profile": "New User",
        "profile_name": "User Name",
        "loading": "Loading...",
        "please_wait": "Please wait",
        "exit": "Exit",
        "version": "Version",
    }
}


class Localization:
    """Localization manager with file persistence."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._current_locale = DEFAULT_LOCALE
            cls._instance._load_from_file()
        return cls._instance

    def _load_from_file(self):
        try:
            locale_file = Path(LOCALES_DIR) / "current_locale.json"
            if locale_file.exists():
                with open(locale_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._current_locale = data.get("locale", DEFAULT_LOCALE)
        except Exception as e:
            logger.warning(f"Failed to load locale: {e}")

    def _save_to_file(self):
        try:
            locale_file = Path(LOCALES_DIR) / "current_locale.json"
            with open(locale_file, "w", encoding="utf-8") as f:
                json.dump({"locale": self._current_locale}, f)
        except Exception as e:
            logger.warning(f"Failed to save locale: {e}")

    def set_locale(self, locale: str):
        if locale in TRANSLATIONS:
            self._current_locale = locale
            self._save_to_file()
            logger.info(f"🌐 Locale changed to: {locale}")

    def get_locale(self) -> str:
        return self._current_locale

    def t(self, key: str, default: str = None) -> str:
        """Translate a key."""
        locale_dict = TRANSLATIONS.get(self._current_locale, TRANSLATIONS["ar"])
        return locale_dict.get(key, default or key)

    def get_available_locales(self) -> list:
        return list(TRANSLATIONS.keys())


# Global instance
_i18n = Localization()


def t(key: str, default: str = None) -> str:
    """Quick translation function."""
    return _i18n.t(key, default)


def set_locale(locale: str):
    _i18n.set_locale(locale)


def get_locale() -> str:
    return _i18n.get_locale()