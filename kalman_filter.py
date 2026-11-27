# ==========================================
# Kalman Filter for Eye Tracking
# Uses OpenCV cv2.KalmanFilter for prediction + correction
# ==========================================

import cv2
import numpy as np


class KalmanGazeFilter:
    """
    Kalman filter optimized for gaze tracking.
    State: [x, y, vx, vy]  (position + velocity)
    Measurement: [x, y]    (raw gaze coordinates)
    """

    def __init__(self, process_noise: float = 1e-4, measurement_noise: float = 1e-1):
        self.kf = cv2.KalmanFilter(4, 2)
        self.kf.transitionMatrix = np.array([
            [1, 0, 1, 0],
            [0, 1, 0, 1],
            [0, 0, 1, 0],
            [0, 0, 0, 1],
        ], dtype=np.float32)
        self.kf.measurementMatrix = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0],
        ], dtype=np.float32)
        self.kf.processNoiseCov = np.eye(4, dtype=np.float32) * process_noise
        self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * measurement_noise
        self.kf.errorCovPost = np.eye(4, dtype=np.float32)
        self.initialized = False

    def predict(self) -> tuple[float, float]:
        prediction = self.kf.predict()
        # prediction is shape (4, 1) or (4,)
        # Convert to scalars safely
        x = float(prediction[0]) if prediction.ndim == 1 else float(prediction[0, 0])
        y = float(prediction[1]) if prediction.ndim == 1 else float(prediction[1, 0])
        return x, y

    def update(self, x: float, y: float) -> tuple[float, float]:
        measurement = np.array([[x], [y]], dtype=np.float32)
        if not self.initialized:
            self.kf.statePost = np.array([[x], [y], [0], [0]], dtype=np.float32)
            self.initialized = True
        self.kf.predict()
        self.kf.correct(measurement)
        # statePost is shape (4,1)
        state = self.kf.statePost
        x_out = float(state[0]) if state.ndim == 1 else float(state[0, 0])
        y_out = float(state[1]) if state.ndim == 1 else float(state[1, 0])
        return x_out, y_out

    def reset(self, x: float = 0.0, y: float = 0.0):
        self.kf.statePost = np.array([[x], [y], [0], [0]], dtype=np.float32)
        self.kf.errorCovPost = np.eye(4, dtype=np.float32)
        self.initialized = False


class HybridGazeFilter:
    """Hybrid: One Euro for smoothing + Kalman for prediction during loss."""

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0):
        from one_euro_filter import OneEuroFilter2D
        self.euro = OneEuroFilter2D(min_cutoff, beta)
        self.kalman = KalmanGazeFilter()
        self.last_valid = (0.0, 0.0)
        self.frames_lost = 0
        self.max_prediction_frames = 10

    def update(self, x: float, y: float, face_detected: bool = True) -> tuple[int, int]:
        import time
        if face_detected:
            self.frames_lost = 0
            sx, sy = self.euro(x, y, time.time())
            self.kalman.update(x, y)
            self.last_valid = (sx, sy)
            return int(sx), int(sy)
        else:
            self.frames_lost += 1
            if self.frames_lost <= self.max_prediction_frames:
                px, py = self.kalman.predict()
                return int(px), int(py)
            else:
                return int(self.last_valid[0]), int(self.last_valid[1])

    def reset(self, x: float = 0.0, y: float = 0.0):
        self.euro.reset(x, y)
        self.kalman.reset(x, y)
        self.last_valid = (x, y)
        self.frames_lost = 0