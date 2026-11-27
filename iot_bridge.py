# ==========================================
# AURA - Eye Tracking Control Hub  v3.1 PRO
# IoT Bridge — Store & Forward + TLS + State Persistence + Pydantic Validation
# Production-grade: Thread-safe, encrypted, offline-capable, multi-user
# ==========================================

import json
import os
import time
import threading
import queue
import ssl
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

from config import (
    AC_TEMP_MIN, AC_TEMP_MAX,
    TV_VOL_MIN, TV_VOL_MAX,
    MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE, MQTT_QOS,
    MQTT_CLIENT_ID, MQTT_TOPICS,
    MQTT_USE_TLS, MQTT_TLS_CA_CERTS, MQTT_TLS_CERTFILE, MQTT_TLS_KEYFILE, MQTT_TLS_INSECURE,
    MQTT_USERNAME, MQTT_PASSWORD,
    ANALYTICS_MAX_EVENTS, ANALYTICS_EXPORT_DIR,
    DEVICE_STATE_FILE,
    PROFILES_DIR,
    AUDIO_ENABLED, AUDIO_CLICK_PATH, AUDIO_SOS_PATH,
)
from logger_setup import logger
from data_validation import (
    validate_light_command, validate_ac_command,
    validate_tv_command, validate_alert_command, validate_request_command
)

try:
    import paho.mqtt.client as mqtt
    _MQTT_AVAILABLE = True
except ImportError:
    _MQTT_AVAILABLE = False
    logger.warning("paho-mqtt not installed → MQTT features disabled. Install: pip install paho-mqtt")

# Audio feedback
try:
    import pygame
    _PYGAME_AVAILABLE = True
    pygame.mixer.init()
    logger.info("✅ Pygame audio initialized")
except ImportError:
    _PYGAME_AVAILABLE = False
    logger.warning("pygame not installed. Audio feedback disabled. Install: pip install pygame")


# ─── Device State Persistence ──────────────────────────────────────────────

class StatePersistence:
    """Saves and restores device states to JSON file."""
    def __init__(self, filepath: str = DEVICE_STATE_FILE):
        self.filepath = filepath
        self._lock = threading.Lock()
        self._state = self._load()

    def _load(self) -> dict:
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, "r", encoding="utf-8") as f:
                    state = json.load(f)
                logger.info(f"📂 Device state loaded from {self.filepath}")
                return state
        except Exception as e:
            logger.error(f"Failed to load device state: {e}")
        return {}

    def save(self, state: dict) -> None:
        with self._lock:
            try:
                self._state.update(state)
                temp_path = self.filepath + ".tmp"
                with open(temp_path, "w", encoding="utf-8") as f:
                    json.dump(self._state, f, indent=2, ensure_ascii=False)
                os.replace(temp_path, self.filepath)
                logger.debug(f"💾 Device state saved: {state}")
            except Exception as e:
                logger.error(f"Failed to save device state: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._state.get(key, default)

    def get_all(self) -> dict:
        with self._lock:
            return dict(self._state)


# ─── Multi-User Profile Manager ────────────────────────────────────────────

class ProfileManager:
    """Manages multiple user profiles with separate calibration and state."""

    def __init__(self, profiles_dir: str = PROFILES_DIR):
        self.profiles_dir = Path(profiles_dir)
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self._current_profile = "default"
        self._load_current_profile()

    def _load_current_profile(self):
        current_file = self.profiles_dir / "current_profile.json"
        if current_file.exists():
            try:
                with open(current_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._current_profile = data.get("profile", "default")
            except Exception:
                pass

    def _save_current_profile(self):
        current_file = self.profiles_dir / "current_profile.json"
        with open(current_file, "w", encoding="utf-8") as f:
            json.dump({"profile": self._current_profile}, f)

    def set_profile(self, profile_name: str):
        self._current_profile = profile_name
        self._save_current_profile()
        logger.info(f"👤 Profile switched to: {profile_name}")

    def get_profile(self) -> str:
        return self._current_profile

    def get_calibration_path(self) -> str:
        return str(self.profiles_dir / f"{self._current_profile}_calibration.json")

    def get_state_path(self) -> str:
        return str(self.profiles_dir / f"{self._current_profile}_state.json")

    def list_profiles(self) -> list:
        profiles = []
        for f in self.profiles_dir.glob("*_calibration.json"):
            profiles.append(f.stem.replace("_calibration", ""))
        return profiles if profiles else ["default"]

    def create_profile(self, profile_name: str):
        cal_path = self.profiles_dir / f"{profile_name}_calibration.json"
        state_path = self.profiles_dir / f"{profile_name}_state.json"
        if not cal_path.exists():
            with open(cal_path, "w", encoding="utf-8") as f:
                json.dump({}, f)
        if not state_path.exists():
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump({"light_state": False, "door_state": False, "ac_temp": 23, "tv_channel": 1, "tv_volume": 15}, f)
        logger.info(f"👤 Created new profile: {profile_name}")


# ─── MQTT Client with Store & Forward ──────────────────────────────────────

class _MQTTClient:
    def __init__(self):
        self._connected = False
        self._client: Optional[mqtt.Client] = None
        self._lock = threading.Lock()
        self._offline_queue: queue.Queue = queue.Queue(maxsize=1000)
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 10
        self._reconnect_timer: Optional[threading.Timer] = None
        self._forward_thread: Optional[threading.Thread] = None
        self._shutdown = False

        if not _MQTT_AVAILABLE:
            logger.warning("MQTT unavailable — running in offline mode")
            return

        self._client = mqtt.Client(client_id=MQTT_CLIENT_ID, clean_session=True)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_publish = self._on_publish

        if MQTT_USERNAME and MQTT_PASSWORD:
            self._client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
            logger.info("🔐 MQTT authentication enabled")

        if MQTT_USE_TLS:
            try:
                tls_context = ssl.create_default_context()
                if MQTT_TLS_CA_CERTS:
                    tls_context.load_verify_locations(MQTT_TLS_CA_CERTS)
                if MQTT_TLS_CERTFILE and MQTT_TLS_KEYFILE:
                    tls_context.load_cert_chain(MQTT_TLS_CERTFILE, MQTT_TLS_KEYFILE)
                if MQTT_TLS_INSECURE:
                    tls_context.check_hostname = False
                self._client.tls_set_context(tls_context)
                logger.info("🔒 MQTT TLS encryption enabled")
            except Exception as e:
                logger.error(f"MQTT TLS setup failed: {e}")

        self._connect()
        self._forward_thread = threading.Thread(target=self._forward_loop, daemon=True)
        self._forward_thread.start()

    def _connect(self):
        if self._shutdown:
            return
        try:
            self._client.connect(MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE)
            self._client.loop_start()
            logger.info(f"🔌 MQTT connecting → {MQTT_BROKER}:{MQTT_PORT}")
        except Exception as e:
            self._reconnect_attempts += 1
            if self._reconnect_attempts <= self._max_reconnect_attempts:
                delay = min(2 ** self._reconnect_attempts, 60)
                logger.warning(f"MQTT connect failed (attempt {self._reconnect_attempts}): {e}. Retrying in {delay}s...")
                self._reconnect_timer = threading.Timer(delay, self._connect)
                self._reconnect_timer.start()
            else:
                logger.error(f"MQTT max reconnect attempts ({self._max_reconnect_attempts}) reached. Running offline.")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            with self._lock:
                self._connected = True
                self._reconnect_attempts = 0
            logger.info("✅ MQTT broker connected")
            self.publish(MQTT_TOPICS.get("system", "aura/system/status"), {
                "status": "online",
                "client_id": MQTT_CLIENT_ID,
                "timestamp": time.time(),
                "version": "3.1",
            })
            self._flush_offline_queue()
        else:
            logger.error(f"MQTT connect error rc={rc}")

    def _on_disconnect(self, client, userdata, rc):
        with self._lock:
            self._connected = False
        if rc != 0:
            logger.warning(f"⚠️ MQTT unexpected disconnect (rc={rc}) — auto-reconnecting...")
        else:
            logger.info("MQTT disconnected gracefully")

    def _on_publish(self, client, userdata, mid):
        logger.debug(f"MQTT message {mid} published")

    def publish(self, topic: str, payload: Any, priority: bool = False) -> bool:
        if isinstance(payload, dict):
            payload_str = json.dumps(payload)
        else:
            payload_str = str(payload)

        with self._lock:
            connected = self._connected

        if self._client and connected:
            try:
                result = self._client.publish(topic, payload_str, qos=MQTT_QOS)
                if result.rc == 0:
                    logger.debug(f"📤 MQTT published to {topic}")
                    return True
                else:
                    logger.warning(f"MQTT publish failed rc={result.rc}")
            except Exception as e:
                logger.error(f"MQTT publish error: {e}")

        if priority or self._is_critical_topic(topic):
            try:
                self._offline_queue.put_nowait({"topic": topic, "payload": payload_str, "timestamp": time.time()})
                logger.info(f"💾 Message stored for retry: {topic}")
            except queue.Full:
                logger.error(f"Offline queue full! Dropping message: {topic}")
        else:
            logger.debug(f"Message dropped (non-critical, offline): {topic}")

        return False

    def _is_critical_topic(self, topic: str) -> bool:
        critical_topics = [MQTT_TOPICS.get("alert"), MQTT_TOPICS.get("request")]
        return any(ct and ct in topic for ct in critical_topics if ct)

    def _flush_offline_queue(self):
        sent = 0
        failed = 0
        while not self._offline_queue.empty():
            try:
                msg = self._offline_queue.get_nowait()
                if time.time() - msg["timestamp"] > 86400:
                    continue
                result = self._client.publish(msg["topic"], msg["payload"], qos=MQTT_QOS)
                if result.rc == 0:
                    sent += 1
                else:
                    self._offline_queue.put(msg)
                    failed += 1
                    break
            except Exception as e:
                logger.error(f"Error flushing offline queue: {e}")
                break
        if sent > 0:
            logger.info(f"📤 Flushed {sent} offline messages to MQTT")
        if failed > 0:
            logger.warning(f"{failed} messages remain in offline queue")

    def _forward_loop(self):
        while not self._shutdown:
            try:
                with self._lock:
                    connected = self._connected
                if connected and not self._offline_queue.empty():
                    self._flush_offline_queue()
                time.sleep(5.0)
            except Exception as e:
                logger.error(f"Forward loop error: {e}")
                time.sleep(10.0)

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    def get_queue_size(self) -> int:
        return self._offline_queue.qsize()

    def shutdown(self):
        self._shutdown = True
        if self._reconnect_timer:
            self._reconnect_timer.cancel()
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
        logger.info("MQTT client shutdown complete")


# ─── Audio Feedback Manager ──────────────────────────────────────────────────

class AudioFeedback:
    """Manages audio feedback for user actions."""

    def __init__(self):
        self._enabled = AUDIO_ENABLED and _PYGAME_AVAILABLE
        self._click_sound = None
        self._sos_sound = None
        if self._enabled:
            try:
                if os.path.exists(AUDIO_CLICK_PATH):
                    self._click_sound = pygame.mixer.Sound(AUDIO_CLICK_PATH)
                if os.path.exists(AUDIO_SOS_PATH):
                    self._sos_sound = pygame.mixer.Sound(AUDIO_SOS_PATH)
            except Exception as e:
                logger.warning(f"Failed to load audio: {e}")
                self._enabled = False

    def play_click(self):
        if self._enabled and self._click_sound:
            try:
                self._click_sound.play()
            except Exception as e:
                logger.debug(f"Audio click error: {e}")

    def play_sos(self):
        if self._enabled and self._sos_sound:
            try:
                self._sos_sound.play()
            except Exception as e:
                logger.debug(f"Audio SOS error: {e}")

    def play_beep(self):
        if self._enabled:
            try:
                pygame.mixer.Sound(buffer=self._generate_beep()).play()
            except Exception as e:
                logger.debug(f"Audio beep error: {e}")

    @staticmethod
    def _generate_beep(duration_ms=100, frequency=1000):
        """Generate a simple beep sound."""
        import numpy as np
        sample_rate = 44100
        t = np.linspace(0, duration_ms / 1000, int(sample_rate * duration_ms / 1000), False)
        wave = np.sin(2 * np.pi * frequency * t) * 32767
        wave = wave.astype(np.int16)
        # Convert to stereo
        stereo = np.column_stack((wave, wave))
        return stereo.tobytes()


# ─── Event Logger ──────────────────────────────────────────────────────────

class EventLogger:
    CATEGORIES = {
        "sos": "action", "water": "action", "toilet": "action", "pain": "action",
        "light": "toggle", "door": "toggle", "ac": "nav", "tv": "nav",
        "sleep": "nav", "back": "nav", "up": "action", "down": "action",
        "left": "action", "right": "action", "curtain": "toggle", "call": "action",
    }

    def __init__(self, mqtt_client: Optional[_MQTTClient] = None):
        self._log: list[dict] = []
        self._mqtt = mqtt_client
        self._lock = threading.Lock()
        os.makedirs(ANALYTICS_EXPORT_DIR, exist_ok=True)

    def record(self, zone: str, detail: str, value=None, category: Optional[str] = None) -> dict:
        now = time.time()
        event = {
            "timestamp": datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S"),
            "unix_time": round(now, 3),
            "category": category or self.CATEGORIES.get(zone, "other"),
            "zone": zone, "detail": detail, "value": value,
        }
        with self._lock:
            self._log.append(event)
            if len(self._log) > ANALYTICS_MAX_EVENTS:
                self._log = self._log[-ANALYTICS_MAX_EVENTS:]

        if self._mqtt:
            topic = MQTT_TOPICS.get("analytics", "aura/analytics/event")
            threading.Thread(target=self._mqtt.publish, args=(topic, event), daemon=True).start()

        logger.info(f"[EVENT] {event['timestamp']} | {detail}" + (f" → {value}" if value is not None else ""))
        return event

    def get_summary(self) -> dict:
        with self._lock:
            if not self._log:
                return {"total_events": 0}
            counts: dict[str, int] = {}
            for ev in self._log:
                counts[ev["zone"]] = counts.get(ev["zone"], 0) + 1
            return {
                "total_events": len(self._log),
                "session_start": self._log[0]["timestamp"],
                "session_end": self._log[-1]["timestamp"],
                "counts": counts,
            }

    def export_json(self, filename: Optional[str] = None) -> str:
        if filename is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(ANALYTICS_EXPORT_DIR, f"aura_log_{ts}.json")
        with self._lock:
            data = {"summary": self.get_summary(), "events": list(self._log)}
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info(f"📊 Analytics exported → {filename}")
        return filename


# ─── Device Controller with State Persistence + Validation ───────────────

class DeviceController:
    def __init__(self, profile_manager: Optional[ProfileManager] = None):
        self._profile = profile_manager or ProfileManager()
        self._state = StatePersistence(self._profile.get_state_path())
        self._audio = AudioFeedback()

        self.light_state = self._state.get("light_state", False)
        self.door_state = self._state.get("door_state", False)
        self.ac_temp = self._state.get("ac_temp", 23)
        self.tv_channel = self._state.get("tv_channel", 1)
        self.tv_volume = self._state.get("tv_volume", 15)

        self._mqtt = _MQTTClient()
        self.logger = EventLogger(mqtt_client=self._mqtt)

        logger.info(f"🔄 Device states restored: AC={self.ac_temp}°C, TV=CH{self.tv_channel}/VOL{self.tv_volume}")

    def _save_state(self):
        self._state.save({
            "light_state": self.light_state,
            "door_state": self.door_state,
            "ac_temp": self.ac_temp,
            "tv_channel": self.tv_channel,
            "tv_volume": self.tv_volume,
            "last_updated": time.time(),
        })

    def _pub(self, key: str, payload: Any, priority: bool = False) -> None:
        topic = MQTT_TOPICS.get(key)
        if not topic:
            return
        sent = self._mqtt.publish(topic, payload, priority=priority)
        if not sent:
            logger.warning(f"[OFFLINE] Queued → {topic}: {json.dumps(payload) if isinstance(payload, dict) else payload}")

    def _log(self, zone: str, detail: str, value=None):
        self.logger.record(zone=zone, detail=detail, value=value)

    def _play_feedback(self, zone_id: str):
        """Play audio feedback based on action type."""
        if zone_id == "sos":
            self._audio.play_sos()
        else:
            self._audio.play_click()

    def toggle_light(self) -> bool:
        self.light_state = not self.light_state
        state = "ON" if self.light_state else "OFF"
        payload = validate_light_command(state)
        logger.info(f"💡 LIGHT → {state}")
        self._pub("light", payload)
        self._log("light", f"Light toggled {state}", state)
        self._play_feedback("light")
        self._save_state()
        return self.light_state

    def toggle_door(self) -> bool:
        self.door_state = not self.door_state
        state = "OPEN" if self.door_state else "CLOSED"
        payload = {"state": state}
        logger.info(f"🚪 DOOR → {state}")
        self._pub("door", payload)
        self._log("door", f"Door toggled {state}", state)
        self._play_feedback("door")
        self._save_state()
        return self.door_state

    def emergency_call(self) -> bool:
        logger.critical("🚨 EMERGENCY ALERT TRIGGERED!")
        payload = validate_alert_command("SOS", "Emergency assistance requested via AURA system")
        self._pub("alert", payload, priority=True)
        self._log("sos", "Emergency SOS triggered", "CRITICAL")
        self._play_feedback("sos")
        return True

    def request_water(self) -> bool:
        payload = validate_request_command("water")
        self._pub("request", payload, priority=True)
        self._log("water", "Water requested")
        self._play_feedback("water")
        return True

    def request_toilet(self) -> bool:
        payload = validate_request_command("toilet")
        self._pub("request", payload, priority=True)
        self._log("toilet", "Toilet requested")
        self._play_feedback("toilet")
        return True

    def request_pain(self) -> bool:
        payload = validate_request_command("pain")
        self._pub("request", payload, priority=True)
        self._log("pain", "Pain assistance requested")
        self._play_feedback("pain")
        return True

    def ac_increase_temp(self) -> int:
        if self.ac_temp < AC_TEMP_MAX:
            self.ac_temp += 1
        payload = validate_ac_command(self.ac_temp)
        logger.info(f"❄️ AC → {self.ac_temp}°C")
        self._pub("ac_temp", payload)
        self._log("up", "AC temperature increased", self.ac_temp)
        self._play_feedback("up")
        self._save_state()
        return self.ac_temp

    def ac_decrease_temp(self) -> int:
        if self.ac_temp > AC_TEMP_MIN:
            self.ac_temp -= 1
        payload = validate_ac_command(self.ac_temp)
        logger.info(f"❄️ AC → {self.ac_temp}°C")
        self._pub("ac_temp", payload)
        self._log("down", "AC temperature decreased", self.ac_temp)
        self._play_feedback("down")
        self._save_state()
        return self.ac_temp

    def tv_channel_up(self) -> int:
        self.tv_channel += 1
        payload = validate_tv_command(channel=self.tv_channel)
        logger.info(f"📺 TV → Channel {self.tv_channel}")
        self._pub("tv_ch", payload)
        self._log("up", "TV channel up", self.tv_channel)
        self._play_feedback("ch_up")
        self._save_state()
        return self.tv_channel

    def tv_channel_down(self) -> int:
        if self.tv_channel > 1:
            self.tv_channel -= 1
        payload = validate_tv_command(channel=self.tv_channel)
        logger.info(f"📺 TV → Channel {self.tv_channel}")
        self._pub("tv_ch", payload)
        self._log("down", "TV channel down", self.tv_channel)
        self._play_feedback("ch_down")
        self._save_state()
        return self.tv_channel

    def tv_volume_up(self) -> int:
        if self.tv_volume < TV_VOL_MAX:
            self.tv_volume += 1
        payload = validate_tv_command(volume=self.tv_volume)
        logger.info(f"📺 TV → Volume {self.tv_volume}")
        self._pub("tv_vol", payload)
        self._log("right", "TV volume up", self.tv_volume)
        self._play_feedback("vol_up")
        self._save_state()
        return self.tv_volume

    def tv_volume_down(self) -> int:
        if self.tv_volume > TV_VOL_MIN:
            self.tv_volume -= 1
        payload = validate_tv_command(volume=self.tv_volume)
        logger.info(f"📺 TV → Volume {self.tv_volume}")
        self._pub("tv_vol", payload)
        self._log("left", "TV volume down", self.tv_volume)
        self._play_feedback("vol_down")
        self._save_state()
        return self.tv_volume

    @property
    def mqtt_connected(self) -> bool:
        return self._mqtt.connected

    def get_analytics_summary(self) -> dict:
        return self.logger.get_summary()

    def export_analytics(self, path: Optional[str] = None) -> str:
        return self.logger.export_json(path)

    def get_offline_queue_size(self) -> int:
        return self._mqtt.get_queue_size()

    def shutdown(self):
        logger.info("Shutting down IoT bridge...")
        self._save_state()
        self._mqtt.shutdown()
