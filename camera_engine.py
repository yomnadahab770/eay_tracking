#!/usr/bin/env python3
# ==========================================
# AURA - Eye Tracking Control Hub v3.1 PRO
# Camera Engine: L2CS-Net/ONNX PRIMARY + MediaPipe Fallback
# L2CS/ONNX provides accurate gaze estimation as primary source
# MediaPipe used as robust fallback when L2CS fails
# ==========================================

import cv2
import numpy as np
import time

from config import (
    L2CS_WEIGHTS_PATH, ONNX_MODEL_PATH, USE_ONNX,
    CAMERA_WIDTH, CAMERA_HEIGHT,
    HEAD_YAW_WEIGHT, HEAD_PITCH_WEIGHT,
    L2CS_FRAME_SKIP,
)
from logger_setup import logger

# ─── Robust MediaPipe Import ───────────────────────────────────────────────
try:
    import mediapipe as mp
    logger.info("✅ MediaPipe imported successfully")
    MP_AVAILABLE = True
except Exception as e:
    logger.error(f"❌ MediaPipe import failed: {e}")
    MP_AVAILABLE = False
    mp = None

# ─── ONNX Runtime Import ────────────────────────────────────────────────────
try:
    import onnxruntime as ort
    ONNX_AVAILABLE = True
    logger.info("✅ ONNX Runtime available")
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("⚠️ onnxruntime not installed. Install with: pip install onnxruntime")

# ─── PyTorch Import (fallback) ──────────────────────────────────────────────
try:
    import torch
    import torch.nn as nn
    from torchvision import transforms
    from torch.nn.functional import softmax
    TORCH_AVAILABLE = True
    logger.info("✅ PyTorch available")
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("⚠️ torch not installed. Install with: pip install torch torchvision")


# ─── L2CS-Net Architecture (PyTorch) ───────────────────────────────────────

class L2CSNet(nn.Module):
    def __init__(self):
        super().__init__()
        from torchvision.models import resnet50
        self.backbone = resnet50(weights=None)
        self.backbone.fc = nn.Identity()
        self.fc_yaw_gaze = nn.Linear(2048, 90)
        self.fc_pitch_gaze = nn.Linear(2048, 90)

    def forward(self, x):
        feat = self.backbone(x)
        yaw = self.fc_yaw_gaze(feat)
        pitch = self.fc_pitch_gaze(feat)
        return yaw, pitch


# ─── Main Pipeline ───────────────────────────────────────────────────────────

class L2CSPipeline:
    def __init__(self, weights_path: str = L2CS_WEIGHTS_PATH, onnx_path: str = ONNX_MODEL_PATH):
        self.device = None
        self.net = None
        self.onnx_session = None
        self._use_onnx = USE_ONNX and ONNX_AVAILABLE
        self._last_successful_frame_time = 0.0
        self._frame_counter = 0
        self._l2cs_skip = L2CS_FRAME_SKIP
        self._last_l2cs_result = None

        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

        # 🔴 PRIMARY: Load L2CS/ONNX first
        if self._use_onnx and ONNX_AVAILABLE:
            self._load_onnx(onnx_path)

        if not self._use_onnx and TORCH_AVAILABLE:
            self._load_pytorch(weights_path)
        elif not self._use_onnx and not TORCH_AVAILABLE:
            logger.warning("⚠️ No L2CS inference engine — will use MediaPipe fallback only.")

        if TORCH_AVAILABLE and not self._use_onnx:
            self.transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((448, 448)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
            self.idx_90 = torch.arange(90, dtype=torch.float32)
            if self.device:
                self.idx_90 = self.idx_90.to(self.device)

        # MediaPipe Face Mesh for fallback and face detection
        if MP_AVAILABLE:
            try:
                self.face_mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=False, max_num_faces=1,
                    refine_landmarks=True, min_detection_confidence=0.5, min_tracking_confidence=0.5
                )
            except Exception as e:
                self.face_mesh = None
        else:
            self.face_mesh = None

    def _load_onnx(self, onnx_path: str):
        try:
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
            self.onnx_session = ort.InferenceSession(onnx_path, providers=providers)
            logger.info(f"✅ ONNX model loaded (PRIMARY): {onnx_path}")
        except Exception as e:
            logger.warning(f"⚠️ ONNX load failed: {e}. Will try PyTorch.")
            self._use_onnx = False

    def _load_pytorch(self, weights_path: str):
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        try:
            checkpoint = torch.load(weights_path, map_location=self.device, weights_only=False)
            if isinstance(checkpoint, dict) and 'state_dict' in checkpoint:
                state_dict = checkpoint['state_dict']
            else:
                state_dict = checkpoint if isinstance(checkpoint, dict) else checkpoint.state_dict()

            new_state_dict = {}
            for k, v in state_dict.items():
                if not k.startswith('backbone.') and not k.startswith('fc_'):
                    new_state_dict[f"backbone.{k}"] = v
                else:
                    new_state_dict[k] = v

            net = L2CSNet()
            net.load_state_dict(new_state_dict, strict=False)
            self.net = net.eval().to(self.device)
            logger.info("✅ PyTorch L2CS-Net loaded (PRIMARY)")
        except Exception as e:
            logger.warning(f"⚠️ L2CS load failed: {e}. Will use MediaPipe fallback.")

    def _apply_clahe(self, frame: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l = self._clahe.apply(l)
        lab = cv2.merge([l, a, b])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    def _run_onnx(self, face_img: np.ndarray) -> tuple[float, float] | None:
        try:
            img_rgb = cv2.cvtColor(face_img, cv2.COLOR_BGR2RGB)
            img_resized = cv2.resize(img_rgb, (448, 448))
            img_norm = img_resized.astype(np.float32) / 255.0
            img_norm = (img_norm - np.array([0.485, 0.456, 0.406])) / np.array([0.229, 0.224, 0.225])
            img_input = np.transpose(img_norm, (2, 0, 1))
            img_input = np.expand_dims(img_input, axis=0)

            outputs = self.onnx_session.run(None, {"input": img_input})
            yaw_probs = self._softmax(outputs[0][0])
            pitch_probs = self._softmax(outputs[1][0])

            yaw_deg = float(np.sum(yaw_probs * np.arange(90)) * 4 - 180)
            pitch_deg = float(np.sum(pitch_probs * np.arange(90)) * 4 - 90)
            return yaw_deg, pitch_deg
        except Exception as e:
            return None

    @staticmethod
    def _softmax(x):
        exp_x = np.exp(x - np.max(x))
        return exp_x / np.sum(exp_x)

    def _run_l2cs(self, face_img: np.ndarray) -> tuple[float, float] | None:
        if self._use_onnx and self.onnx_session:
            return self._run_onnx(face_img)
        if not TORCH_AVAILABLE or self.net is None:
            return None
        try:
            img_rgb = cv2.cvtColor(face_img, cv2.COLOR_BGR2RGB)
            img_tensor = self.transform(img_rgb).unsqueeze(0).to(self.device)
            with torch.no_grad():
                output = self.net(img_tensor)
            if isinstance(output, (tuple, list)) and len(output) == 2:
                yaw_logits, pitch_logits = output
                yaw_deg = (torch.sum(softmax(yaw_logits, dim=1) * self.idx_90, dim=1) * 4 - 180).item()
                pitch_deg = (torch.sum(softmax(pitch_logits, dim=1) * self.idx_90, dim=1) * 4 - 90).item()
                return yaw_deg, pitch_deg
            return None
        except Exception as e:
            return None

    def _get_head_pose(self, lm, w: int, h: int) -> tuple[float, float]:
        model_pts = np.array([[0.0, 0.0, 0.0], [0.0, -63.6, -12.5], [-43.3, 32.7, -26.0], [43.3, 32.7, -26.0], [-28.9, -28.9, -24.1], [28.9, -28.9, -24.1]], dtype=np.float64)
        ids = [1, 152, 226, 446, 57, 287]
        img_pts = np.array([[lm[i].x * w, lm[i].y * h] for i in ids], dtype=np.float64)
        cam = np.array([[w, 0, w/2], [0, w, h/2], [0, 0, 1]], dtype=np.float64)
        ok, rvec, tvec = cv2.solvePnP(model_pts, img_pts, cam, np.zeros((4, 1)), flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok: return 0.0, 0.0
        rmat, _ = cv2.Rodrigues(rvec)
        _, _, _, _, _, _, euler = cv2.decomposeProjectionMatrix(cv2.hconcat([rmat, tvec]))
        return float(euler[1][0]), float(euler[0][0])

    def process_frame(self, frame: np.ndarray) -> dict:
        h, w = frame.shape[:2]
        frame = self._apply_clahe(frame)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        out = {'face_detected': False, 'yaw_deg': 0.0, 'pitch_deg': 0.0, 'source': 'none'}

        if not MP_AVAILABLE or self.face_mesh is None: return out

        try: res = self.face_mesh.process(rgb)
        except Exception as e: return out

        if not res.multi_face_landmarks: return out

        lm = res.multi_face_landmarks[0].landmark
        out['face_detected'] = True
        self._last_successful_frame_time = time.time()

        xs = [l.x for l in lm]; ys = [l.y for l in lm]
        x1, y1 = max(0, int(min(xs) * w) - 20), max(0, int(min(ys) * h) - 20)
        x2, y2 = min(w, int(max(xs) * w) + 20), min(h, int(max(ys) * h) + 20)
        out['box'] = (x1, y1, x2, y2)
        out['nose'] = (int(lm[1].x * w), int(lm[1].y * h))

        self._frame_counter += 1
        use_l2cs = (self._frame_counter % self._l2cs_skip == 0) or (self._last_l2cs_result is None)

        # ─── PRIMARY: L2CS/ONNX Gaze Estimation ──────────────────────────────
        if use_l2cs and (self.net is not None or self.onnx_session is not None) and (x2 - x1) > 20 and (y2 - y1) > 20:
            try:
                result = self._run_l2cs(frame[y1:y2, x1:x2])
                if result:
                    head_yaw, head_pitch = self._get_head_pose(lm, w, h)
                    out['yaw_deg'] = result[0] - head_yaw * HEAD_YAW_WEIGHT
                    l2cs_pitch = result[1] - head_pitch * HEAD_PITCH_WEIGHT
                    pupil_pitch = self._pupil_pitch(lm, h, head_pitch)
                    out['pitch_deg'] = 0.6 * l2cs_pitch + 0.4 * pupil_pitch
                    out['source'] = 'ONNX' if self._use_onnx else 'L2CS'
                    self._last_l2cs_result = (out['yaw_deg'], out['pitch_deg'])
                    return out
            except Exception as e: pass

        # Use cached L2CS result if available
        if self._last_l2cs_result and not use_l2cs:
            out['yaw_deg'], out['pitch_deg'] = self._last_l2cs_result
            out['source'] = 'L2CS_Cache'
            return out

        # ─── FALLBACK: MediaPipe Iris-based Gaze ─────────────────────────────
        try:
            lp = np.array([lm[468].x * w, lm[468].y * h])
            ll = np.array([lm[33].x * w, lm[33].y * h])
            lr = np.array([lm[133].x * w, lm[133].y * h])
            lt = np.array([lm[159].x * w, lm[159].y * h])
            lb = np.array([lm[145].x * w, lm[145].y * h])
            rx = (lp[0] - ll[0]) / (np.linalg.norm(lr - ll) + 1e-6)
            ry = (lp[1] - (lt[1] + lb[1]) / 2) / (np.linalg.norm(lb - lt) + 1e-6)
            out['yaw_deg'], out['pitch_deg'] = float((rx - 0.5) * 90), float(ry * 45)
            out['source'] = 'MediaPipe'
        except Exception: pass
        return out

    def _pupil_pitch(self, lm, h_frame, head_pitch):
        l_center = (lm[159].y * h_frame + lm[145].y * h_frame) / 2
        r_center = (lm[386].y * h_frame + lm[374].y * h_frame) / 2
        lh = abs(lm[145].y * h_frame - lm[159].y * h_frame) + 1e-6
        rh = abs(lm[374].y * h_frame - lm[386].y * h_frame) + 1e-6
        pitch_ratio = (((lm[468].y * h_frame) - l_center) / lh + ((lm[473].y * h_frame) - r_center) / rh) / 2
        return float(pitch_ratio * 90) - head_pitch * HEAD_PITCH_WEIGHT

    def release(self):
        if self.face_mesh: self.face_mesh.close()
