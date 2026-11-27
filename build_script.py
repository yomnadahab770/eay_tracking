#!/usr/bin/env python3
# ==========================================
# AURA - Standalone Executable Builder
# PyInstaller build script for Windows 11 Pro
# Creates a frozen, self-contained .exe
# ==========================================

import os
import sys
import subprocess
from pathlib import Path


def build_executable():
    """Build AURA as a standalone Windows executable."""

    print("=" * 70)
    print("   AURA v3.1 PRO - Standalone Executable Builder")
    print("   Target: Windows 11 Pro")
    print("=" * 70)

    # Check if PyInstaller is installed
    try:
        import PyInstaller
        print("✅ PyInstaller found")
    except ImportError:
        print("❌ PyInstaller not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
        print("✅ PyInstaller installed")

    base_dir = Path(__file__).parent.resolve()

    # PyInstaller command
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "AURA_EyeTracking_Hub",
        "--onefile",                    # Single executable file
        "--windowed",                   # No console window (GUI app)
        "--noconfirm",                  # Overwrite existing build
        "--clean",                      # Clean build directory
        "--add-data", f"{base_dir / 'models'};models",  # Include models
        "--add-data", f"{base_dir / 'assets'};assets",  # Include assets
        "--add-data", f"{base_dir / 'icons'};icons",    # Include icons
        "--icon", f"{base_dir / 'assets' / 'icon.ico'}",  # App icon
        "--hidden-import", "cv2",
        "--hidden-import", "numpy",
        "--hidden-import", "torch",
        "--hidden-import", "torchvision",
        "--hidden-import", "mediapipe",
        "--hidden-import", "customtkinter",
        "--hidden-import", "paho.mqtt.client",
        "--hidden-import", "psutil",
        "--hidden-import", "optuna",
        "--hidden-import", "pydantic",
        "--hidden-import", "pygame",
        "--hidden-import", "onnxruntime",
        "--collect-all", "mediapipe",
        "--collect-all", "customtkinter",
        "--collect-all", "pygame",
        str(base_dir / "main_v2.py"),
    ]

    print("🔨 Building executable...")
    print(f"Command: {' '.join(cmd)}")

    try:
        result = subprocess.run(cmd, check=True, capture_output=False, text=True)
        print("" + "=" * 70)
        print("✅ Build successful!")
        print(f"📦 Output: {base_dir / 'dist' / 'AURA_EyeTracking_Hub.exe'}")
        print("=" * 70)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Build failed: {e}")
        return False


if __name__ == "__main__":
    build_executable()
