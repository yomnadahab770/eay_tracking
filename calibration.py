# ==========================================
# AURA - Eye Tracking Control Hub v3.1 PRO
# Calibration Manager - PRO CLEANED + Lighting Quality Check + Regional Data
# ==========================================

import os
import json
import time
import numpy as np
import tkinter as tk
import customtkinter as ctk
import cv2  # تمت إضافته هنا لتجنب خطأ استدعائه في فحص الإضاءة

from config import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    CALIBRATION_POINTS, CALIBRATION_SAMPLES,
    CALIBRATION_FILE, CALIBRATION_DIR,
    COLORS,
    ZONE_DWELL,
)
from logger_setup import logger


class CalibrationResult:
    def __init__(self, offset_x=0.0, offset_y=0.0, yaw_sensitivity=800.0, pitch_sensitivity=400.0, points_data=None):
        self.offset_x = offset_x
        self.offset_y = offset_y
        self.yaw_sensitivity = yaw_sensitivity
        self.pitch_sensitivity = pitch_sensitivity
        self.points_data = points_data or []  # مصفوفة النقاط للتعويض المناطقي

    def to_dict(self):
        return {
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "yaw_sensitivity": self.yaw_sensitivity,
            "pitch_sensitivity": self.pitch_sensitivity,
            "points_data": self.points_data,
        }

    @classmethod
    def from_dict(cls, d):
        return cls(
            offset_x=d.get("offset_x", 0.0),
            offset_y=d.get("offset_y", 0.0),
            yaw_sensitivity=d.get("yaw_sensitivity", 800.0),
            pitch_sensitivity=d.get("pitch_sensitivity", 400.0),
            points_data=d.get("points_data", []),
        )

    def save(self, path=CALIBRATION_FILE):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
        logger.info(f"💾 Calibration saved → {path}")

    @classmethod
    def load(cls, path=CALIBRATION_FILE):
        try:
            with open(path) as f:
                return cls.from_dict(json.load(f))
        except (FileNotFoundError, json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Calibration load failed: {e}")
            return None


class LightingQualityChecker:
    """Checks lighting quality before calibration."""

    @staticmethod
    def check_frame(frame) -> tuple[bool, str, float]:
        """
        Check if lighting is adequate for calibration.
        Returns: (is_ok, message, brightness_score)
        """
        if frame is None or frame.size == 0:
            return False, "No camera frame available", 0.0

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if len(frame.shape) == 3 else frame
        mean_brightness = np.mean(gray)
        std_brightness = np.std(gray)

        # Brightness thresholds
        if mean_brightness < 30:
            return False, "إضاءة ضعيفة جداً - يرجى تشغيل الضوء", mean_brightness
        elif mean_brightness < 60:
            return False, "إضاءة ضعيفة - يرجى التقريب من مصدر الضوء", mean_brightness

        # Contrast check
        if std_brightness < 15:
            return False, "تباين منخفض - يرجى تحسين الإضاءة", mean_brightness

        # Face detection check (if frame has face data)
        if mean_brightness > 200:
            return False, "إضاءة قوية جداً - يرجى تخفيف الضوء", mean_brightness

        return True, "إضاءة ممتازة", mean_brightness


class CalibrationScreen:
    DOT_RADIUS = 22
    RING_RADIUS = 42
    ANIM_INTERVAL = 50

    def __init__(self, parent: ctk.CTk, gaze_processor):
        self.parent = parent
        self.gaze = gaze_processor
        self.on_complete = None
        self.on_skip = None

        self._point_index = 0
        self._samples_x = []
        self._samples_y = []
        self._collected = []
        self._dwell_start = 0.0
        self._current_zone = ""
        self._active = False
        self._lighting_ok = False
        self._lighting_message = ""

        self.canvas = tk.Canvas(
            parent,
            width=SCREEN_WIDTH, height=SCREEN_HEIGHT,
            bg=COLORS["bg_dark"], highlightthickness=0,
        )

        self.label = ctk.CTkLabel(
            parent,
            text="Calibration — look at each dot and hold your gaze",
            font=("Arial", 36, "bold"), text_color=COLORS["accent"],
        )

        self.lighting_label = ctk.CTkLabel(
            parent,
            text="",
            font=("Arial", 24), text_color=COLORS["warning"],
        )

        self.skip_btn = ctk.CTkButton(
            parent,
            text="Skip Calibration", width=220, height=55,
            font=("Arial", 22), fg_color=COLORS["border"],
            hover_color=COLORS["dwell_highlight"], command=self._skip,
        )

    def show(self):
        self._point_index = 0
        self._collected = []
        self._active = True
        self._lighting_ok = False

        self.canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        tk.Misc.lift(self.canvas)
        self.canvas.tag_raise("all")

        self.label.place(relx=0.5, rely=0.06, anchor="center")
        self.label.lift()

        self.lighting_label.place(relx=0.5, rely=0.12, anchor="center")
        self.lighting_label.lift()

        self.skip_btn.place(relx=0.5, rely=0.94, anchor="center")
        self.skip_btn.lift()

        self._start_point(0)
        self._tick()

    def hide(self):
        self._active = False
        self.canvas.place_forget()
        self.label.place_forget()
        self.lighting_label.place_forget()
        self.skip_btn.place_forget()

    def get_zones(self) -> dict:
        if not self._active or self._point_index >= len(CALIBRATION_POINTS):
            return {}

        current_w = self.parent.winfo_width()
        current_h = self.parent.winfo_height()
        if current_w < 100:
            current_w = SCREEN_WIDTH
        if current_h < 100:
            current_h = SCREEN_HEIGHT

        zone_id, nx, ny = CALIBRATION_POINTS[self._point_index]
        cx = int(nx * current_w)
        cy = int(ny * current_h)
        r = self.RING_RADIUS + 15
        return {zone_id: (cx - r, cy - r, cx + r, cy + r)}

    def update_lighting_status(self, frame):
        """Update lighting status from camera frame."""
        if not self._active:
            return
        is_ok, message, score = LightingQualityChecker.check_frame(frame)
        self._lighting_ok = is_ok
        self._lighting_message = f"{message} (Brightness: {score:.1f})"
        if is_ok:
            self.lighting_label.configure(text=self._lighting_message, text_color=COLORS["success"])
        else:
            self.lighting_label.configure(text=self._lighting_message, text_color=COLORS["warning"])

    def _start_point(self, idx: int):
        self._point_index = idx
        self._dwell_start = 0.0
        self._samples_x = []
        self._samples_y = []
        zone_id, _, _ = CALIBRATION_POINTS[idx]
        self._current_zone = zone_id
        self.label.configure(text=f"Point {idx + 1} / {len(CALIBRATION_POINTS)} — hold your gaze here")

    def _tick(self):
        if not self._active:
            return

        self.canvas.delete("all")

        current_w = self.parent.winfo_width()
        current_h = self.parent.winfo_height()
        if current_w < 100:
            current_w = SCREEN_WIDTH
        if current_h < 100:
            current_h = SCREEN_HEIGHT

        gx, gy = self.gaze.gaze_x, self.gaze.gaze_y
        idx = self._point_index
        zone_id, nx, ny = CALIBRATION_POINTS[idx]

        cx = int(nx * current_w)
        cy = int(ny * current_h)

        r = self.RING_RADIUS + 10
        in_zone = (abs(gx - cx) <= r and abs(gy - cy) <= r)

        if in_zone and self._lighting_ok:
            if self._dwell_start == 0.0:
                self._dwell_start = time.time()
            elapsed = time.time() - self._dwell_start
            dwell_tgt = ZONE_DWELL.get(zone_id, 2.0)
            progress = min(1.0, elapsed / dwell_tgt)

            self._samples_x.append(float(self.gaze._raw_x if hasattr(self.gaze, '_raw_x') else gx))
            self._samples_y.append(float(self.gaze._raw_y if hasattr(self.gaze, '_raw_y') else gy))

            if elapsed >= dwell_tgt:
                self._accept_point(cx, cy, nx, ny)
                return
        else:
            self._dwell_start = 0.0
            self._samples_x = []
            self._samples_y = []
            progress = 0.0

        for i, (zid, pnx, pny) in enumerate(CALIBRATION_POINTS):
            px = int(pnx * current_w)
            py = int(pny * current_h)
            color = COLORS["cal_done"] if i < idx else COLORS["cal_active"] if i == idx else COLORS["cal_point"]

            self.canvas.create_oval(px - self.RING_RADIUS, py - self.RING_RADIUS,
                                    px + self.RING_RADIUS, py + self.RING_RADIUS,
                                    outline=color, width=3)
            self.canvas.create_oval(px - self.DOT_RADIUS, py - self.DOT_RADIUS,
                                    px + self.DOT_RADIUS, py + self.DOT_RADIUS,
                                    fill=color)

        if progress > 0:
            angle = progress * 360
            self.canvas.create_arc(cx - self.RING_RADIUS - 12, cy - self.RING_RADIUS - 12,
                                   cx + self.RING_RADIUS + 12, cy + self.RING_RADIUS + 12,
                                   start=90, extent=-angle,
                                   outline=COLORS["success"], width=6, style="arc")

        self.canvas.create_oval(gx-12, gy-12, gx+12, gy+12, outline=COLORS["accent"], width=3)
        self.parent.after(self.ANIM_INTERVAL, self._tick)

    def _accept_point(self, screen_cx, screen_cy, nx, ny):
        avg_x = float(np.mean(self._samples_x)) if self._samples_x else float(screen_cx)
        avg_y = float(np.mean(self._samples_y)) if self._samples_y else float(screen_cy)

        self._collected.append({
            "norm_x": nx, "norm_y": ny,
            "screen_x": screen_cx, "screen_y": screen_cy,
            "gaze_x": avg_x, "gaze_y": avg_y,
        })

        nxt = self._point_index + 1
        if nxt >= len(CALIBRATION_POINTS):
            self._finish()
        else:
            self._start_point(nxt)
            self._tick()

    def _finish(self):
        result = self._compute()
        result.save()
        self.hide()
        if self.on_complete:
            self.on_complete(result)

    def _compute(self) -> CalibrationResult:
        if len(self._collected) < 2:
            logger.warning("⚠️ Not enough calibration points — using defaults")
            return CalibrationResult()

        pts = self._collected
        dx = [p["screen_x"] - p["gaze_x"] for p in pts]
        dy = [p["screen_y"] - p["gaze_y"] for p in pts]

        offset_x = float(np.mean(dx))
        offset_y = float(np.mean(dy))

        meas_x_range = max(p["gaze_x"] for p in pts) - min(p["gaze_x"] for p in pts) + 1e-6
        meas_y_range = max(p["gaze_y"] for p in pts) - min(p["gaze_y"] for p in pts) + 1e-6
        exp_x_range = max(p["screen_x"] for p in pts) - min(p["screen_x"] for p in pts)
        exp_y_range = max(p["screen_y"] for p in pts) - min(p["screen_y"] for p in pts)

        scale_x = exp_x_range / meas_x_range
        scale_y = exp_y_range / meas_y_range

        yaw_sens = float(np.clip(1200 * scale_x, 500, 4000))
        pitch_sens = float(np.clip(1800 * scale_y, 800, 6000))

        logger.info(f"🎯 Calibration done → offset=({offset_x:.1f}, {offset_y:.1f}) sens=({yaw_sens:.0f}, {pitch_sens:.0f})")
        # تمرير self._collected لتسجيل الـ 9 نقاط اللحظية للتعويض المناطقي
        return CalibrationResult(offset_x, offset_y, yaw_sens, pitch_sens, points_data=self._collected)

    def _skip(self):
        self.hide()
        if self.on_skip:
            self.on_skip()