# ==========================================
# Hyperparameter Tuner - Optuna-based Auto-Tuning
# Finds optimal parameters for your specific setup
# ==========================================

import json
import time
import numpy as np
from typing import Optional

from logger_setup import logger

try:
    import optuna
    OPTUNA_AVAILABLE = True
    logger.info("Optuna available for hyperparameter tuning")
except ImportError:
    OPTUNA_AVAILABLE = False
    logger.warning("optuna not installed. Install with: pip install optuna")


class GazeHyperparameterTuner:
    """
    Auto-tunes gaze tracking parameters using Optuna.
    """

    def __init__(self, screen_w: int = 1920, screen_h: int = 1080):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.ground_truth_data = []

    def add_ground_truth(self, yaw: float, pitch: float, expected_x: int, expected_y: int):
        self.ground_truth_data.append({
            'yaw': yaw, 'pitch': pitch,
            'expected_x': expected_x, 'expected_y': expected_y,
        })

    def _compute_error(self, params: dict) -> float:
        from utils import map_gaze_to_screen
        total_error = 0.0
        for point in self.ground_truth_data:
            predicted_x, predicted_y = map_gaze_to_screen(
                point['yaw'], point['pitch'],
                self.screen_w // 2, self.screen_h // 2,
                int(params['yaw_sens']), int(params['pitch_sens']),
                self.screen_w, self.screen_h,
            )
            dx = predicted_x - point['expected_x']
            dy = predicted_y - point['expected_y']
            error = np.sqrt(dx**2 + dy**2)
            total_error += error
        return total_error / len(self.ground_truth_data) if self.ground_truth_data else 1e6

    def tune(self, n_trials: int = 100) -> Optional[dict]:
        if not OPTUNA_AVAILABLE:
            logger.error("Optuna not available. Using default parameters.")
            return {
                'yaw_sens': 1800, 'pitch_sens': 2500,
                'min_cutoff': 1.0, 'beta': 0.0, 'error': None,
            }

        if len(self.ground_truth_data) < 3:
            logger.warning("Need at least 3 ground truth points for tuning.")
            return None

        logger.info(f"Starting hyperparameter tuning with {n_trials} trials...")

        def objective(trial):
            params = {
                'yaw_sens': trial.suggest_int('yaw_sens', 500, 3000),
                'pitch_sens': trial.suggest_int('pitch_sens', 500, 4000),
                'min_cutoff': trial.suggest_float('min_cutoff', 0.1, 5.0),
                'beta': trial.suggest_float('beta', 0.0, 0.1),
            }
            return self._compute_error(params)

        study = optuna.create_study(direction='minimize')
        study.optimize(objective, n_trials=n_trials, show_progress_bar=True)

        best = study.best_params
        best['error'] = study.best_value

        logger.info(f"Best parameters found:")
        logger.info(f"   yaw_sens: {best['yaw_sens']}")
        logger.info(f"   pitch_sens: {best['pitch_sens']}")
        logger.info(f"   min_cutoff: {best['min_cutoff']:.3f}")
        logger.info(f"   beta: {best['beta']:.4f}")
        logger.info(f"   Mean error: {best['error']:.1f} pixels")

        return best

    def save_results(self, params: dict, filepath: str = "optuna_tuning.json"):
        with open(filepath, 'w') as f:
            json.dump(params, f, indent=2)
        logger.info(f"Tuning results saved to {filepath}")


class ManualTuner:
    """Simple grid search for systems without Optuna."""

    def __init__(self, screen_w: int = 1920, screen_h: int = 1080):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.ground_truth_data = []

    def add_ground_truth(self, yaw: float, pitch: float, expected_x: int, expected_y: int):
        self.ground_truth_data.append({
            'yaw': yaw, 'pitch': pitch,
            'expected_x': expected_x, 'expected_y': expected_y,
        })

    def grid_search(self, yaw_range=(500, 3000, 200), pitch_range=(500, 4000, 200)):
        from utils import map_gaze_to_screen
        best_error = float('inf')
        best_params = None

        yaw_values = range(yaw_range[0], yaw_range[1], yaw_range[2])
        pitch_values = range(pitch_range[0], pitch_range[1], pitch_range[2])
        total = len(yaw_values) * len(pitch_values)

        logger.info(f"Grid search: {total} combinations...")

        for i, yaw_sens in enumerate(yaw_values):
            for pitch_sens in pitch_values:
                total_error = 0.0
                for point in self.ground_truth_data:
                    px, py = map_gaze_to_screen(
                        point['yaw'], point['pitch'],
                        self.screen_w // 2, self.screen_h // 2,
                        yaw_sens, pitch_sens,
                        self.screen_w, self.screen_h,
                    )
                    dx = px - point['expected_x']
                    dy = py - point['expected_y']
                    total_error += np.sqrt(dx**2 + dy**2)

                mean_error = total_error / len(self.ground_truth_data)
                if mean_error < best_error:
                    best_error = mean_error
                    best_params = {'yaw_sens': yaw_sens, 'pitch_sens': pitch_sens}

            if (i + 1) % 5 == 0:
                logger.info(f"Progress: {(i+1) * len(pitch_values)}/{total}")

        logger.info(f"Best: yaw_sens={best_params['yaw_sens']}, pitch_sens={best_params['pitch_sens']}")
        logger.info(f"Mean error: {best_error:.1f} pixels")
        return best_params
