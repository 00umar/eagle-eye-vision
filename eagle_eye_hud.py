#!/usr/bin/env python3
"""
Eagle Eye Vision  ─  Surveillance HUD  v4
Hardcoded for 12.5-inch screen (1366 × 768).

Run:
    python eagle_eye_hud.py                                    # webcam (mock)
    python eagle_eye_hud.py path/to/video.mp4                  # file (mock)
    python eagle_eye_hud.py 0 --api https://xxxx.ngrok.io      # webcam + live AI
    python eagle_eye_hud.py 0 1 video.mp4                      # 2-4 cam grid

Keys:  Q  quit  |  F  toggle fullscreen
"""

import cv2
import numpy as np
from datetime import datetime
import argparse
import time
import threading
import base64
try:
    import requests
except ImportError:
    requests = None

# ── Target display resolution ─────────────────────────────────────────────────
W = 1280
H = 720

# ── Layout constants (all tuned for 1280 × 720) ───────────────────────────────
STRIP   = 72      # bottom strip height  (px)
R       = 21      # gauge ring radius    (px)
GAP     = 7       # ring → label spacing (px)
PAD     = 9       # edge padding         (px)
DOT_R   = 3       # LIVE dot radius      (px)

TY1     = 16      # top area row-1 y
TY2     = 30      # top area row-2 y

# Font scales
FD_LG   = 0.48   # DUPLEX – gauge centre value
FD_MD   = 0.42   # DUPLEX – camera ID / LIVE / timestamp / brand
FS_XS   = 0.26   # SIMPLEX – gauge top/bottom labels (small, clean at this size)

FP = cv2.FONT_HERSHEY_PLAIN
FS = cv2.FONT_HERSHEY_SIMPLEX
FD = cv2.FONT_HERSHEY_DUPLEX    # bold + clean — SpaceX style

# ── Colour palette (BGR) ──────────────────────────────────────────────────────
C = {
    'line':    (  0, 215, 100),
    'white':   (235, 235, 235),
    'dim':     ( 90,  90,  90),
    'clear':   (  0, 215, 100),
    'warning': (  0, 145, 255),
    'alert':   ( 50,  50, 240),
}

STATUS_SHORT = {'CLEAR': 'CLR', 'WARNING': 'WRN', 'ALERT': 'ALT'}


# ── Icons ─────────────────────────────────────────────────────────────────────

def draw_eagle_eye_icon(frame, cx, cy, color, size=8):
    """Eagle + targeting reticle: wide ellipse eye, iris ring, pupil, 4 tick marks."""
    cv2.ellipse(frame, (cx, cy), (size, size // 2), 0, 0, 360, color, 1, cv2.LINE_AA)
    cv2.circle(frame,  (cx, cy), max(2, size // 3), color, 1, cv2.LINE_AA)
    cv2.circle(frame,  (cx, cy), 1, color, -1, cv2.LINE_AA)
    h2, t = size // 2, 3
    cv2.line(frame, (cx - size - t, cy),   (cx - size - 1, cy),   color, 1)
    cv2.line(frame, (cx + size + 1, cy),   (cx + size + t, cy),   color, 1)
    cv2.line(frame, (cx, cy - h2 - t),     (cx, cy - h2 - 1),     color, 1)
    cv2.line(frame, (cx, cy + h2 + 1),     (cx, cy + h2 + t),     color, 1)


def draw_asset_icon(frame, cx, cy, env, color, size=8):
    """Small pictogram matched to environment type."""
    env_up = env.upper()
    if 'TOWER' in env_up or 'CELL' in env_up:
        # Vertical mast + 3 crossbars widening toward base
        cv2.line(frame, (cx, cy - size), (cx, cy + size), color, 1)
        cv2.line(frame, (cx - 2, cy - size // 2), (cx + 2, cy - size // 2), color, 1)
        cv2.line(frame, (cx - 4, cy),              (cx + 4, cy),              color, 1)
        cv2.line(frame, (cx - 6, cy + size // 2), (cx + 6, cy + size // 2), color, 1)
    elif 'POWER' in env_up or 'SUBSTATION' in env_up:
        # Lightning bolt
        pts = np.array([[cx + 2, cy - size], [cx - 3, cy - 1],
                         [cx + 1, cy - 1],   [cx - 2, cy + size]], np.int32)
        cv2.polylines(frame, [pts], False, color, 1, cv2.LINE_AA)
    elif 'PERIMETER' in env_up:
        # Four corner bracket markers (boundary zone)
        s = size // 2
        for dx, dy in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
            bx, by = cx + dx * size, cy + dy * (size // 2)
            cv2.line(frame, (bx, by), (bx - dx * s, by), color, 1)
            cv2.line(frame, (bx, by), (bx, by - dy * s), color, 1)
    else:
        cv2.rectangle(frame, (cx - size // 2, cy - size // 2),
                              (cx + size // 2, cy + size // 2), color, 1)


# ── Helpers ───────────────────────────────────────────────────────────────────

def putc(frame, text, cx, cy, font, scale, color, thick=1):
    (tw, th), _ = cv2.getTextSize(text, font, scale, thick)
    cv2.putText(frame, text, (cx - tw // 2, cy + th // 2),
                font, scale, color, thick, cv2.LINE_AA)


def darken_band(frame, y1, y2, alpha=0.55):
    roi  = frame[y1:y2, :]
    dark = np.zeros_like(roi)
    cv2.addWeighted(dark, alpha, roi, 1.0 - alpha, 0, roi)
    frame[y1:y2, :] = roi


# ── Gauges ────────────────────────────────────────────────────────────────────

def gauge_arc(frame, cx, cy, value, top_label, center_val, bot_label, color):
    START, SWEEP = -210, 240
    cv2.ellipse(frame, (cx, cy), (R, R), 0, START, START + SWEEP,
                (45, 45, 45), 1, cv2.LINE_AA)          # background arc — 1px thin
    filled = int(SWEEP * max(0.0, min(1.0, value)))
    if filled > 0:
        cv2.ellipse(frame, (cx, cy), (R, R), 0, START, START + filled,
                    color, 1, cv2.LINE_AA)              # filled arc — 1px thin
    putc(frame, center_val,             cx, cy,           FD, FD_LG, color)
    putc(frame, top_label.upper(),      cx, cy - R - GAP, FS, FS_XS, C['white'])
    putc(frame, bot_label[:20].upper(), cx, cy + R + GAP, FS, FS_XS, C['white'])


def gauge_circle(frame, cx, cy, center_val, top_label, bot_label,
                 color, pulse=0.0, pulsing=False):
    if pulsing:
        pr = R + GAP // 2 + int(4 * pulse)
        pa = int(80 + 100 * pulse)
        cv2.circle(frame, (cx, cy), pr, (30, 30, pa), 1, cv2.LINE_AA)
    cv2.circle(frame, (cx, cy), R,     (52, 52, 52), 1, cv2.LINE_AA)
    cv2.circle(frame, (cx, cy), R - 4, (35, 35, 35), 1, cv2.LINE_AA)
    putc(frame, center_val,             cx, cy,           FD, FD_LG, color)
    putc(frame, top_label.upper(),      cx, cy - R - GAP, FS, FS_XS, C['white'])
    putc(frame, bot_label[:20].upper(), cx, cy + R + GAP, FS, FS_XS, C['white'])


# ── Main HUD ──────────────────────────────────────────────────────────────────

def draw_hud(frame, data: dict, t: float = 0.0):
    """
    Render HUD overlay onto frame in-place.
    Frame MUST already be resized to W × H before calling.
    """
    h, w  = frame.shape[:2]          # should be H × W
    pulse = (np.sin(t * 4.0) + 1.0) / 2.0

    cam_id  = data.get('camera_id',   'CAM-01')
    env     = data.get('environment', 'Scanning')
    env_c   = float(data.get('env_conf',  0.0))
    det     = data.get('detection',   'No Detection')
    det_c   = float(data.get('det_conf',  0.0))
    alert   = data.get('alert_level', 'CLEAR').upper()
    persons = int(data.get('person_count', 0))
    ts      = datetime.now().strftime('%Y-%m-%d  %H:%M:%S')

    acol  = (C['clear']   if alert == 'CLEAR'
             else C['warning'] if alert == 'WARNING'
             else C['alert'])
    short = STATUS_SHORT.get(alert, alert[:3])

    # Top accent line
    cv2.line(frame, (0, 0), (w, 0), C['line'], 1)

    # Top-left: CAM-ID  ● LIVE  /  timestamp
    cv2.putText(frame, cam_id, (PAD, TY1), FD, FD_MD, C['white'], 1, cv2.LINE_AA)
    (id_w, _), _ = cv2.getTextSize(cam_id, FD, FD_MD, 1)
    dot_x = PAD + id_w + PAD
    cv2.circle(frame, (dot_x, TY1 - 4), DOT_R, C['line'], -1, cv2.LINE_AA)
    cv2.putText(frame, 'LIVE', (dot_x + DOT_R + 4, TY1),
                FD, FD_MD, C['line'], 1, cv2.LINE_AA)
    cv2.putText(frame, ts, (PAD, TY2), FD, FD_MD, C['dim'], 1, cv2.LINE_AA)

    # Top-right: branding
    brand = 'EAGLE EYE VISION'
    (bw, _), _ = cv2.getTextSize(brand, FD, FD_MD, 1)
    cv2.putText(frame, brand, (w - bw - PAD, TY1), FD, FD_MD, C['dim'], 1, cv2.LINE_AA)

    # Bottom strip — raised 10 px so bottom labels never clip against screen edge
    sy = h - STRIP - 10
    darken_band(frame, sy, h, alpha=0.58)
    cv2.line(frame, (0, sy), (w, sy), (38, 38, 38), 1)

    gy = sy + STRIP // 2          # vertical centre of strip

    g1x = w // 5                  # LEFT  — environment
    g2x = w // 2                  # CENTER — detection event (hero text)
    g3x = (w * 4) // 5           # RIGHT  — alert status

    # LEFT: environment confidence arc
    gauge_arc(frame, g1x, gy, env_c,
              top_label='ENVIRONMENT',
              center_val=f'{env_c * 100:.0f}%',
              bot_label=env,
              color=C['clear'])

    # CENTER: scanning phase OR normal detection display
    if data.get('phase') == 'SCANNING':
        elements = data.get('elements', 0)
        fac      = env.upper() if env.lower() not in ('unknown', 'scanning') else 'IDENTIFYING ENVIRONMENT...'
        putc(frame, fac,                          g2x, gy - 22, FS, FS_XS, C['dim'])
        putc(frame, 'SCANNING ENVIRONMENT...',    g2x, gy - 5,  FD, 0.42,  C['line'])
        putc(frame, f'{elements} ELEMENTS IDENTIFIED', g2x, gy + 13, FS, FS_XS, C['white'])
    else:
        det_hero = det.upper() if det != 'No Detection' else 'NO THREAT DETECTED'
        sub_line = f'{det_c * 100:.0f}% CONFIDENCE   {persons:02d} PERSONS'
        putc(frame, f'ASSET:  {env.upper()}', g2x, gy - 22, FS, FS_XS, C['white'])
        putc(frame, det_hero,    g2x, gy - 5,  FD, 0.48,   acol)
        putc(frame, sub_line,    g2x, gy + 13, FS, FS_XS,  C['white'])

    # RIGHT: alert status circle
    gauge_circle(frame, g3x, gy,
                 center_val=short,
                 top_label='STATUS',
                 bot_label=alert,
                 color=acol, pulse=pulse, pulsing=(alert == 'ALERT'))

    # Bottom accent line
    cv2.line(frame, (0, h - 1), (w, h - 1), C['line'], 1)

    # Alert border pulse — thick red edges matching the alert gauge ring
    if alert == 'ALERT':
        bv  = int(55 + 200 * pulse)
        col = (25, 25, bv)          # BGR: pulsing red
        for i in range(4):          # 4 nested rectangles = ~4px solid band
            cv2.rectangle(frame, (i, i), (w - 1 - i, h - 1 - i), col, 1)

    return frame


# ── Mock detection engine ─────────────────────────────────────────────────────

class MockEngine:
    _STATES = [
        {'environment': 'Cell Tower Site',  'env_conf': 0.94, 'detection': 'No Detection',        'det_conf': 0.00, 'alert_level': 'CLEAR',   'person_count': 0},
        {'environment': 'Cell Tower Site',  'env_conf': 0.91, 'detection': 'Person Approaching',   'det_conf': 0.77, 'alert_level': 'WARNING', 'person_count': 1},
        {'environment': 'Cell Tower Site',  'env_conf': 0.93, 'detection': 'Unauthorized Climber', 'det_conf': 0.91, 'alert_level': 'ALERT',   'person_count': 1},
        {'environment': 'Perimeter Zone',   'env_conf': 0.87, 'detection': 'No Detection',         'det_conf': 0.00, 'alert_level': 'CLEAR',   'person_count': 0},
        {'environment': 'Perimeter Zone',   'env_conf': 0.85, 'detection': 'Loitering Detected',   'det_conf': 0.82, 'alert_level': 'WARNING', 'person_count': 2},
        {'environment': 'Power Substation', 'env_conf': 0.89, 'detection': 'No Detection',         'det_conf': 0.00, 'alert_level': 'CLEAR',   'person_count': 0},
    ]

    def __init__(self, cycle=5.0, offset=0.0):
        self._start = time.time() - offset
        self._cycle = cycle

    def get(self) -> dict:
        idx = int((time.time() - self._start) / self._cycle) % len(self._STATES)
        return dict(self._STATES[idx])


# ── Colab AI engine (Option B) ────────────────────────────────────────────────

class ColabEngine:
    """
    Sends frames to the Colab API server in a background thread.
    The HUD display stays smooth regardless of inference latency.
    """
    _INFER_INTERVAL = 8.0   # seconds between API calls

    def __init__(self, api_url: str):
        if requests is None:
            raise RuntimeError("Install requests:  pip install requests")
        self._url    = api_url.rstrip('/')
        self._result = {'phase': 'SCANNING', 'elements': 0, 'facility': 'Unknown'}
        self._lock   = threading.Lock()
        self._busy   = False
        self._last_t = 0.0
        print(f'[ColabEngine] Connected to {self._url}')

    def infer_async(self, frame):
        now = time.time()
        if self._busy or (now - self._last_t) < self._INFER_INTERVAL:
            return
        self._busy   = True
        self._last_t = now
        threading.Thread(target=self._call, args=(frame.copy(),), daemon=True).start()

    def _call(self, frame):
        try:
            _, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
            b64    = base64.b64encode(buf.tobytes()).decode()
            resp   = requests.post(f'{self._url}/infer',
                                   json={'frame': b64}, timeout=120)
            with self._lock:
                self._result = resp.json()
        except Exception as e:
            print(f'[ColabEngine] {e}')
        finally:
            self._busy = False

    def get(self) -> dict:
        with self._lock:
            return dict(self._result)


# ── Camera runners ────────────────────────────────────────────────────────────

def run_single(source, camera_id='CAM-01', api_url=None):
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f'[Eagle Eye] Cannot open: {source}')
        return

    engine = ColabEngine(api_url) if api_url else MockEngine()
    cv2.namedWindow('Eagle Eye Vision', cv2.WINDOW_NORMAL)
    cv2.setWindowProperty('Eagle Eye Vision', cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    t = 0.0
    while True:
        ret, frame = cap.read()
        if not ret:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue
        frame = cv2.resize(frame, (W, H))

        if api_url:
            engine.infer_async(frame)
            raw   = engine.get()
            phase = raw.get('phase', 'SCANNING')
            if phase == 'SCANNING':
                data = {
                    'camera_id':   camera_id,
                    'phase':       'SCANNING',
                    'environment': raw.get('facility', 'Unknown'),
                    'elements':    raw.get('elements', 0),
                    'env_conf':    min(1.0, raw.get('elements', 0) / 20.0),
                    'detection':   'SCANNING ENVIRONMENT',
                    'det_conf':    0.0,
                    'alert_level': 'CLEAR',
                    'person_count': 0,
                }
            else:
                data = {
                    'camera_id':   camera_id,
                    'phase':       'MONITORING',
                    'environment': raw.get('environment', 'Unknown'),
                    'env_conf':    0.92,
                    'detection':   raw.get('detection', 'No Detection'),
                    'det_conf':    float(raw.get('det_conf', raw.get('confidence', 0.0))),
                    'alert_level': raw.get('alert_level', 'CLEAR'),
                    'person_count': int(raw.get('person_count', 0)),
                }
        else:
            data = engine.get()
            data['camera_id'] = camera_id

        draw_hud(frame, data, t)
        t += 0.033
        cv2.imshow('Eagle Eye Vision', frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('f'):
            fs  = cv2.getWindowProperty('Eagle Eye Vision', cv2.WND_PROP_FULLSCREEN)
            nxt = cv2.WINDOW_NORMAL if fs == cv2.WINDOW_FULLSCREEN else cv2.WINDOW_FULLSCREEN
            cv2.setWindowProperty('Eagle Eye Vision', cv2.WND_PROP_FULLSCREEN, nxt)

    cap.release()
    cv2.destroyAllWindows()


def run_grid(sources: list):
    sources = sources[:4]
    cols    = 2 if len(sources) > 1 else 1
    rows    = (len(sources) + 1) // 2
    cw, ch  = W // cols, H // rows

    caps    = [cv2.VideoCapture(s) for s in sources]
    engines = [MockEngine(cycle=5.0, offset=i * 1.8) for i in range(len(caps))]
    ids     = [f'CAM-{i+1:02d}' for i in range(len(caps))]

    cv2.namedWindow('Eagle Eye Vision', cv2.WINDOW_NORMAL)
    cv2.setWindowProperty('Eagle Eye Vision', cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    t = 0.0
    while True:
        grid = np.zeros((H, W, 3), dtype=np.uint8)
        t   += 0.033
        for i, (cap, eng, cam_id) in enumerate(zip(caps, engines, ids)):
            ret, frame = cap.read()
            if not ret:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = cap.read()
            frame = (cv2.resize(frame, (cw, ch)) if ret
                     else np.zeros((ch, cw, 3), np.uint8))
            data = eng.get()
            data['camera_id'] = cam_id
            draw_hud(frame, data, t)
            row, col = divmod(i, cols)
            grid[row*ch:(row+1)*ch, col*cw:(col+1)*cw] = frame

        if cols > 1: cv2.line(grid, (cw, 0),  (cw, H), (25, 25, 25), 2)
        if rows > 1: cv2.line(grid, (0,  ch), (W, ch), (25, 25, 25), 2)

        cv2.imshow('Eagle Eye Vision', grid)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    for cap in caps: cap.release()
    cv2.destroyAllWindows()


# ── Entry ─────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Eagle Eye Vision HUD')
    ap.add_argument('sources', nargs='*', default=['0'])
    ap.add_argument('--id',  default='CAM-01', help='Camera ID label')
    ap.add_argument('--api', default=None,     help='Colab API URL for live AI inference')
    args = ap.parse_args()

    srcs = []
    for s in args.sources:
        try:    srcs.append(int(s))
        except: srcs.append(s)

    if len(srcs) == 1:
        run_single(srcs[0], camera_id=args.id, api_url=args.api)
    else:
        run_grid(srcs)
