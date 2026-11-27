# ==========================================
# Unit Tests for AURA Eye Tracking System
# Run with: pytest tests.py -v
# ==========================================

import pytest
import numpy as np
import math
from unittest.mock import MagicMock, patch

from one_euro_filter import OneEuroFilter, OneEuroFilter2D
from kalman_filter import KalmanGazeFilter
from utils import map_gaze_to_screen, CooldownManager, DynamicSmoother
from data_validation import LightCommand, ACTemperatureCommand, validate_and_publish, validate_ac_command
from locales import Localization, t, set_locale


class TestOneEuroFilter:
    def test_initialization(self):
        f = OneEuroFilter(min_cutoff=1.0, beta=0.0)
        result = f(100.0)
        assert result == 100.0

    def test_jitter_removal(self):
        f = OneEuroFilter(min_cutoff=1.0, beta=0.0)
        base_value = 100.0
        noisy_values = [base_value + np.random.normal(0, 2) for _ in range(50)]
        results = [f(v) for v in noisy_values]
        assert abs(results[-1] - base_value) < 5.0

    def test_fast_response(self):
        f = OneEuroFilter(min_cutoff=1.0, beta=0.0)
        f(100.0)
        for _ in range(5):
            f(100.0)
        result = f(500.0)
        assert result > 400.0

    def test_2d_filter(self):
        f2d = OneEuroFilter2D(min_cutoff=1.0, beta=0.0)
        x, y = f2d(100, 200)
        assert x == 100.0
        assert y == 200.0


class TestKalmanFilter:
    def test_initialization(self):
        kf = KalmanGazeFilter()
        x, y = kf.update(100.0, 200.0)
        assert x == 100.0
        assert y == 200.0

    def test_prediction(self):
        kf = KalmanGazeFilter()
        for i in range(10):
            kf.update(100.0 + i * 10, 200.0)
        px, py = kf.predict()
        assert px > 180.0

    def test_reset(self):
        kf = KalmanGazeFilter()
        kf.update(100.0, 200.0)
        kf.reset(50.0, 50.0)
        x, y = kf.update(50.0, 50.0)
        assert x == 50.0
        assert y == 50.0


class TestMapGazeToScreen:
    def test_center_position(self):
        x, y = map_gaze_to_screen(
            yaw_deg=0.0, pitch_deg=0.0,
            center_x=960, center_y=540,
            yaw_sens=1000, pitch_sens=1000,
            screen_w=1920, screen_h=1080,
        )
        assert x == 960
        assert y == 540

    def test_clipping(self):
        x, y = map_gaze_to_screen(
            yaw_deg=100.0, pitch_deg=100.0,
            center_x=960, center_y=540,
            yaw_sens=5000, pitch_sens=5000,
            screen_w=1920, screen_h=1080,
        )
        assert 0 <= x < 1920
        assert 0 <= y < 1080

    def test_negative_yaw(self):
        x, y = map_gaze_to_screen(
            yaw_deg=-10.0, pitch_deg=0.0,
            center_x=960, center_y=540,
            yaw_sens=1000, pitch_sens=1000,
            screen_w=1920, screen_h=1080,
        )
        assert x > 960


class TestCooldownManager:
    def test_cooldown_activation(self):
        cm = CooldownManager()
        cm.activate("light", 0.0, 5.0)
        assert cm.is_cooling("light", 2.0) == True
        assert cm.is_cooling("light", 6.0) == False

    def test_remaining_time(self):
        cm = CooldownManager()
        cm.activate("light", 0.0, 5.0)
        assert cm.remaining("light", 2.0) == 3.0
        assert cm.remaining("light", 6.0) == 0.0

    def test_led_visibility(self):
        cm = CooldownManager(led_visible_time=3.0)
        cm.activate("light", 0.0, 5.0)
        assert cm.led_should_show("light", 2.0) == True
        assert cm.led_should_show("light", 4.0) == False


class TestDynamicSmoother:
    def test_snap_behavior(self):
        ds = DynamicSmoother(min_alpha=0.02, max_alpha=0.92, threshold=120.0)
        ds.update(0, 0)
        x, y = ds.update(500, 500)
        assert x > 400
        assert y > 400

    def test_fixation_behavior(self):
        ds = DynamicSmoother(min_alpha=0.02, max_alpha=0.92, threshold=120.0)
        ds.update(100, 100)
        results = [ds.update(100 + np.random.normal(0, 3), 100 + np.random.normal(0, 3)) 
                   for _ in range(50)]
        assert all(abs(r[0] - 100) < 10 for r in results[-10:])


class TestDataValidation:
    @pytest.mark.skipif(not hasattr(LightCommand, '__pydantic_model__'), 
                        reason="Pydantic not available")
    def test_valid_light_command(self):
        cmd = LightCommand(state="ON", brightness=50)
        assert cmd.state == "ON"
        assert cmd.brightness == 50

    @pytest.mark.skipif(not hasattr(ACTemperatureCommand, '__pydantic_model__'),
                        reason="Pydantic not available")
    def test_invalid_temperature(self):
        with pytest.raises(ValueError):
            ACTemperatureCommand(temperature=50)

    @pytest.mark.skipif(not hasattr(ACTemperatureCommand, '__pydantic_model__'),
                        reason="Pydantic not available")
    def test_valid_temperature(self):
        cmd = ACTemperatureCommand(temperature=23)
        assert cmd.temperature == 23

    def test_validate_ac_command(self):
        result = validate_ac_command(50)
        assert result["temperature"] == 30  # Clamped to max
        result = validate_ac_command(10)
        assert result["temperature"] == 16  # Clamped to min
        result = validate_ac_command(23)
        assert result["temperature"] == 23


class TestLocalization:
    def test_arabic_translation(self):
        set_locale("ar")
        assert t("light") == "الإضاءة"
        assert t("sos") == "الطوارئ"

    def test_english_translation(self):
        set_locale("en")
        assert t("light") == "Light"
        assert t("sos") == "Emergency"

    def test_fallback(self):
        set_locale("ar")
        assert t("nonexistent_key", "default") == "default"


class TestEdgeCases:
    def test_division_by_zero_protection(self):
        x, y = map_gaze_to_screen(
            yaw_deg=0.0, pitch_deg=0.0,
            center_x=0, center_y=0,
            yaw_sens=1, pitch_sens=1,
            screen_w=100, screen_h=100,
        )
        assert 0 <= x < 100
        assert 0 <= y < 100

    def test_rapid_zone_switching(self):
        from gaze_processor_v2 import GazeProcessorV2
        gp = GazeProcessorV2()
        gp.apply_calibration(offset_x=0, offset_y=0)
        zones = {
            "zone1": (0, 0, 100, 100),
            "zone2": (200, 200, 300, 300),
        }
        for i in range(100):
            gp.gaze_x = 50 if i % 2 == 0 else 250
            gp.gaze_y = 50 if i % 2 == 0 else 250
            gp.check_zone(zones)
            gp.update_dwell("zone1" if i % 2 == 0 else "zone2")
        assert True

    def test_extreme_coordinates(self):
        x, y = map_gaze_to_screen(
            yaw_deg=1000.0, pitch_deg=1000.0,
            center_x=500, center_y=500,
            yaw_sens=10000, pitch_sens=10000,
            screen_w=1000, screen_h=1000,
        )
        assert 0 <= x < 1000
        assert 0 <= y < 1000

    def test_blink_tolerance(self):
        from gaze_processor_v2 import GazeProcessorV2
        gp = GazeProcessorV2()
        gp.apply_calibration(offset_x=0, offset_y=0)

        # Simulate face detected
        gp.update(0.0, 0.0, 1920, 1080, face_detected=True)
        assert gp._face_detected_strict == True

        # Simulate brief face loss (blink)
        for _ in range(5):  # Less than tolerance
            gp.update(0.0, 0.0, 1920, 1080, face_detected=False)
        # Should still maintain some state
        assert gp._blink_tolerance_frames <= gp._blink_tolerance_max


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
