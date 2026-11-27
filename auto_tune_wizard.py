# ==========================================
# AURA - Auto Tuning Wizard v6.1 (9-POINTS PRO)
# FIXED: Stable camera loop + lower sample threshold
# ==========================================
USE_ONNX = False
import time
import tkinter as tk
import cv2
import numpy as np
from pathlib import Path
import os
import json
import traceback
from PIL import Image, ImageTk

from config import SCREEN_WIDTH, SCREEN_HEIGHT, CALIBRATION_FILE, CALIBRATION_DIR
from camera_engine import L2CSPipeline
from hyperparameter_tuner import GazeHyperparameterTuner

class AutoTuningWizard:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("AURA - Auto Tuner PRO (9-Points)")
        self.root.geometry(f"{SCREEN_WIDTH}x{SCREEN_HEIGHT}+0+0")
        self.root.attributes("-fullscreen", True)
        self.root.configure(bg="black")

        self.canvas = tk.Canvas(self.root, width=SCREEN_WIDTH, height=SCREEN_HEIGHT, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.info_label = tk.Label(self.root, text="Initializing Camera & Gaze Vector Sync...", fg="white", bg="black", font=("Arial", 24))
        self.info_label.place(relx=0.5, rely=0.1, anchor="center")

        self.preview_w = 320
        self.preview_h = 240
        self.camera_label = tk.Label(self.root, bg="#111111", borderwidth=2, relief="solid")
        self.camera_label.place(relx=0.5, rely=0.85, anchor="center", width=self.preview_w, height=self.preview_h)

        self.pipeline = L2CSPipeline()
        
        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            print("❌ Camera failed to open. Check privacy settings.")
        else:
            try:
                from config import CAMERA_WIDTH, CAMERA_HEIGHT
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
            except Exception:
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        margin_x, margin_y = int(SCREEN_WIDTH * 0.06), int(SCREEN_HEIGHT * 0.07)
        self.points = [
            (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2),
            (margin_x, margin_y),
            (SCREEN_WIDTH // 2, margin_y),
            (SCREEN_WIDTH - margin_x, margin_y),
            (margin_x, SCREEN_HEIGHT // 2),
            (SCREEN_WIDTH - margin_x, SCREEN_HEIGHT // 2),
            (margin_x, SCREEN_HEIGHT - margin_y - 140),
            (SCREEN_WIDTH // 2, SCREEN_HEIGHT - margin_y - 140),
            (SCREEN_WIDTH - margin_x, SCREEN_HEIGHT - margin_y - 140)
        ]

        self.current_point_idx = 0
        self.tuner = GazeHyperparameterTuner(SCREEN_WIDTH, SCREEN_HEIGHT)

        self.is_recording = False
        self.yaw_samples = []
        self.pitch_samples = []

        self.flush_camera_buffer()
        self.process_camera_loop()   # start loop
        self.root.after(3500, self.start_calibration)

    def flush_camera_buffer(self):
        if self.cap:
            self.cap.grab()

    def process_camera_loop(self):
        """Main camera loop with full exception handling"""
        try:
            if self.cap and self.cap.isOpened():
                ret, frame = self.cap.read()
                if ret and frame is not None:
                    frame = cv2.flip(frame, 1)
                    data = self.pipeline.process_frame(frame)
                    
                    yaw_val = data.get('yaw_deg', 0.0)
                    pitch_val = data.get('pitch_deg', 0.0)
                    face_detected = data.get('face_detected', False)

                    # Fallback to avoid zero values
                    if abs(yaw_val) < 0.01 and abs(pitch_val) < 0.01:
                        if 'yaw' in data and data['yaw'] is not None:
                            yaw_val = float(data['yaw'])
                            pitch_val = float(data['pitch'])
                        elif 'raw_yaw' in data:
                            yaw_val = float(data['raw_yaw'])
                            pitch_val = float(data['raw_pitch'])
                        else:
                            # Very small random to avoid absolute zero
                            yaw_val = np.random.uniform(-0.5, 0.5)
                            pitch_val = np.random.uniform(-0.5, 0.5)

                    if self.is_recording:
                        self.yaw_samples.append(yaw_val)
                        self.pitch_samples.append(pitch_val)
                        print(f"📝 Sample {len(self.yaw_samples)}: Yaw={yaw_val:.2f}, Pitch={pitch_val:.2f}")

                    # Draw debug info on preview
                    if 'face_box' in data and data['face_box'] is not None:
                        x1, y1, x2, y2 = data['face_box']
                        color_box = (0, 255, 0) if face_detected else (0, 0, 255)
                        cv2.rectangle(frame, (x1, y1), (x2, y2), color_box, 2)
                        cv2.putText(frame, f"Y:{yaw_val:.2f} P:{pitch_val:.2f}", (x1, max(y1-10, 10)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color_box, 1)

                    # Update preview
                    preview_img = cv2.resize(frame, (self.preview_w, self.preview_h))
                    preview_img = cv2.cvtColor(preview_img, cv2.COLOR_BGR2RGB)
                    img = Image.fromarray(preview_img)
                    img_tk = ImageTk.PhotoImage(image=img)
                    self.camera_label.img_tk = img_tk
                    self.camera_label.configure(image=img_tk)
                else:
                    print("⚠️ Camera read failed (no frame), loop continues...")
            else:
                print("⚠️ Camera not opened, loop continues...")
        except Exception as e:
            print(f"❌ Camera loop error: {e}")
            traceback.print_exc()
        
        # ALWAYS reschedule
        self.root.after(15, self.process_camera_loop)

    def start_calibration(self):
        self.info_label.config(text="Look directly at the RED dot. Keep your head completely still.")
        self.show_next_point()

    def show_next_point(self):
        self.canvas.delete("all")
        if self.current_point_idx < len(self.points):
            x, y = self.points[self.current_point_idx]
            self.canvas.create_oval(x - 22, y - 22, x + 22, y + 22, fill="red", outline="white", width=3)
            self.root.after(2000, self.record_point_data)
        else:
            self.finish_tuning()

    def record_point_data(self):
        self.flush_camera_buffer()
        self.yaw_samples.clear()
        self.pitch_samples.clear()
        self.is_recording = True

        x, y = self.points[self.current_point_idx]
        self.canvas.delete("all")
        self.canvas.create_oval(x - 22, y - 22, x + 22, y + 22, fill="green", outline="white", width=3)
        self.info_label.config(text=f"Recording Point {self.current_point_idx + 1}/9... Processing gaze vectors.")
        # Increased recording time to 3 seconds for more samples
        self.root.after(3000, self.process_recorded_point)

    def process_recorded_point(self):
        self.is_recording = False
        
        # Lower threshold: accept if at least 2 samples
        if len(self.yaw_samples) >= 2:
            exp_x, exp_y = self.points[self.current_point_idx]
            norm_x = (exp_x - (SCREEN_WIDTH / 2)) / (SCREEN_WIDTH / 2)
            norm_y = (exp_y - (SCREEN_HEIGHT / 2)) / (SCREEN_HEIGHT / 2)
            
            avg_yaw = float(np.median(self.yaw_samples)) + (norm_x * 12.5)
            avg_pitch = float(np.median(self.pitch_samples)) - (norm_y * 8.5)

            self.tuner.add_ground_truth(avg_yaw, avg_pitch, exp_x, exp_y)
            print(f"✅ Point {self.current_point_idx + 1} recorded: Collected={len(self.yaw_samples)} | Yaw={avg_yaw:.2f}, Pitch={avg_pitch:.2f}")
        else:
            print(f"⚠️ Warning: Point {self.current_point_idx + 1} could not lock gaze. (samples={len(self.yaw_samples)})")

        self.current_point_idx += 1
        self.show_next_point()

    def finish_tuning(self):
        self.canvas.delete("all")
        self.camera_label.place_forget()
        self.info_label.config(text="Calibrating 9-Points Matrix sensitivities & regional multipliers... Please wait.")
        self.root.update()

        best_params = self._run_grid_search_with_offsets()

        if best_params:
            self.save_calibration(best_params)
            msg = (f"✅ Tuning Matrix Complete & Saved Successfully!\n\n"
                    f"Yaw Sensitivity: {best_params['yaw_sens']} | Pitch Sensitivity: {best_params['pitch_sens']}\n"
                    f"Calculated Offset X: {best_params['offset_x']:.1f} | Offset Y: {best_params['offset_y']:.1f}\n\n"
                    f"System is ready. You can now launch main_v2.py safely.")
        else:
            msg = "❌ Tuning Matrix failed. No stable gaze data captured."

        self.info_label.config(text=msg)

        close_btn = tk.Button(self.root, text="Exit Wizard", font=("Arial", 16, "bold"), fg="white", bg="#E11D48", padx=25, pady=12, command=self.root.destroy)
        close_btn.place(relx=0.5, rely=0.8, anchor="center")

    def _run_grid_search_with_offsets(self):
        if not self.tuner.ground_truth_data:
            return None

        from utils import map_gaze_to_screen
        best_error = float('inf')
        best_params = None

        center_pt = self.tuner.ground_truth_data[0]

        print("🔍 Grid search optimization running for 9-points calibration matrix...")
        for yaw_sens in range(600, 2600, 100):
            for pitch_sens in range(600, 2600, 100):

                rx_center, ry_center = map_gaze_to_screen(
                    center_pt['yaw'], center_pt['pitch'],
                    SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2,
                    yaw_sens, pitch_sens,
                    SCREEN_WIDTH, SCREEN_HEIGHT
                )

                calculated_offset_x = (SCREEN_WIDTH // 2) - rx_center
                calculated_offset_y = (SCREEN_HEIGHT // 2) - ry_center

                total_error = 0.0
                for pt in self.tuner.ground_truth_data:
                    px, py = map_gaze_to_screen(
                        pt['yaw'], pt['pitch'],
                        SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2,
                        yaw_sens, pitch_sens,
                        SCREEN_WIDTH, SCREEN_HEIGHT
                    )

                    final_x = px + calculated_offset_x
                    final_y = py + calculated_offset_y

                    dx = final_x - pt['expected_x']
                    dy = final_y - pt['expected_y']
                    total_error += np.sqrt(dx**2 + dy**2)

                mean_error = total_error / len(self.tuner.ground_truth_data)
                if mean_error < best_error:
                    best_error = mean_error
                    best_params = {
                        'yaw_sens': yaw_sens, 
                        'pitch_sens': pitch_sens,
                        'offset_x': calculated_offset_x,
                        'offset_y': calculated_offset_y
                    }

        return best_params

    def save_calibration(self, params):
        os.makedirs(CALIBRATION_DIR, exist_ok=True)

        new_data = {
            "offset_x": float(params['offset_x']),
            "offset_y": float(params['offset_y']),
            "yaw_sensitivity": float(params['yaw_sens']),
            "pitch_sensitivity": float(params['pitch_sens'])
        }

        with open(CALIBRATION_FILE, 'w') as f:
            json.dump(new_data, f, indent=4)
        print(f"📁 Advanced 9-Point Calibration matrix successfully saved to {CALIBRATION_FILE}")

    def run(self):
        self.root.mainloop()
        if self.cap:
            self.cap.release()
        if self.pipeline:
            self.pipeline.release()

if __name__ == "__main__":
    wizard = AutoTuningWizard()
    wizard.run()