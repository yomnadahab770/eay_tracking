#!/usr/bin/env python3
# ==========================================
# AURA - Eye Tracking Control Hub v3.1 PRO
# RESIZABLE WINDOW MODE (Full control)
# L2CS/ONNX PRIMARY + MediaPipe Fallback
# ==========================================

try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(2)
    windll.user32.SetProcessDPIAware()
except Exception:
    pass

import sys
import gc
import time
import threading
import traceback
import json
import os
import platform
import shutil
from typing import Optional

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

import cv2
import customtkinter as ctk
import tkinter as tk

from logger_setup import logger, log_system_startup, log_system_shutdown
from config import (
    CAMERA_WIDTH, CAMERA_HEIGHT, CAMERA_FLIP,
    FRAME_DELAY, ESCAPE_KEY,
    UI_REFRESH_MS, COLORS,
    SUB_SCREEN_TIMEOUT,
    CALIBRATION_DIR,
    GC_COLLECTION_INTERVAL,
    RAM_MONITOR_INTERVAL,
    RAM_WARNING_THRESHOLD_MB,
    RAM_CRITICAL_THRESHOLD_MB,
    CAMERA_WATCHDOG_TIMEOUT,
    CAMERA_RESTART_DELAY,
    CAMERA_MAX_RESTART_ATTEMPTS,
    SETTINGS_FILE,
    BLINK_TOLERANCE_SEC,
    USE_ONNX,
    WINDOW_WIDTH, WINDOW_HEIGHT,
    SCREEN_WIDTH, SCREEN_HEIGHT  # <--- ضيفي دي هنا
)
from camera_engine import L2CSPipeline
from gaze_processor_v2 import GazeProcessorV2
from iot_bridge import DeviceController, ProfileManager
from ui_screens import (
    MainScreen, ACScreen, TVScreen, SleepScreen, 
    SystemStatusBar, SettingsScreen, ProfileSelectorScreen,
    ToastNotification, STATUS_BAR_HEIGHT
)
from calibration import CalibrationScreen, CalibrationResult
from utils import draw_gaze_cursor, draw_progress_arc, draw_debug_overlay
from performance_profiler import FPSCounter
from locales import t


def global_exception_handler(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    error_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
    logger.critical(f"🚨 UNHANDLED EXCEPTION:{error_msg}")

sys.excepthook = global_exception_handler


class CameraWatchdog:
    def __init__(self, timeout: float = CAMERA_WATCHDOG_TIMEOUT):
        self.timeout = timeout
        self._last_frame_time: float = 0.0
        self._lock = threading.Lock()
        self._frozen = False
        self._restart_count = 0
        self._max_restarts = CAMERA_MAX_RESTART_ATTEMPTS

    def update(self):
        with self._lock:
            self._last_frame_time = time.time()
            self._frozen = False

    def check(self) -> bool:
        with self._lock:
            elapsed = time.time() - self._last_frame_time
            is_frozen = elapsed > self.timeout and self._last_frame_time > 0
            if is_frozen and not self._frozen:
                self._frozen = True
                logger.warning(f"🐕 Camera watchdog: No frame for {elapsed:.1f}s — FROZEN DETECTED")
            return is_frozen

    def can_restart(self) -> bool:
        with self._lock:
            self._restart_count += 1
            can = self._restart_count <= self._max_restarts
            if not can:
                logger.error(f"🚫 Camera max restarts ({self._max_restarts}) reached.")
            return can

    def reset_counter(self):
        with self._lock:
            if self._restart_count > 0:
                logger.info(f"✅ Camera recovered after {self._restart_count} restart(s)")
                self._restart_count = 0


class MemoryMonitor:
    def __init__(self):
        self._last_gc = time.time()
        self._last_ram_check = time.time()
        self._process = psutil.Process() if PSUTIL_AVAILABLE else None

    def check(self):
        now = time.time()
        if now - self._last_gc >= GC_COLLECTION_INTERVAL:
            gc.collect()
            self._last_gc = now
            logger.debug("🧹 Garbage collection executed")
        if PSUTIL_AVAILABLE and (now - self._last_ram_check >= RAM_MONITOR_INTERVAL):
            self._last_ram_check = now
            try:
                mem_mb = self._process.memory_info().rss / (1024 * 1024)
                if mem_mb > RAM_CRITICAL_THRESHOLD_MB:
                    logger.critical(f"🔴 CRITICAL RAM usage: {mem_mb:.1f} MB — forcing GC")
                    gc.collect()
                elif mem_mb > RAM_WARNING_THRESHOLD_MB:
                    logger.warning(f"🟡 High RAM usage: {mem_mb:.1f} MB")
                else:
                    logger.debug(f"🟢 RAM usage: {mem_mb:.1f} MB")
            except Exception as e:
                logger.error(f"RAM monitoring error: {e}")


class AURAEyeHubV2(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.report_callback_exception = global_exception_handler

        self.title("AURA - Eye Tracking Control Hub v3.1 PRO")

        # Set initial window size (resizable)
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+100+50")
        self.minsize(800, 600)
        self.resizable(True, True)

        self.configure(fg_color=COLORS["bg_dark"])
        self.bind(ESCAPE_KEY, lambda e: self._initiate_shutdown())
        self.bind("<Button-1>", self._check_exit_click)
        self.bind("<Configure>", self._on_window_resize)
        # 🔴 NEW: Sync cursor overlay position when window moves/resizes
        self.bind("<Configure>", self._sync_cursor_overlay_position)

        self.is_running = True
        self._shutdown_initiated = False
        self.current_screen = "main"
        self.gaze_source = "none"
        self.face_detected = False
        self._face_detected_strict = False
        self._face_lost_time = 0.0
        self._sub_screen_entered_at = 0.0
        self._calibrating = False
        self._profile_selected = False
        self._settings = self._load_settings()

        # Current window dimensions
        init_w = self.winfo_width()
        init_h = self.winfo_height()
        self._true_width = init_w if init_w > 100 else WINDOW_WIDTH
        self._true_height = init_h if init_h > 100 else WINDOW_HEIGHT

        # Thread-safe camera data
        self._latest_camera_data = None
        self._camera_data_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._latest_debug_frame = None

        self._camera_fps = FPSCounter()
        self._ui_fps = FPSCounter()

        self._watchdog = CameraWatchdog()
        self._memory_monitor = MemoryMonitor()

        self._camera_thread: Optional[threading.Thread] = None
        self._shutdown_event = threading.Event()

        log_system_startup()
        logger.info("🚀 Initializing AURA v3.1 PRO system components...")

        self._profile_manager = ProfileManager()
        self.pipeline = L2CSPipeline()
        self.gaze = GazeProcessorV2(min_cutoff=1.0, beta=0.0, use_kalman=True)
        self.devices = DeviceController(profile_manager=self._profile_manager)
        self.toast = ToastNotification(self)

        self._cap: Optional[cv2.VideoCapture] = None
        self._init_camera()

        self._build_ui()

        self._camera_thread = threading.Thread(target=self._camera_loop, daemon=True)
        self._camera_thread.start()

        self.after(200, self._update_ui)
        self.after(200, self._show_debug_window)

        self._check_and_migrate_calibration()
        self._check_startup_flow()

        logger.info("✅ AURA system initialized successfully")

    # 🔴 NEW: Sync cursor overlay position with main window
    def _sync_cursor_overlay_position(self, event=None):
        """Sync cursor overlay position with main window."""
        if event is None or event.widget == self:
            x = self.winfo_x()
            y = self.winfo_y()
            w = self.winfo_width()
            h = self.winfo_height()
            if w > 100 and h > 100:
                self.cursor_overlay.geometry(f"{w}x{h}+{x}+{y}")

    def _on_window_resize(self, event):
        if event.widget == self:
            new_w = self.winfo_width()
            new_h = self.winfo_height()
            if new_w > 100 and new_h > 100:
                self._true_width = new_w
                self._true_height = new_h
                # Update cursor overlay size and position
                if hasattr(self, 'cursor_overlay'):
                    main_x = self.winfo_x()
                    main_y = self.winfo_y()
                    self.cursor_overlay.geometry(f"{new_w}x{new_h}+{main_x}+{main_y}")
                # Force screens to recalculate zones
                for screen in self.screens.values():
                    if hasattr(screen, 'get_zones'):
                        screen.get_zones.cache_clear() if hasattr(screen.get_zones, 'cache_clear') else None
                logger.debug(f"Window resized to {new_w}x{new_h}")

    def _check_exit_click(self, event):
        if event.x > self._true_width - 50 and event.y < 50:
            self._initiate_shutdown()

    def _init_camera(self):
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
        self._cap = cv2.VideoCapture(0)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        if not self._cap.isOpened():
            logger.error("❌ Failed to open camera!")
            raise RuntimeError("Camera initialization failed")
        logger.info("📷 Camera initialized")
        self._watchdog.update()

    def _load_settings(self) -> dict:
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load settings: {e}")
        return {"dwell_time": 3.0, "yaw_sensitivity": 1800, "pitch_sensitivity": 2500, "cursor_speed": 1.0, "language": "ar"}

    def _save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=2, ensure_ascii=False)
            logger.info("💾 Settings saved")
        except Exception as e:
            logger.error(f"Failed to save settings: {e}")

    def _check_and_migrate_calibration(self):
        old_cal = os.path.join(CALIBRATION_DIR, "user_calibration.json")
        if os.path.exists(old_cal):
            logger.info(f"📁 Found existing calibration at: {old_cal}")
            profile_cal = self._profile_manager.get_calibration_path()
            if not os.path.exists(profile_cal):
                os.makedirs(os.path.dirname(profile_cal), exist_ok=True)
                shutil.copy2(old_cal, profile_cal)
                logger.info(f"📁 Migrated calibration to profile: {profile_cal}")

    def _check_startup_flow(self):
        profiles = self._profile_manager.list_profiles()
        if len(profiles) == 1 and profiles[0] == "default":
            cal_path = self._profile_manager.get_calibration_path()
            if os.path.exists(cal_path):
                self._profile_manager.set_profile("default")
                self._profile_selected = True
                self._load_calibration_for_profile()
                self.show_screen("main")
                return
        self._show_profile_selector()

    def _show_profile_selector(self):
        profiles = self._profile_manager.list_profiles()
        def on_select(profile_name):
            self._profile_manager.set_profile(profile_name)
            self._profile_selected = True
            self.profile_selector.hide()
            self._load_calibration_for_profile()
            cal_path = self._profile_manager.get_calibration_path()
            if not os.path.exists(cal_path):
                self.after(500, self._show_calibration)
            else:
                self.show_screen("main")
        def on_new():
            dialog = tk.Toplevel(self)
            dialog.title(t("new_profile"))
            dialog.geometry("400x200")
            dialog.configure(bg=COLORS["bg_dark"])
            dialog.resizable(False, False)
            ctk.CTkLabel(dialog, text=t("profile_name"), font=("Arial", 18)).pack(pady=10)
            entry = ctk.CTkEntry(dialog, width=250)
            entry.pack(pady=10)
            def create():
                name = entry.get().strip()
                if name:
                    self._profile_manager.create_profile(name)
                    self._profile_manager.set_profile(name)
                    self._profile_selected = True
                    dialog.destroy()
                    self.profile_selector.hide()
                    self.after(500, self._show_calibration)
            ctk.CTkButton(dialog, text=t("save"), command=create).pack(pady=10)
            ctk.CTkButton(dialog, text=t("cancel"), command=dialog.destroy).pack(pady=5)
        self.profile_selector = ProfileSelectorScreen(self, on_select, on_new)
        self.profile_selector.set_profiles(profiles)
        self.profile_selector.show()

    def _show_calibration(self):
        self.cal_screen.show()
        self._calibrating = True

    def _build_ui(self):
        # Cursor overlay (transparent) - tracks main window position
        self.cursor_overlay = tk.Toplevel(self)
        self.cursor_overlay.overrideredirect(True)
        self.cursor_overlay.attributes("-transparentcolor", "magenta")
        self.cursor_overlay.attributes("-topmost", True)
        # Position overlay at same location as main window
        main_x = self.winfo_x()
        main_y = self.winfo_y()
        self.cursor_overlay.geometry(f"{self._true_width}x{self._true_height}+{main_x}+{main_y}")
        if platform.system() == "Windows":
            try:
                from ctypes import windll
                hwnd = windll.user32.GetParent(self.cursor_overlay.winfo_id())
                windll.user32.SetWindowLongW(hwnd, -20, windll.user32.GetWindowLongW(hwnd, -20) | 0x00080020)
            except Exception:
                pass
        self.cursor_canvas = tk.Canvas(self.cursor_overlay, bg="magenta", highlightthickness=0)
        self.cursor_canvas.pack(fill="both", expand=True)

        _back = lambda: self.show_screen("main")
        self.screens = {
            "main": MainScreen(self, commands={
                "light": self.on_light, "sos": self.on_sos, "water": self.on_water,
                "toilet": self.on_toilet, "pain": self.on_pain, "sleep": self.on_sleep,
                "curtain": self.on_curtain, "ac": self.on_ac_from_main, "tv": self.on_tv_from_main,
            }, canvas=self.cursor_canvas),
            "ac": ACScreen(self, commands={"back": _back, "up": self.on_ac_up, "down": self.on_ac_down}),
            "tv": TVScreen(self, commands={"back": _back, "ch_up": self.on_ch_up, "ch_down": self.on_ch_down,
                                           "vol_up": self.on_vol_up, "vol_down": self.on_vol_down}),
            "sleep": SleepScreen(self),
            "settings": SettingsScreen(self, commands={"save_settings": self._save_settings_from_ui, "back": _back},
                                       current_settings=self._settings),
        }
        self.cal_screen = CalibrationScreen(self, self.gaze)
        self.cal_screen.on_complete = self._on_calibration_complete
        self.cal_screen.on_skip = self._on_calibration_skip
        self.status_bar = SystemStatusBar(self)

    def _load_calibration_for_profile(self):
        wizard_cal = os.path.join(CALIBRATION_DIR, "user_calibration.json")
        profile_cal = self._profile_manager.get_calibration_path()

        if os.path.exists(wizard_cal):
            try:
                if not os.path.exists(profile_cal) or os.path.getmtime(wizard_cal) > os.path.getmtime(profile_cal):
                    import shutil
                    shutil.copy2(wizard_cal, profile_cal)
                    logger.info("🔄 Synced new Wizard JSON to active profile!")
            except Exception as e:
                logger.error(f"Sync error: {e}")

        result = CalibrationResult.load(profile_cal)
        if result:
            self.gaze.apply_calibration(offset_x=result.offset_x, offset_y=result.offset_y,
                                        yaw_sensitivity=result.yaw_sensitivity,
                                        pitch_sensitivity=result.pitch_sensitivity,
                                        points_data=result.points_data)
            logger.info(f"✅ Calibration loaded for profile: {self._profile_manager.get_profile()}")
        else:
            logger.info("ℹ️ No saved calibration — will run wizard")

    def _on_calibration_complete(self, result: CalibrationResult):
        self._calibrating = False
        cal_path = self._profile_manager.get_calibration_path()
        result.save(cal_path)
        self.gaze.apply_calibration(offset_x=result.offset_x, offset_y=result.offset_y,
                                    yaw_sensitivity=result.yaw_sensitivity,
                                    pitch_sensitivity=result.pitch_sensitivity)
        logger.info("🎯 Calibration applied")
        self.toast.show(t("calibration_complete"), color="#10B981")
        self.show_screen("main")

    def _on_calibration_skip(self):
        self._calibrating = False
        self.show_screen("main")

    def show_screen(self, name: str):
        leaving = self.screens.get(self.current_screen)
        if leaving and hasattr(leaving, "reset_all_buttons"):
            leaving.reset_all_buttons()
        for screen in self.screens.values():
            screen.hide()
        self.screens[name].show()
        self.current_screen = name
        self.gaze.current_zone = None
        self.gaze.zone_start_time = 0.0
        if name in ("ac", "tv"):
            self._sub_screen_entered_at = time.time()
        else:
            self._sub_screen_entered_at = 0.0
        self.after(150, self.update_idletasks)

    def _camera_loop(self):
        logger.info("📷 Camera thread started")
        while self.is_running and not self._shutdown_event.is_set():
            try:
                if self._watchdog.check():
                    if self._watchdog.can_restart():
                        logger.warning("🔄 Watchdog triggered — force restarting camera...")
                        try:
                            self._cap.release()
                        except Exception:
                            pass
                        time.sleep(CAMERA_RESTART_DELAY)
                        self._init_camera()
                        self._watchdog.reset_counter()
                        continue
                    else:
                        logger.critical("🚫 Camera unrecoverable — stopping camera thread")
                        break
                ret, frame = self._cap.read()
                if not ret:
                    logger.warning("⚠️ Camera read failed — attempting recovery...")
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    time.sleep(CAMERA_RESTART_DELAY)
                    self._init_camera()
                    continue
                self._watchdog.update()
                frame = cv2.resize(frame, (CAMERA_WIDTH, CAMERA_HEIGHT))
                frame = cv2.flip(frame, CAMERA_FLIP)
                data = self.pipeline.process_frame(frame)
                with self._camera_data_lock:
                    self._latest_camera_data = {
                        "face_detected": data["face_detected"],
                        "yaw_deg": data["yaw_deg"],
                        "pitch_deg": data["pitch_deg"],
                        "source": data.get("source", "none"),
                        "data": data,
                    }
                debug_frame = draw_debug_overlay(frame.copy(), data)
                with self._frame_lock:
                    self._latest_debug_frame = debug_frame
                self._camera_fps.tick()
                time.sleep(FRAME_DELAY)
            except Exception as e:
                logger.error(f"Camera loop error: {e}")
                time.sleep(1.0)
        logger.info("📷 Camera thread stopped")

    # 🔴 IMPROVED: Safe debug window with existence check
    def _show_debug_window(self):
        if not self.is_running or self._shutdown_event.is_set():
            return
        try:
            win_name = "AURA Camera Monitor"
            # Check if window exists before imshow
            try:
                if cv2.getWindowProperty(win_name, cv2.WND_PROP_VISIBLE) < 1:
                    self.after(30, self._show_debug_window)
                    return
            except Exception:
                # Window doesn't exist, create it
                cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
                if not hasattr(self, "_debug_window_moved"):
                    cv2.moveWindow(win_name, 50, 50)
                    cv2.resizeWindow(win_name, 480, 360)
                    self._debug_window_moved = True

            with self._frame_lock:
                frame = self._latest_debug_frame.copy() if self._latest_debug_frame is not None else None
            if frame is not None:
                fps = self._camera_fps.get_fps()
                cv2.putText(frame, f"Camera FPS: {fps:.1f}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(frame, f"UI FPS: {self._ui_fps.get_fps():.1f}", (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(frame, f"RAM: {self._get_ram_str()}", (10, 90),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 1)
                cv2.putText(frame, f"ONNX: {USE_ONNX}", (10, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)
                cv2.putText(frame, f"Face: {self.face_detected}", (10, 150),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0) if self.face_detected else (0, 0, 255), 1)
                cv2.imshow(win_name, frame)
                cv2.waitKey(1)
        except Exception as e:
            logger.error(f"Debug window error: {e}")
        self.after(30, self._show_debug_window)

    def _get_ram_str(self) -> str:
        if PSUTIL_AVAILABLE:
            try:
                mem = psutil.Process().memory_info().rss / (1024 * 1024)
                return f"{mem:.0f}MB"
            except Exception:
                pass
        return "N/A"

    def _update_ui(self):
        if not self.is_running or self._shutdown_event.is_set():
            return
        self._memory_monitor.check()
        self.cursor_canvas.delete("gaze_cursor")
        self.cursor_canvas.delete("dwell_arc")

        face_detected = False
        yaw_deg = 0.0
        pitch_deg = 0.0
        source = "none"
        cam_data_for_cal = None
        with self._camera_data_lock:
            if self._latest_camera_data is not None:
                face_detected = self._latest_camera_data["face_detected"]
                yaw_deg = self._latest_camera_data["yaw_deg"]
                pitch_deg = self._latest_camera_data["pitch_deg"]
                source = self._latest_camera_data["source"]
                cam_data_for_cal = self._latest_camera_data.get("data")

        if self._calibrating and hasattr(self.cal_screen, 'update_lighting_status') and cam_data_for_cal is not None:
            try:
                self.cal_screen.update_lighting_status(cam_data_for_cal)
            except Exception as e:
                logger.debug(f"Lighting check error: {e}")

        # Pass face_detected flag to gaze processor
        self.gaze.update(yaw_deg, pitch_deg, SCREEN_WIDTH, SCREEN_HEIGHT, face_detected=face_detected)
        self.gaze_source = source
        self.face_detected = face_detected

        # Update strict face detection for command blocking
        now = time.time()
        if face_detected:
            self._face_detected_strict = True
            self._face_lost_time = 0.0
        else:
            if self._face_lost_time == 0.0:
                self._face_lost_time = now
            elapsed = now - self._face_lost_time
            self._face_detected_strict = elapsed < BLINK_TOLERANCE_SEC

        gx, gy = self.gaze.gaze_x, self.gaze.gaze_y

        if not self._profile_selected or self._calibrating:
            if self._face_detected_strict:
                draw_gaze_cursor(self.cursor_canvas, gx, gy)
            self.after(UI_REFRESH_MS, self._update_ui)
            return

        self._ui_fps.tick()
        self.status_bar.update(face_detected=self.face_detected, gaze_source=self.gaze_source,
                               mqtt_connected=self.devices.mqtt_connected, screen_name=self.current_screen)

        if self.current_screen in ("ac", "tv") and self._sub_screen_entered_at > 0:
            if now - self._sub_screen_entered_at >= SUB_SCREEN_TIMEOUT:
                self.show_screen("main")
                self.after(UI_REFRESH_MS, self._update_ui)
                return

        if self.current_screen == "sleep":
            center_x = self._true_width // 2
            center_y = self._true_height // 2
            dist = ((gx - center_x)**2 + (gy - center_y)**2) ** 0.5
            if dist < 120:
                triggered = self.gaze.update_dwell("wake")
                if triggered and self._face_detected_strict:
                    self.show_screen("main")
            else:
                self.gaze.current_zone = None
                self.gaze.zone_start_time = 0.0
        else:
            screen = self.screens.get(self.current_screen)
            if screen:
                zones = screen.get_zones()
                detected = self.gaze.check_zone(zones)
                triggered = self.gaze.update_dwell(detected)
                progress = self.gaze.get_progress()

                if self.current_screen == "main":
                    main_s: MainScreen = self.screens["main"]
                    main_s.tick_dwell_visuals(self.gaze.current_zone, progress)
                    for zone_id in main_s.buttons:
                        cooling = self.gaze.is_zone_on_cooldown(zone_id)
                        main_s.set_cooldown_visual(zone_id, cooling)
                elif self.current_screen in ("ac", "tv", "settings"):
                    screen.tick_dwell_visuals(self.gaze.current_zone, progress)

                if triggered and self._face_detected_strict:
                    self._execute(triggered)
                elif triggered and not self._face_detected_strict:
                    logger.warning("⚠️ Command blocked - no face detected")

        if self._face_detected_strict:
            draw_gaze_cursor(self.cursor_canvas, gx, gy)
            progress = self.gaze.get_progress()
            if progress > 0:
                draw_progress_arc(self.cursor_canvas, gx, gy, progress)

        self.after(UI_REFRESH_MS, self._update_ui)

    def _execute(self, zone_id: str):
        if not self._face_detected_strict:
            logger.warning(f"🚫 BLOCKED: {zone_id} - no face detected")
            return
        cmd_map = {}
        if self.current_screen == "main":
            cmd_map = {"light": self.on_light, "sos": self.on_sos, "water": self.on_water,
                       "toilet": self.on_toilet, "pain": self.on_pain, "sleep": self.on_sleep,
                       "curtain": self.on_curtain, "ac": self.on_ac_from_main, "tv": self.on_tv_from_main}
        elif self.current_screen == "ac":
            cmd_map = {"back": lambda: self.show_screen("main"), "up": self.on_ac_up, "down": self.on_ac_down}
        elif self.current_screen == "tv":
            cmd_map = {"back": lambda: self.show_screen("main"), "up": self.on_ch_up, "down": self.on_ch_down,
                       "left": self.on_vol_down, "right": self.on_vol_up}
        elif self.current_screen == "settings":
            cmd_map = {"save_settings": self._save_settings_from_ui, "back": lambda: self.show_screen("main")}
        cmd = cmd_map.get(zone_id)
        if cmd:
            logger.info(f"✅ EXECUTING: {zone_id} (face detected)")
            cmd()
            if zone_id in ("sos", "water", "toilet", "pain"):
                self.toast.show("Request sent successfully", color="#10B981")
            elif zone_id == "sos":
                self.toast.show("Emergency alert sent", color="#EF4444")
            else:
                self.toast.show("Command executed", color="#10B981")

    def _save_settings_from_ui(self):
        settings_screen = self.screens["settings"]
        new_settings = settings_screen.get_settings()
        self._settings.update(new_settings)
        self._save_settings()
        self.gaze.apply_calibration(yaw_sensitivity=new_settings["yaw_sensitivity"],
                                    pitch_sensitivity=new_settings["pitch_sensitivity"])
        self.toast.show("Settings saved", color="#10B981")
        self.show_screen("main")

    def on_light(self): self.devices.toggle_light()
    def on_sos(self): self.devices.emergency_call()
    def on_water(self): self.devices.request_water()
    def on_toilet(self): self.devices.request_toilet()
    def on_pain(self): self.devices.request_pain()
    def on_sleep(self): self.show_screen("sleep")
    def on_curtain(self): logger.info("🪟 Curtain toggled")
    def on_ac_from_main(self): self.show_screen("ac")
    def on_tv_from_main(self): self.show_screen("tv")
    def on_ac_up(self): self.devices.ac_increase_temp()
    def on_ac_down(self): self.devices.ac_decrease_temp()
    def on_ch_up(self): self.devices.tv_channel_up()
    def on_ch_down(self): self.devices.tv_channel_down()
    def on_vol_up(self): self.devices.tv_volume_up()
    def on_vol_down(self): self.devices.tv_volume_down()

    def _initiate_shutdown(self):
        if self._shutdown_initiated:
            return
        self._shutdown_initiated = True
        logger.info("🛑 Shutdown initiated...")
        self.destroy()

    def destroy(self):
        if self._shutdown_initiated and not self.is_running:
            return
        self._shutdown_initiated = True
        logger.info("👋 AURA shutting down...")
        self.is_running = False
        self._shutdown_event.set()
        if self._camera_thread and self._camera_thread.is_alive():
            self._camera_thread.join(timeout=3.0)
        try:
            if self._cap:
                self._cap.release()
        except Exception:
            pass
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        try:
            self.devices.shutdown()
        except Exception:
            pass
        try:
            self.pipeline.release()
        except Exception:
            pass
        gc.collect()
        log_system_shutdown(exit_code=0)
        super().destroy()
        sys.exit(0)


def main():
    try:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        app = AURAEyeHubV2()
        app.mainloop()
    except Exception as e:
        logger.critical(f"FATAL: Application crashed: {e}")
        logger.critical(traceback.format_exc())
        sys.exit(1)

if __name__ == "__main__":
    main()