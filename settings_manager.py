# ==========================================
# AURA - Settings Manager
# Persistent settings with JSON file
# ==========================================

import json
import os
from pathlib import Path
from typing import Any, Optional

from config import SETTINGS_FILE, PROFILES_DIR
from logger_setup import logger


class SettingsManager:
    """Manages application settings with file persistence."""

    DEFAULTS = {
        "dwell_time": 3.0,
        "yaw_sensitivity": 1800,
        "pitch_sensitivity": 2500,
        "cursor_speed": 1.0,
        "language": "ar",
        "audio_enabled": True,
        "auto_start": False,
        "fullscreen": True,
        "debug_window": True,
        "onnx_enabled": True,
        "l2cs_frame_skip": 2,
        "blink_tolerance": 0.4,
        "zone_anchor_enabled": True,
        "cooldown_toggle": 5.0,
        "cooldown_action": 5.0,
        "cooldown_arrow": 0.5,
        "cooldown_nav": 1.5,
    }

    def __init__(self, filepath: str = SETTINGS_FILE):
        self.filepath = filepath
        self._settings = dict(self.DEFAULTS)
        self._load()

    def _load(self):
        """Load settings from file."""
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    self._settings.update(loaded)
                logger.info(f"💾 Settings loaded from {self.filepath}")
        except Exception as e:
            logger.warning(f"Failed to load settings: {e}")
            self._save()  # Create default file

    def save(self):
        """Save settings to file."""
        try:
            os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=2, ensure_ascii=False)
            logger.info("💾 Settings saved")
        except Exception as e:
            logger.error(f"Failed to save settings: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        """Get a setting value."""
        return self._settings.get(key, default or self.DEFAULTS.get(key))

    def set(self, key: str, value: Any):
        """Set a setting value."""
        self._settings[key] = value
        self.save()

    def update(self, values: dict):
        """Update multiple settings."""
        self._settings.update(values)
        self.save()

    def get_all(self) -> dict:
        """Get all settings."""
        return dict(self._settings)

    def reset_to_defaults(self):
        """Reset all settings to defaults."""
        self._settings = dict(self.DEFAULTS)
        self.save()
        logger.info("🔄 Settings reset to defaults")

    def get_profile_settings(self, profile_name: str) -> dict:
        """Get settings for a specific profile."""
        profile_file = Path(PROFILES_DIR) / f"{profile_name}_settings.json"
        if profile_file.exists():
            try:
                with open(profile_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return dict(self.DEFAULTS)

    def save_profile_settings(self, profile_name: str, settings: dict):
        """Save settings for a specific profile."""
        profile_file = Path(PROFILES_DIR) / f"{profile_name}_settings.json"
        os.makedirs(PROFILES_DIR, exist_ok=True)
        with open(profile_file, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)


# Global instance
_settings_manager = SettingsManager()


def get_settings() -> SettingsManager:
    """Get global settings manager instance."""
    return _settings_manager
