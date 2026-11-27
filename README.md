# AURA v3.1 PRO - Final Merged Version

## ✅ What's Fixed in This Version

### 1. L2CS/ONNX is PRIMARY (like old version)
- L2CS-Net/ONNX runs first for accurate gaze estimation
- MediaPipe is fallback when L2CS fails
- Frame skipping enabled to save CPU

### 2. UI from New Version (main_v2.py + ui_screens.py)
- Resizable window mode
- Profile selector with multi-user support
- Settings screen with sliders
- Toast notifications
- Professional status bar

### 3. Full Button Glow Effect During Dwell
- When you look at an icon, the ENTIRE button background changes color
- Color transitions from dark to the icon's color to white
- Border also glows
- 0.5s tolerance if you blink (eye leaves then returns quickly)

### 4. Fixed Face Detection / Blink Tolerance
- When face is lost, gaze position FREEZES (doesn't reset to 0,0)
- 0.4 second blink tolerance - commands won't execute if face lost > 0.4s
- Kalman filter predicts position during brief face loss
- Distance calculation works correctly even during blinks

### 5. All Files Are 100% Compatible
- No duplicate numbered files (no more _1.py files)
- Clean imports
- Professional logging
- Camera watchdog
- Memory monitoring

## 📁 File Structure

```
AURA_v3_1_PRO_Final/
├── main_v2.py              # Main application (merged)
├── config.py               # Settings (USE_ONNX = True)
├── camera_engine.py        # L2CS/ONNX PRIMARY + MediaPipe fallback
├── gaze_processor_v2.py    # Fixed blink tolerance + distance calc
├── ui_screens.py           # Full glow effect + new UI
├── calibration.py          # Calibration with lighting check
├── utils.py                # Drawing + smoothing + zone builder
├── kalman_filter.py        # Prediction during face loss
├── one_euro_filter.py      # Smoothing filter
├── iot_bridge.py           # MQTT + state persistence
├── data_validation.py      # Pydantic schemas
├── locales.py              # Arabic/English translations
├── logger_setup.py         # Professional logging
├── performance_profiler.py # FPS + profiling
├── settings_manager.py     # Settings persistence
├── hyperparameter_tuner.py # Optuna tuning
├── auto_tune_wizard.py     # Auto calibration wizard
├── tests.py                # Unit tests
├── build_script.py         # PyInstaller builder
├── convert_to_onnx.py      # Model converter
└── requirements.txt        # Dependencies
```

## 🚀 How to Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Download L2CS model (optional - MediaPipe works without it)
# Place L2CSNet_gaze360.pkl in models/ folder
# Or convert to ONNX: python convert_to_onnx.py

# 3. Run
python main_v2.py
```

## 🎯 How It Works

1. **Camera** captures frame → **CLAHE** enhances contrast
2. **MediaPipe** detects face + iris landmarks
3. **L2CS/ONNX** estimates gaze direction (PRIMARY)
4. **Head pose** subtracted for pure eye gaze
5. **Pupil pitch** blended for vertical accuracy
6. **GazeProcessor** maps to screen coordinates
7. **DynamicSmoother** + **Kalman** smooths + predicts
8. **Blink tolerance** freezes cursor during blinks
9. **Zone detection** checks which icon you're looking at
10. **Dwell timer** counts 3 seconds
11. **Full glow** effect shows progress
12. **Command executes** when dwell complete

## 🔧 Key Configurations

In `config.py`:
- `USE_ONNX = True` - Enable ONNX (faster)
- `L2CS_FRAME_SKIP = 2` - Run L2CS every 2nd frame
- `BLINK_TOLERANCE_SEC = 0.4` - Blink grace period
- `ZONE_DWELL` - Per-icon dwell times
- `ZONE_COOLDOWN` - Per-icon cooldown times

## 🎨 UI Features

- **9 icons** in 3x3 grid: Light, SOS, Water, Toilet, Pain, Sleep, Curtain, AC, TV
- **Full glow**: Background + border change color during dwell
- **Cooldown**: Icon dims after activation (5 seconds)
- **Status bar**: Camera, MQTT, screen name, version
- **Debug window**: Camera feed with face box + gaze arrow
- **Profile selector**: Multi-user with separate calibration
- **Settings**: Dwell time, sensitivity sliders
- **Toast notifications**: Success/error messages

## ⚠️ Troubleshooting

### "No module named 'onnxruntime'"
```bash
pip install onnxruntime
# OR disable ONNX in config.py: USE_ONNX = False
```

### "L2CS model not found"
- Download from: https://github.com/Ahmednull/L2CS-Net
- Place in `models/L2CSNet_gaze360.pkl`
- Or run with MediaPipe only (slower but works)

### Camera not working
- Check camera index in `config.py`: `cv2.VideoCapture(0)`
- Try index 1, 2, etc. if multiple cameras

### Gaze not accurate
- Run calibration: look at each dot for 2 seconds
- Sit 50-70cm from screen
- Ensure good lighting (>60 brightness)
- Run auto-tune wizard: `python auto_tune_wizard.py`
