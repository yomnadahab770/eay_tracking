# ==========================================
# One Euro Filter - Gold Standard for Motion Tracking
# Based: Casiez et al. 2012
# ==========================================

import math
import time


class LowPassFilter:
    def __init__(self, alpha: float = 1.0):
        self.alpha = alpha
        self.y = None
        self.s = None

    def __call__(self, value: float, alpha: float = None) -> float:
        if alpha is not None:
            self.alpha = alpha
        if self.y is None:
            self.y = value
            self.s = value
        else:
            self.y = self.alpha * value + (1.0 - self.alpha) * self.y
            self.s = self.alpha * self.y + (1.0 - self.alpha) * self.s
        return self.s

    def reset(self, value: float = 0.0):
        self.y = value
        self.s = value


class OneEuroFilter:
    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, d_cutoff: float = 1.0):
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self.x_filter = LowPassFilter()
        self.dx_filter = LowPassFilter()
        self.last_time = None
        self.last_value = None

    def _alpha(self, cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, value: float, timestamp: float = None) -> float:
        if timestamp is None:
            timestamp = time.time()
        if self.last_time is None:
            self.last_time = timestamp
            self.last_value = value
            self.x_filter.reset(value)
            self.dx_filter.reset(0.0)
            return value

        dt = timestamp - self.last_time
        if dt <= 0:
            dt = 1.0 / 60.0

        dx = (value - self.last_value) / dt
        dx_hat = self.dx_filter(dx, self._alpha(self.d_cutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        x_hat = self.x_filter(value, self._alpha(cutoff, dt))

        self.last_time = timestamp
        self.last_value = value
        return x_hat

    def reset(self, value: float = 0.0):
        self.last_time = None
        self.last_value = None
        self.x_filter.reset(value)
        self.dx_filter.reset(0.0)


class OneEuroFilter2D:
    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, d_cutoff: float = 1.0):
        self.x_filter = OneEuroFilter(min_cutoff, beta, d_cutoff)
        self.y_filter = OneEuroFilter(min_cutoff, beta, d_cutoff)

    def __call__(self, x: float, y: float, timestamp: float = None) -> tuple[float, float]:
        return self.x_filter(x, timestamp), self.y_filter(y, timestamp)

    def reset(self, x: float = 0.0, y: float = 0.0):
        self.x_filter.reset(x)
        self.y_filter.reset(y)
