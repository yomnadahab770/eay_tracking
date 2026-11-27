# ==========================================
# AURA - Professional Logging System
# RotatingFileHandler + Console + SysLog support
# Production-grade logging for medical/assistive systems
# ==========================================

import logging
import logging.handlers
import sys
import os
from datetime import datetime
from pathlib import Path

# ─── Log Configuration ───────────────────────────────────────────────────────
LOG_DIR = Path(os.path.dirname(os.path.abspath(__file__))) / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "aura_system.log"
LOG_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per file
LOG_BACKUP_COUNT = 10

LOG_FORMAT = (
    "%(asctime)s | %(levelname)-8s | %(name)-20s | %(threadName)-12s | %(message)s"
)
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# ─── Logger Setup ──────────────────────────────────────────────────────────

def setup_logger(name: str = "AURA", level: int = logging.DEBUG) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(level)

    file_handler = logging.handlers.RotatingFileHandler(
        filename=LOG_FILE,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)
    file_handler.setFormatter(file_formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s", datefmt="%H:%M:%S"
    )
    console_handler.setFormatter(console_formatter)

    error_handler = logging.StreamHandler(sys.stderr)
    error_handler.setLevel(logging.ERROR)
    error_formatter = logging.Formatter(
        "🔴 %(asctime)s | %(levelname)-8s | %(name)s | %(message)s", datefmt="%H:%M:%S"
    )
    error_handler.setFormatter(error_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.addHandler(error_handler)

    return logger


logger = setup_logger("AURA")

info = logger.info
warning = logger.warning
debug = logger.debug
error = logger.error
critical = logger.critical
exception = logger.exception


def log_system_startup():
    logger.info("=" * 70)
    logger.info("   AURA v3.1 PRO — Gaze-Controlled Smart Room System")
    logger.info("   Production Logging System Initialized")
    logger.info(f"   Log file: {LOG_FILE}")
    logger.info(f"   Max log size: {LOG_MAX_BYTES / (1024*1024):.1f} MB per file")
    logger.info("=" * 70)


def log_system_shutdown(exit_code: int = 0):
    logger.info("=" * 70)
    logger.info(f"   AURA shutting down... (exit code: {exit_code})")
    logger.info("=" * 70)
    logging.shutdown()
