# ==========================================
# Performance Profiler - cProfile integration
# Identifies bottlenecks in real-time + Professional Logging
# ==========================================

import cProfile
import pstats
import io
import time
from functools import wraps
from typing import Callable, Optional

from logger_setup import logger


class PerformanceProfiler:
    """Real-time performance profiler for AURA system."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.profiler = None
        self.stats = None
        self._function_times: dict[str, list[float]] = {}

    def start(self):
        if not self.enabled:
            return
        self.profiler = cProfile.Profile()
        self.profiler.enable()
        logger.info("📊 Performance profiling started")

    def stop(self):
        if not self.enabled or self.profiler is None:
            return
        self.profiler.disable()
        logger.info("📊 Performance profiling stopped")

    def get_report(self, top_n: int = 20) -> str:
        if not self.enabled or self.profiler is None:
            return "Profiling disabled"
        s = io.StringIO()
        ps = pstats.Stats(self.profiler, stream=s).sort_stats('cumulative')
        ps.print_stats(top_n)
        return s.getvalue()

    def get_slow_functions(self, top_n: int = 10) -> list[tuple[str, float]]:
        if not self.enabled or self.profiler is None:
            return []
        s = io.StringIO()
        ps = pstats.Stats(self.profiler, stream=s).sort_stats('time')
        slow_functions = []
        for func, (cc, nc, tt, ct, callers) in ps.stats.items():
            func_name = f"{func[0]}:{func[1]}({func[2]})"
            slow_functions.append((func_name, tt))
        slow_functions.sort(key=lambda x: x[1], reverse=True)
        return slow_functions[:top_n]

    def profile(self, func: Callable) -> Callable:
        """Decorator to profile a function."""
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not self.enabled:
                return func(*args, **kwargs)
            func_name = func.__name__
            start_time = time.perf_counter()
            try:
                result = func(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - start_time
                if func_name not in self._function_times:
                    self._function_times[func_name] = []
                self._function_times[func_name].append(elapsed)
            return result
        return wrapper

    def get_function_stats(self, func_name: str) -> Optional[dict]:
        if func_name not in self._function_times:
            return None
        times = self._function_times[func_name]
        import numpy as np
        return {
            'calls': len(times),
            'total_time': sum(times),
            'mean_time': np.mean(times),
            'median_time': np.median(times),
            'std_time': np.std(times),
            'min_time': min(times),
            'max_time': max(times),
            'p95_time': np.percentile(times, 95),
        }

    def print_summary(self):
        logger.info("=" * 60)
        logger.info("   PERFORMANCE SUMMARY")
        logger.info("=" * 60)
        for func_name in sorted(self._function_times.keys()):
            stats = self.get_function_stats(func_name)
            if stats:
                logger.info(f"📊 {func_name}:")
                logger.info(f"   Calls: {stats['calls']}")
                logger.info(f"   Mean:  {stats['mean_time']*1000:.3f} ms")
                logger.info(f"   P95:   {stats['p95_time']*1000:.3f} ms")
                logger.info(f"   Max:   {stats['max_time']*1000:.3f} ms")
        logger.info("=" * 60)


class FPSCounter:
    """Simple FPS counter for real-time monitoring."""

    def __init__(self, window_size: int = 30):
        self.window_size = window_size
        self._times: list[float] = []
        self._last_time: Optional[float] = None

    def tick(self) -> float:
        now = time.perf_counter()
        if self._last_time is not None:
            dt = now - self._last_time
            self._times.append(dt)
            if len(self._times) > self.window_size:
                self._times.pop(0)
        self._last_time = now
        if len(self._times) > 0:
            avg_dt = sum(self._times) / len(self._times)
            return 1.0 / avg_dt if avg_dt > 0 else 0.0
        return 0.0

    def get_fps(self) -> float:
        if len(self._times) > 0:
            avg_dt = sum(self._times) / len(self._times)
            return 1.0 / avg_dt if avg_dt > 0 else 0.0
        return 0.0


# Global profiler instance (can be imported anywhere)
profiler = PerformanceProfiler(enabled=False)


def enable_profiling():
    """Enable global profiling."""
    profiler.enabled = True
    profiler.start()


def disable_profiling():
    """Disable global profiling and print report."""
    profiler.enabled = False
    profiler.stop()
    profiler.print_summary()
