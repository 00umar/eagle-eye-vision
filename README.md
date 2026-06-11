# Eagle Eye Vision

AI-powered surveillance HUD for critical infrastructure protection. Detects unauthorized access, climbing, and loitering using **LLaMA 3.2 Vision 11B** (via Unsloth, zero-shot) with a real-time SpaceX-style OpenCV overlay.

## Files

| File | Description |
|------|-------------|
| `eagle_eye_hud.py` | Real-time HUD display (fullscreen, OpenCV) |
| `eagle_eye_shoplifting_detection.ipynb` | Main inference notebook (Google Colab) |

## Run

```bash
# Single camera / video file
python eagle_eye_hud.py path/to/video.mp4

# Webcam
python eagle_eye_hud.py 0

# Multi-camera grid (up to 4)
python eagle_eye_hud.py 0 1 video.mp4

# Keys: Q = quit | F = toggle fullscreen
```

## Requirements

```
opencv-python
numpy
```

## Target Assets

- Cell Tower Sites
- Power Substations
- Perimeter / Fence Zones
