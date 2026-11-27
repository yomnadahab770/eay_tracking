# ==========================================
# AURA - Utility / Helper Functions & Shared Classes
# Production-Grade with Dynamic Velocity-Based Smoothing & Regional Offsets
# ==========================================

import time
import math
import numpy as np
import tkinter as tk
from collections import deque
import cv2

# ─── Dynamic Velocity-Based Smoother (PRO FEATURE) ──────────────────────────

class DynamicSmoother:
    """
    خوارزمية تنعيم ديناميكية معدلة:
    - Saccade: استجابة فورية وسريعة.
    - Magnetic Lock: منطقة عمياء (Dead Zone) لتجميد المؤشر تماماً فوق الأيقونة.
    """
    def __init__(self, min_alpha=0.005, max_alpha=0.92, threshold=120.0, 
                 snap_threshold=200.0, snap_alpha=0.98, dead_zone=35.0):
        self.x = 0.0
        self.y = 0.0
        self.min_alpha = min_alpha      
        self.max_alpha = max_alpha      
        self.threshold = threshold      
        self.snap_threshold = snap_threshold  
        self.snap_alpha = snap_alpha    
        self.dead_zone = dead_zone      # منطقة التجميد التام
        self.initialized = False
        self._last_update = time.time()
        self._velocity_history = deque(maxlen=5)

    def update(self, raw_x: int, raw_y: int) -> tuple[int, int]:
        if not self.initialized:
            self.x = float(raw_x)
            self.y = float(raw_y)
            self.initialized = True
            return int(self.x), int(self.y)

        now = time.time()
        dt = now - self._last_update
        self._last_update = now

        dist = math.hypot(raw_x - self.x, raw_y - self.y)
        velocity = dist / max(dt, 0.001)
        self._velocity_history.append(velocity)
        avg_velocity = np.mean(self._velocity_history) if self._velocity_history else 0

        # خوارزمية القفل المغناطيسي
        if dist < self.dead_zone:
            alpha = 0.0
        elif dist > self.snap_threshold or avg_velocity > 800:
            alpha = self.snap_alpha
        elif dist > self.threshold:
            alpha = self.max_alpha
        elif dist > 35:
            ratio = dist / self.threshold
            alpha = self.min_alpha + (self.max_alpha - self.min_alpha) * (ratio ** 1.5)
        else:
            alpha = self.min_alpha * ((dist - self.dead_zone) / (35.0 - self.dead_zone))

        self.x += (raw_x - self.x) * alpha
        self.y += (raw_y - self.y) * alpha

        return int(self.x), int(self.y)

    def reset(self, x: int = 0, y: int = 0):
        self.x = float(x)
        self.y = float(y)
        self.initialized = True
        self._velocity_history.clear()


# ─── Exponential Moving Average Smoother (Legacy Backup) ──────────────────

class ExponentialSmoother:
    def __init__(self, alpha: float = 0.18):
        self.alpha = alpha
        self.x = 0.0
        self.y = 0.0
        self.initialized = False

    def update(self, raw_x: int, raw_y: int) -> tuple[int, int]:
        if not self.initialized:
            self.x = float(raw_x)
            self.y = float(raw_y)
            self.initialized = True
        else:
            self.x += (raw_x - self.x) * self.alpha
            self.y += (raw_y - self.y) * self.alpha
        return int(self.x), int(self.y)

    def reset(self, x: int = 0, y: int = 0):
        self.x = float(x)
        self.y = float(y)
        self.initialized = True


# ─── Per-Zone Cooldown Manager ───────────────────────────────────────────────

class CooldownManager:
    def __init__(self, led_visible_time: float = 3.0):
        self.led_visible_time = led_visible_time
        self._cooldowns: dict[str, float] = {}
        self._led_off: dict[str, float] = {}

    def activate(self, zone_id: str, now: float, cooldown_time: float):
        self._cooldowns[zone_id] = now + cooldown_time
        self._led_off[zone_id] = now + self.led_visible_time

    def is_cooling(self, zone_id: str, now: float) -> bool:
        return now < self._cooldowns.get(zone_id, 0.0)

    def remaining(self, zone_id: str, now: float) -> float:
        return max(0.0, self._cooldowns.get(zone_id, 0.0) - now)

    def led_should_show(self, zone_id: str, now: float) -> bool:
        return now < self._led_off.get(zone_id, 0.0)

    def reset(self):
        self._cooldowns.clear()
        self._led_off.clear()

    def reset_zone(self, zone_id: str):
        self._cooldowns.pop(zone_id, None)
        self._led_off.pop(zone_id, None)


# ─── Zone-Builder Mixin ──────────────────────────────────────────────────────

class ZoneBuilderMixin:
    _zone_refs: dict

    def get_zones(self, padding: int = 15) -> dict[str, tuple]:
        zones = {}
        try:
            root_x = self.parent.winfo_rootx()
            root_y = self.parent.winfo_rooty()
        except Exception:
            return zones

        for zone_id, widget in self._zone_refs.items():
            try:
                widget.update_idletasks()
                bx = widget.winfo_rootx() - root_x
                by = widget.winfo_rooty() - root_y
                bw = widget.winfo_width()
                bh = widget.winfo_height()
                if bw < 2 or bh < 2:
                    continue
                zones[zone_id] = (
                    bx - padding, by - padding,
                    bx + bw + padding, by + bh + padding,
                )
            except Exception:
                pass
        return zones


# ─── Low-level gaze math helpers ─────────────────────────────────────────────

def map_gaze_to_screen(
    yaw_deg: float, pitch_deg: float,
    center_x: int, center_y: int,
    yaw_sens: int, pitch_sens: int,
    screen_w: int, screen_h: int,
) -> tuple[int, int]:
    import math
    
    # 🔧 إزالة التضخيم غير الطبيعي (كان يسبب حركة مفرطة وعدم دقة)
    # استخدام تحويل بسيط يعتمد على المثلثات
    yaw_rad = math.radians(yaw_deg)
    pitch_rad = math.radians(pitch_deg)

    # معامل الحساسية يتم تطبيقه خطياً
    sens_x = yaw_sens / 1000.0
    sens_y = pitch_sens / 1000.0

    # الإسقاط على الشاشة مع افتراض مسافة جلوس معقولة
    x = int(center_x - math.tan(yaw_rad) * (screen_w / 2) * sens_x * 1.5)
    y = int(center_y - math.tan(pitch_rad) * (screen_h / 2) * sens_y * 1.5)

    # منع المؤشر من الخروج خارج الشاشة
    x = max(0, min(screen_w - 1, x))
    y = max(0, min(screen_h - 1, y))

    return x, y


# ─── Canvas drawing primitives ───────────────────────────────────────────────

def draw_gaze_cursor(
    canvas: tk.Canvas, x: int, y: int,
    color: str = "#00D4FF",
    outline: str = "#FFFFFF",
    radius: int = 15,
):
    """Draw the gaze cursor (eye tracking dot) on canvas."""
    canvas.create_oval(
        x - radius - 4, y - radius - 4,
        x + radius + 4, y + radius + 4,
        outline=color, width=2, stipple="gray50",
        tags="gaze_cursor",
    )
    canvas.create_oval(
        x - radius, y - radius,
        x + radius, y + radius,
        fill=color, outline=outline, width=2,
        tags="gaze_cursor",
    )
    canvas.create_oval(
        x - 4, y - 4, x + 4, y + 4,
        fill="#FFFFFF", outline="",
        tags="gaze_cursor",
    )


def draw_progress_arc(
    canvas: tk.Canvas, x: int, y: int,
    progress: float,
    color: str = "#00D4FF",
    radius: int = 28,
    width: int = 5,
):
    """Draw dwell progress arc ABOVE the cursor."""
    if progress <= 0:
        return
    angle = progress * 360
    canvas.create_arc(
        x - radius, y - radius,
        x + radius, y + radius,
        start=90, extent=-angle,
        outline=color, width=width, style="arc",
        tags="dwell_arc",
    )


# ─── Debug Overlay ──────────────────────────────────────────────────

def draw_debug_overlay(frame: np.ndarray, out_data: dict) -> np.ndarray:
    h, w = frame.shape[:2]

    ideal_x1, ideal_y1 = int(w * 0.3), int(h * 0.2)
    ideal_x2, ideal_y2 = int(w * 0.7), int(h * 0.8)
    cv2.rectangle(frame, (ideal_x1, ideal_y1), (ideal_x2, ideal_y2), (255, 255, 255), 1, cv2.LINE_AA)

    if not out_data.get('face_detected', False):
        cv2.putText(frame, "STATUS: Face/Eyes NOT Detected", (20, 40), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.putText(frame, "GUIDE: Please move into the frame", (20, 80), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
        return frame

    cv2.putText(frame, f"STATUS: Eyes Detected ({out_data.get('source', 'Unknown')})", (20, 40), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    box = out_data.get('box', (0, 0, 0, 0))
    face_x1, face_y1, face_x2, face_y2 = box
    face_center_x = (face_x1 + face_x2) // 2
    face_center_y = (face_y1 + face_y2) // 2
    face_width = face_x2 - face_x1

    guidance_text = "Perfect Alignment!"
    guidance_color = (0, 255, 0)

    if face_width < int(w * 0.25):
        guidance_text = "Move Closer!"
        guidance_color = (0, 0, 255)
    elif face_width > int(w * 0.55):
        guidance_text = "Move Further Away!"
        guidance_color = (0, 0, 255)
    elif face_center_x < ideal_x1 or face_center_x > ideal_x2:
        guidance_text = "Center your face horizontally"
        guidance_color = (0, 165, 255)
    elif face_center_y < ideal_y1 or face_center_y > ideal_y2:
        guidance_text = "Adjust camera height (up/down)"
        guidance_color = (0, 165, 255)

    cv2.putText(frame, f"GUIDE: {guidance_text}", (20, 80), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, guidance_color, 2)

    cv2.rectangle(frame, (face_x1, face_y1), (face_x2, face_y2), guidance_color, 2)

    yaw = out_data.get('yaw_deg', 0)
    pitch = out_data.get('pitch_deg', 0)
    nose = out_data.get('nose', (face_center_x, face_center_y))

    arrow_length = 150
    dx = int(-arrow_length * np.sin(np.radians(yaw)))
    dy = int(arrow_length * np.sin(np.radians(pitch)))
    end_point = (nose[0] + dx, nose[1] + dy)

    cv2.arrowedLine(frame, nose, end_point, (255, 0, 0), 3, tipLength=0.2)

    cv2.putText(frame, f"Yaw: {yaw:>.1f} | Pitch: {pitch:>.1f}", (20, h - 20), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

    return frame


# ─── Regional Interpolator (PRO FEATURE - IDW) ──────────────────────────────

class RegionalInterpolator:
    """
    يطبق تعويض مناطقي ديناميكي باستخدام Inverse Distance Weighting (IDW)
    لحساب الـ Offset اللحظي بناءً على أقرب نقاط من الـ 9 نقاط الخاصة بالمعايرة.
    """
    def __init__(self, calibration_points=None):
        self.points = calibration_points or []

    def get_offset(self, current_x: float, current_y: float) -> tuple[float, float]:
        if not self.points:
            return 0.0, 0.0

        if len(self.points) < 4:
            # لو مفيش نقط كفاية، نستخدم المتوسط العادي
            dx = sum(p['screen_x'] - p['gaze_x'] for p in self.points) / len(self.points)
            dy = sum(p['screen_y'] - p['gaze_y'] for p in self.points) / len(self.points)
            return dx, dy

        numerator_x, numerator_y = 0.0, 0.0
        denominator = 0.0

        for p in self.points:
            # حساب المسافة بين النظرة الحالية وكل نقطة معايرة
            dist = math.hypot(current_x - p['gaze_x'], current_y - p['gaze_y'])
            if dist < 1.0:
                dist = 1.0  # تجنب القسمة على صفر

            # الوزن عكسي مربع المسافة (كل ما النقطة تقرب، وزنها وتأثيرها يزيد جداً)
            weight = 1.0 / (dist ** 2)
            
            offset_x = p['screen_x'] - p['gaze_x']
            offset_y = p['screen_y'] - p['gaze_y']

            numerator_x += offset_x * weight
            numerator_y += offset_y * weight
            denominator += weight

        # إرجاع الـ Offset المخصص للمنطقة دي تحديداً
        return numerator_x / denominator, numerator_y / denominator