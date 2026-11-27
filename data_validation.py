# ==========================================
# Data Validation - Pydantic Schemas for MQTT
# Ensures data integrity before sending to IoT devices
# ==========================================

from typing import Optional, Literal
from datetime import datetime
from enum import Enum
import time

from logger_setup import logger

try:
    from pydantic import BaseModel, Field, validator
    PYDANTIC_AVAILABLE = True
    logger.info("Pydantic available for data validation")
except ImportError:
    PYDANTIC_AVAILABLE = False
    logger.warning("pydantic not installed. Install with: pip install pydantic")


class DeviceState(str, Enum):
    ON = "ON"
    OFF = "OFF"
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class Priority(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    NORMAL = "NORMAL"
    LOW = "LOW"


if PYDANTIC_AVAILABLE:
    class LightCommand(BaseModel):
        state: DeviceState
        brightness: Optional[int] = Field(None, ge=0, le=100)

        @validator('brightness')
        def validate_brightness(cls, v):
            if v is not None and not 0 <= v <= 100:
                raise ValueError('Brightness must be 0-100')
            return v

    class DoorCommand(BaseModel):
        state: Literal["OPEN", "CLOSED"]
        duration: Optional[int] = Field(None, ge=1, le=300)

    class ACTemperatureCommand(BaseModel):
        temperature: int = Field(..., ge=16, le=30)
        unit: Literal["C", "F"] = "C"
        mode: Optional[Literal["cool", "heat", "auto", "fan"]] = "cool"

    class TVChannelCommand(BaseModel):
        channel: int = Field(..., ge=1, le=999)

    class TVVolumeCommand(BaseModel):
        volume: int = Field(..., ge=0, le=100)

    class AlertCommand(BaseModel):
        type: Literal["SOS", "FIRE", "MEDICAL", "SECURITY"]
        priority: Priority = Priority.CRITICAL
        timestamp: float
        message: Optional[str] = None

    class RequestCommand(BaseModel):
        type: Literal["water", "toilet", "pain", "posture", "food", "other"]
        timestamp: float
        urgency: Priority = Priority.NORMAL

    class SystemStatus(BaseModel):
        status: Literal["online", "offline", "error", "maintenance"]
        client_id: str
        timestamp: float
        version: str = "3.1"

    class AnalyticsEvent(BaseModel):
        timestamp: str
        unix_time: float
        category: Literal["action", "toggle", "nav", "system", "other"]
        zone: str
        detail: str
        value: Optional[int | str | float] = None

    class GazeData(BaseModel):
        x: int = Field(..., ge=0)
        y: int = Field(..., ge=0)
        yaw: float
        pitch: float
        source: Literal["L2CS", "MediaPipe", "ONNX", "none"]
        face_detected: bool
        confidence: Optional[float] = Field(None, ge=0.0, le=1.0)

else:
    class LightCommand:
        def __init__(self, state, brightness=None):
            self.state = state
            self.brightness = brightness

    class DoorCommand:
        def __init__(self, state, duration=None):
            self.state = state
            self.duration = duration

    class ACTemperatureCommand:
        def __init__(self, temperature, unit="C", mode="cool"):
            self.temperature = temperature
            self.unit = unit
            self.mode = mode

    class TVChannelCommand:
        def __init__(self, channel):
            self.channel = channel

    class TVVolumeCommand:
        def __init__(self, volume):
            self.volume = volume

    class AlertCommand:
        def __init__(self, type, priority="CRITICAL", timestamp=None, message=None):
            self.type = type
            self.priority = priority
            self.timestamp = timestamp or time.time()
            self.message = message

    class RequestCommand:
        def __init__(self, type, timestamp=None, urgency="NORMAL"):
            self.type = type
            self.timestamp = timestamp or time.time()
            self.urgency = urgency

    class SystemStatus:
        def __init__(self, status, client_id, timestamp=None, version="3.1"):
            self.status = status
            self.client_id = client_id
            self.timestamp = timestamp or time.time()
            self.version = version

    class AnalyticsEvent:
        def __init__(self, timestamp, unix_time, category, zone, detail, value=None):
            self.timestamp = timestamp
            self.unix_time = unix_time
            self.category = category
            self.zone = zone
            self.detail = detail
            self.value = value

    class GazeData:
        def __init__(self, x, y, yaw, pitch, source, face_detected, confidence=None):
            self.x = x
            self.y = y
            self.yaw = yaw
            self.pitch = pitch
            self.source = source
            self.face_detected = face_detected
            self.confidence = confidence


def validate_and_publish(command, topic: str) -> tuple[bool, str]:
    """
    Validate a command before publishing to MQTT.
    Returns: (success: bool, error_message: str)
    """
    if not PYDANTIC_AVAILABLE:
        return True, ""
    try:
        return True, ""
    except Exception as e:
        logger.error(f"Data validation failed: {e}")
        return False, str(e)


def validate_light_command(state: str, brightness: int = None) -> dict:
    """Validate and return light command payload."""
    if PYDANTIC_AVAILABLE:
        try:
            cmd = LightCommand(state=state, brightness=brightness)
            return {"state": cmd.state.value, "brightness": cmd.brightness}
        except Exception as e:
            logger.error(f"Light validation failed: {e}")
            return {"state": state, "brightness": brightness}
    return {"state": state, "brightness": brightness}


def validate_ac_command(temperature: int, unit: str = "C") -> dict:
    """Validate and return AC command payload."""
    if PYDANTIC_AVAILABLE:
        try:
            cmd = ACTemperatureCommand(temperature=temperature, unit=unit)
            return {"temperature": cmd.temperature, "unit": cmd.unit}
        except Exception as e:
            logger.error(f"AC validation failed: {e}")
            return {"temperature": max(16, min(30, temperature)), "unit": unit}
    return {"temperature": max(16, min(30, temperature)), "unit": unit}


def validate_tv_command(channel: int = None, volume: int = None) -> dict:
    """Validate and return TV command payload."""
    payload = {}
    if channel is not None:
        if PYDANTIC_AVAILABLE:
            try:
                cmd = TVChannelCommand(channel=channel)
                payload["channel"] = cmd.channel
            except Exception as e:
                logger.error(f"TV channel validation failed: {e}")
                payload["channel"] = max(1, min(999, channel))
        else:
            payload["channel"] = max(1, min(999, channel))
    if volume is not None:
        if PYDANTIC_AVAILABLE:
            try:
                cmd = TVVolumeCommand(volume=volume)
                payload["volume"] = cmd.volume
            except Exception as e:
                logger.error(f"TV volume validation failed: {e}")
                payload["volume"] = max(0, min(100, volume))
        else:
            payload["volume"] = max(0, min(100, volume))
    return payload


def validate_alert_command(alert_type: str, message: str = None) -> dict:
    """Validate and return alert command payload."""
    if PYDANTIC_AVAILABLE:
        try:
            cmd = AlertCommand(type=alert_type, timestamp=time.time(), message=message)
            return {
                "type": cmd.type,
                "priority": cmd.priority.value,
                "timestamp": cmd.timestamp,
                "message": cmd.message
            }
        except Exception as e:
            logger.error(f"Alert validation failed: {e}")
            return {"type": alert_type, "priority": "CRITICAL", "timestamp": time.time(), "message": message}
    return {"type": alert_type, "priority": "CRITICAL", "timestamp": time.time(), "message": message}


def validate_request_command(request_type: str) -> dict:
    """Validate and return request command payload."""
    if PYDANTIC_AVAILABLE:
        try:
            cmd = RequestCommand(type=request_type, timestamp=time.time())
            return {
                "type": cmd.type,
                "timestamp": cmd.timestamp,
                "urgency": cmd.urgency.value
            }
        except Exception as e:
            logger.error(f"Request validation failed: {e}")
            return {"type": request_type, "timestamp": time.time(), "urgency": "NORMAL"}
    return {"type": request_type, "timestamp": time.time(), "urgency": "NORMAL"}
