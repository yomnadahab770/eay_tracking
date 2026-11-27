# ==========================================
# AURA - Eye Tracking Control Hub v3.1 PRO
# Gaze Processor — MAGNETIC LOCK + KALMAN + BLINK TOLERANCE + REGIONAL OFFSETS
# FIXED: Dynamically calculates offsets based on 9-point grid using IDW.
# ==========================================

import time
import math
import numpy as np
from collections import deque

from config import (
    BUFFER_SIZE,
    YAW_SENSITIVITY, PITCH_SENSITIVITY,
    ZONE_COOLDOWN, DEFAULT_COOLDOWN,
    ZONE_DWELL, DEFAULT_DWELL,
    ZONE_ANCHOR_ENABLED, ZONE_ANCHOR_RAMP_S,
    BLINK_TOLERANCE_SEC,
)
from utils import map_gaze_to_screen, CooldownManager, DynamicSmoother, RegionalInterpolator
from kalman_filter import KalmanGazeFilter


class GazeProcessorV2:
    """
    معالج النظر النهائي: يدمج الحركة السريعة (Dynamic Smoother)
    مع القفل المغناطيسي، فلتر التنبؤ (Kalman)، التعويض المناطقي (IDW)، و Blink Tolerance.
    """

    DWELL_TOLERANCE = 0.35

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, use_kalman: bool = True):
        self.yaw_buffer = deque(maxlen=BUFFER_SIZE)
        self.pitch_buffer = deque(maxlen=BUFFER_SIZE)
        # 🔧 تعديل معاملات المرشح لتقليل الارتعاش
        self._smoother = DynamicSmoother(min_alpha=0.01, max_alpha=0.6, threshold=80.0,
                                         snap_threshold=150.0, snap_alpha=0.85, dead_zone=25.0)
        self._kalman = KalmanGazeFilter() if use_kalman else None
        self._use_kalman = use_kalman

        self._interpolator = RegionalInterpolator()

        self._face_detected = False
        self._frames_without_face = 0
        self._max_prediction_frames = 10
        self._face_lost_time = 0.0
        self._in_blink_tolerance = False

        self.gaze_x: int = 0
        self.gaze_y: int = 0
        self.intend_x: int = 0
        self.intend_y: int = 0
        self._raw_x: int = 0
        self._raw_y: int = 0

        self.current_zone: str | None = None
        self.zone_start_time: float = 0.0
        self._zone_lost_time: float = 0.0

        self._anchor_cx: int = 0
        self._anchor_cy: int = 0
        self._anchor_start: float = 0.0
        self._anchor_active: bool = False
        self._last_zone_bboxes: dict[str, tuple] = {}

        self._offset_x: float = 0.0
        self._offset_y: float = 0.0
        self._yaw_sens: float = float(YAW_SENSITIVITY)
        self._pitch_sens: float = float(PITCH_SENSITIVITY)

        self._cooldowns = CooldownManager(led_visible_time=3.0)
        self._update_count = 0
        self._start_time = time.time()

    def apply_calibration(self, offset_x=0.0, offset_y=0.0, yaw_sensitivity=None, pitch_sensitivity=None, points_data=None):
        self._offset_x = offset_x
        self._offset_y = offset_y
        if yaw_sensitivity is not None: self._yaw_sens = float(yaw_sensitivity)
        if pitch_sensitivity is not None: self._pitch_sens = float(pitch_sensitivity)
        
        if points_data:
            self._interpolator = RegionalInterpolator(points_data)
        else:
            self._interpolator = RegionalInterpolator()

        self.yaw_buffer.clear()
        self.pitch_buffer.clear()
        self._clear_anchor()
        self._smoother.reset()
        if self._kalman:
            self._kalman.reset()

    def _set_anchor(self, bbox: tuple):
        x1, y1, x2, y2 = bbox
        self._anchor_cx = (x1 + x2) // 2
        self._anchor_cy = (y1 + y2) // 2
        self._anchor_start = time.time()
        self._anchor_active = True

    def _clear_anchor(self):
        self._anchor_active = False
        self._anchor_start = 0.0

    def _apply_anchor(self, x: int, y: int) -> tuple[int, int]:
        if not self._anchor_active: return x, y
        elapsed = time.time() - self._anchor_start
        t = min(1.0, elapsed / max(ZONE_ANCHOR_RAMP_S, 1e-6))
        return (
            int(x * (1.0 - t) + self._anchor_cx * t),
            int(y * (1.0 - t) + self._anchor_cy * t),
        )

    def _activate_anchor_for(self, zone_id: str):
        if not ZONE_ANCHOR_ENABLED: return
        bbox = self._last_zone_bboxes.get(zone_id)
        if bbox:
            self._set_anchor(bbox)
        else:
            self._clear_anchor()

    def update(self, yaw_deg: float, pitch_deg: float, current_w: int, current_h: int, face_detected: bool = True) -> tuple[int, int]:
        self._update_count += 1
        self._face_detected = face_detected

        self.yaw_buffer.append(yaw_deg)
        self.pitch_buffer.append(pitch_deg)
        smooth_yaw = float(np.median(self.yaw_buffer))
        smooth_pitch = float(np.median(self.pitch_buffer))

        center_x = current_w // 2
        center_y = current_h // 2

        # 🔧 إزالة الإشارة السالبة لتصحيح الاتجاه
        raw_x, raw_y = map_gaze_to_screen(
            smooth_yaw, smooth_pitch,   # تم إزالة علامة "-"
            center_x, center_y,
            int(self._yaw_sens), int(self._pitch_sens),
            current_w, current_h,
        )

        dyn_offset_x, dyn_offset_y = self._interpolator.get_offset(raw_x, raw_y)
        
        raw_x = int(np.clip(raw_x + self._offset_x + dyn_offset_x, 0, current_w - 1))
        raw_y = int(np.clip(raw_y + self._offset_y + dyn_offset_y, 0, current_h - 1))
        
        self._raw_x, self._raw_y = raw_x, raw_y

        # 🔴 FIXED: Proper blink tolerance handling
        if face_detected:
            # FACE DETECTED: Normal operation
            self._frames_without_face = 0
            self._face_lost_time = 0.0
            self._in_blink_tolerance = False
            smooth_x, smooth_y = self._smoother.update(raw_x, raw_y)
            if self._kalman:
                self._kalman.update(raw_x, raw_y)
        else:
            # FACE NOT DETECTED: Handle blink tolerance
            self._frames_without_face += 1
            now = time.time()

            if self._face_lost_time == 0.0:
                self._face_lost_time = now
                self._in_blink_tolerance = True

            elapsed_since_loss = now - self._face_lost_time

            if elapsed_since_loss < BLINK_TOLERANCE_SEC:
                # Within blink tolerance: FREEZE at last known position
                self._in_blink_tolerance = True
                smooth_x, smooth_y = self.gaze_x, self.gaze_y
            elif self._kalman and self._frames_without_face <= self._max_prediction_frames:
                # Tolerance expired but Kalman can predict
                self._in_blink_tolerance = False
                px, py = self._kalman.predict()
                smooth_x, smooth_y = int(px), int(py)
            else:
                # Too long without detection - freeze at last position
                self._in_blink_tolerance = False
                smooth_x, smooth_y = self.gaze_x, self.gaze_y

        if ZONE_ANCHOR_ENABLED:
            final_x, final_y = self._apply_anchor(smooth_x, smooth_y)
        else:
            final_x, final_y = smooth_x, smooth_y

        self.gaze_x = int(np.clip(final_x, 0, current_w - 1))
        self.gaze_y = int(np.clip(final_y, 0, current_h - 1))

        # 🔧 تحديث إحداثيات النية (intend) التي يستخدمها check_zone
        self.intend_x = self.gaze_x
        self.intend_y = self.gaze_y

        return self.gaze_x, self.gaze_y

    def reset_buffers(self):
        self.yaw_buffer.clear()
        self.pitch_buffer.clear()
        self._smoother.reset()
        if self._kalman: self._kalman.reset()
        self._clear_anchor()
        self._face_lost_time = 0.0
        self._in_blink_tolerance = False
        self._frames_without_face = 0

    def check_zone(self, zones: dict[str, tuple]) -> str | None:
        now = time.time()
        for zone_id, bbox in zones.items():
            if self._cooldowns.is_cooling(zone_id, now): continue
            x1, y1, x2, y2 = bbox
            if x1 <= self.intend_x <= x2 and y1 <= self.intend_y <= y2:
                self._last_zone_bboxes[zone_id] = bbox
                return zone_id
        return None

    def _dwell_target(self, zone_id: str) -> float:
        return ZONE_DWELL.get(zone_id, DEFAULT_DWELL)

    def update_dwell(self, detected_zone: str | None) -> str | None:
        now = time.time()
        if detected_zone:
            if detected_zone == self.current_zone:
                self._zone_lost_time = 0.0
                if now - self.zone_start_time >= self._dwell_target(self.current_zone):
                    triggered = self.current_zone
                    cooldown_dur = ZONE_COOLDOWN.get(triggered, DEFAULT_COOLDOWN)
                    self._cooldowns.activate(triggered, now, cooldown_dur)
                    self.current_zone = None
                    self.zone_start_time = 0.0
                    self._zone_lost_time = 0.0
                    self._clear_anchor()
                    return triggered
            else:
                if self.current_zone is not None:
                    if self._zone_lost_time == 0.0:
                        self._zone_lost_time = now
                    if now - self._zone_lost_time > self.DWELL_TOLERANCE:
                        self.current_zone = detected_zone
                        self.zone_start_time = now
                        self._zone_lost_time = 0.0
                        self._activate_anchor_for(detected_zone)
                else:
                    self.current_zone = detected_zone
                    self.zone_start_time = now
                    self._zone_lost_time = 0.0
                    self._activate_anchor_for(detected_zone)
        else:
            if self.current_zone is not None:
                if self._zone_lost_time == 0.0:
                    self._zone_lost_time = now
                if now - self._zone_lost_time > self.DWELL_TOLERANCE:
                    self.current_zone = None
                    self.zone_start_time = 0.0
                    self._zone_lost_time = 0.0
                    self._clear_anchor()
        return None

    def get_progress(self) -> float:
        if self.current_zone and self.zone_start_time > 0:
            return min(1.0, (time.time() - self.zone_start_time) / self._dwell_target(self.current_zone))
        return 0.0

    def get_dwell_progress_for(self, zone_id: str) -> float:
        if self.current_zone == zone_id and self.zone_start_time > 0:
            return min(1.0, (time.time() - self.zone_start_time) / self._dwell_target(zone_id))
        return 0.0

    def is_zone_on_cooldown(self, zone_id: str) -> bool: return self._cooldowns.is_cooling(zone_id, time.time())
    def get_cooldown_remaining(self, zone_id: str) -> float: return self._cooldowns.remaining(zone_id, time.time())
    def led_should_show(self, zone_id: str) -> bool: return self._cooldowns.led_should_show(zone_id, time.time())
    def get_fps(self) -> float:
        elapsed = time.time() - self._start_time
        return self._update_count / elapsed if elapsed > 0 else 0.0