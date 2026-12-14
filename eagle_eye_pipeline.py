"""
Eagle Eye Vision — Standalone Pipeline Runner
Runs on any machine (Oracle VM, local PC) — no Jupyter/Kaggle needed.

Usage examples:
  # Process a video file
  python eagle_eye_pipeline.py --input /path/to/video.mp4 --client demo --tag VIDEO_1

  # Process a live RTSP stream (phone camera via IP Webcam app)
  python eagle_eye_pipeline.py --input rtsp://192.168.1.100:8080/h264_ulaw.sdp --live

  # Phone camera via IP Webcam HTTP stream
  python eagle_eye_pipeline.py --input http://192.168.1.100:8080/video --live

Environment variables required:
  GEMINI_API_KEY   — from https://ai.google.dev
  GROQ_API_KEY     — from https://console.groq.com (fallback)
  SUPABASE_URL     — from your Supabase project settings
  SUPABASE_KEY     — service role or anon key

Install:
  pip install opencv-python-headless Pillow ultralytics google-generativeai groq supabase
"""

import argparse
import os
import sys
import json
import time
import subprocess
import shutil
import tempfile
import numpy as np
import cv2
from PIL import Image

# ── Rust core (optional — falls back to Python if binary not found) ───────────
_RUST_BIN = None
for _candidate in [
    os.path.join(os.path.dirname(__file__), "eagle_eye_rust", "target", "release", "eagle_eye_core"),
    os.path.join(os.path.dirname(__file__), "eagle_eye_rust", "target", "release", "eagle_eye_core.exe"),
    shutil.which("eagle_eye_core"),
]:
    if _candidate and os.path.isfile(_candidate):
        _RUST_BIN = _candidate
        break

RUST_AVAILABLE = _RUST_BIN is not None

# ── Args ──────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="Eagle Eye Vision Pipeline")
parser.add_argument("--input",    required=True, help="Video file path or RTSP/HTTP URL")
parser.add_argument("--client",   default="demo", help="Client ID (default: demo)")
parser.add_argument("--tag",      default="VIDEO", help="Video tag, e.g. VIDEO_1")
parser.add_argument("--live",     action="store_true", help="Live stream mode (no end)")
parser.add_argument("--interval", type=float, default=3.0,
                    help="Seconds between frame samples (default: 3)")
parser.add_argument("--output",   default="eagle_eye_alerts",
                    help="Local output folder (default: eagle_eye_alerts)")
args = parser.parse_args()

os.makedirs(args.output, exist_ok=True)

# ── LLM keys ─────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY   = os.getenv("GROQ_API_KEY",   "")
USE_GEMINI     = bool(GEMINI_API_KEY)
USE_GROQ       = bool(GROQ_API_KEY)

if not USE_GEMINI and not USE_GROQ:
    print("ERROR: Set GEMINI_API_KEY or GROQ_API_KEY environment variable.")
    sys.exit(1)

# ── LLM clients ──────────────────────────────────────────────────────────────
gemini_client = None
groq_client   = None
GROQ_MODEL    = "qwen/qwen3.8-27b"

if USE_GEMINI:
    import google.generativeai as genai
    genai.configure(api_key=GEMINI_API_KEY)
    gemini_client = genai.GenerativeModel("gemini-2.0-flash")
    print("Primary  : Gemini 2.0 Flash")

if USE_GROQ:
    from groq import Groq
    groq_client = Groq(api_key=GROQ_API_KEY)
    print(f"Fallback : Groq {GROQ_MODEL}")

# ── YOLO ─────────────────────────────────────────────────────────────────────
from ultralytics import YOLO as _YOLO
yolo_model          = _YOLO("yolo11n.pt")
YOLO_CLASSES        = [0, 1, 2, 3, 5, 7]
YOLO_CONF_THRESHOLD = 0.30
print("YOLO     : yolo11n pre-filter ready")

# ── Supabase ──────────────────────────────────────────────────────────────────
from supabase_helper import SupabaseStore
store = SupabaseStore()

# ── Helpers ───────────────────────────────────────────────────────────────────
import base64, io, re

def frame_to_pil(frame):
    return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

def frame_to_base64(image_pil, quality=85):
    buf = io.BytesIO()
    image_pil.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode()

def llm_infer(image_pil, prompt_text, max_tokens=512):
    if USE_GEMINI and gemini_client:
        try:
            resp = gemini_client.generate_content(
                [image_pil, prompt_text],
                generation_config=genai.GenerationConfig(max_output_tokens=max_tokens),
            )
            return resp.text
        except Exception as e:
            print(f"  [LLM] Gemini failed ({type(e).__name__}), trying Groq...")
    if USE_GROQ and groq_client:
        try:
            b64  = frame_to_base64(image_pil)
            resp = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    {"type": "text", "text": prompt_text},
                ]}],
                max_tokens=max_tokens,
            )
            return resp.choices[0].message.content
        except Exception as e:
            print(f"  [LLM] Groq failed ({type(e).__name__}): {e}")
    return ""

def yolo_prefilter(frame):
    rgb     = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = yolo_model(rgb, classes=YOLO_CLASSES, conf=YOLO_CONF_THRESHOLD, verbose=False)
    labels  = []
    for r in results:
        for box in r.boxes:
            labels.append(f"{yolo_model.names[int(box.cls[0])]}({float(box.conf[0]):.2f})")
    return bool(labels), labels

def parse_json(text):
    try: return json.loads(text)
    except Exception: pass
    m = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
    if m:
        try: return json.loads(m.group(1))
        except Exception: pass
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try: return json.loads(m.group(0))
        except Exception: pass
    return None

def safe_float(v, d=0.0):
    try: return float(v)
    except Exception:
        m = re.search(r'-?\d+\.?\d*', str(v))
        return float(m.group()) if m else d

def safe_int(v, d=0):
    try: return int(float(v))
    except Exception:
        m = re.search(r'-?\d+', str(v))
        return int(m.group()) if m else d

def scene_changed(a, b, thresh=35.0):
    if a is None or b is None: return False
    if RUST_AVAILABLE:
        # Save both frames to temp files and let Rust do parallel pixel diff
        with tempfile.TemporaryDirectory() as td:
            pa = os.path.join(td, "a.jpg")
            pb = os.path.join(td, "b.jpg")
            cv2.imwrite(pa, a)
            cv2.imwrite(pb, b)
            try:
                out = subprocess.check_output(
                    [_RUST_BIN, "diff-frames", "--a", pa, "--b", pb,
                     "--threshold", str(thresh)],
                    stderr=subprocess.DEVNULL
                )
                data = json.loads(out)
                return data["changed"]
            except Exception:
                pass
    # Python fallback
    ga = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(float)
    gb = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(float)
    if ga.shape != gb.shape: gb = cv2.resize(gb, (ga.shape[1], ga.shape[0]))
    return float(np.mean(np.abs(ga - gb))) > thresh

def _item_key(s):
    return re.sub(r'\s*\(.*?\)', '', str(s)).strip().lower()

_TRIVIAL = {"none", "n/a", "nothing", "empty", "not applicable", "unknown", "no"}

def count_elements(ctx):
    if ctx is None: return 0
    return sum(len(ctx.get(k, [])) for k in
               ["visible_structures", "visible_equipment", "access_points",
                "restricted_zones", "threat_indicators"])

def merge_contexts(base, new):
    if base is None: return new.copy()
    merged = base.copy()
    for key in ["visible_structures", "visible_equipment", "access_points",
                "restricted_zones", "threat_indicators"]:
        existing = set(_item_key(x) for x in base.get(key, []))
        merged[key] = base.get(key, []) + [x for x in new.get(key, [])
                                            if _item_key(x) not in existing]
    for key in ["facility_type", "normal_activity", "summary"]:
        v = new.get(key, "")
        if v and v.lower() not in ("unknown facility", "unknown", ""):
            merged[key] = v
    return merged

def contexts_similar(ctx1, ctx2):
    if ctx1 is None: return False
    new_count = 0
    for key in ["visible_structures", "visible_equipment", "access_points",
                "restricted_zones", "threat_indicators"]:
        existing = set(_item_key(x) for x in ctx1.get(key, []))
        for item in ctx2.get(key, []):
            if _item_key(item) not in existing: new_count += 1
    return new_count < 2

# ── Prompts (imported inline to keep this file self-contained) ────────────────
SCENE_PROMPT = """\
You are a security AI analyzing a surveillance camera feed.
Look carefully at this image and describe ONLY what you can directly see right now.
Return ONLY valid JSON:
{
  "facility_type": "describe this location honestly as it appears",
  "visible_structures": ["item (where in frame) — only physically visible"],
  "visible_equipment": ["item (where in frame) — only physically visible"],
  "access_points": ["item (where in frame) — ONLY if door/gate/opening visible"],
  "restricted_zones": ["item (where in frame) — only clearly off-limits areas"],
  "normal_activity": "what AUTHORIZED activity looks like here",
  "threat_indicators": ["patterns that would be suspicious in THIS environment"],
  "summary": "one honest sentence describing what this image shows"
}
Empty lists are fine. Only report what you can directly see."""

def build_threat_prompt(scene):
    return f"""\
You are a security AI monitoring a live camera at a {scene.get('facility_type','Unknown')}.
Site: structures={scene.get('visible_structures',[])}, equipment={scene.get('visible_equipment',[])},
restricted={scene.get('restricted_zones',[])}, normal="{scene.get('normal_activity','authorized activity')}"
Analyze ONLY this exact frame. Return ONLY raw JSON:
{{
  "detection": "short label for what you see",
  "alert_level": "CLEAR or WARNING or ALERT",
  "confidence": 0.0,
  "person_count": 0,
  "person_location": "where in frame or none",
  "threat_description": "what you see and why it is or is not a concern"
}}
Rules: CLEAR=nothing dangerous, WARNING=unusual/needs review, ALERT=clearly dangerous or unauthorized."""

def run_scene_intelligence(frame, existing=None):
    image = frame_to_pil(frame)
    raw   = llm_infer(image, SCENE_PROMPT, max_tokens=600)
    data  = parse_json(raw)
    if data is None:
        data = {"facility_type": "Unknown", "visible_structures": [],
                "visible_equipment": [], "access_points": [],
                "restricted_zones": [], "normal_activity": "authorized activity",
                "threat_indicators": [], "summary": raw[:120]}
    for f in ("visible_structures","visible_equipment","access_points",
              "restricted_zones","threat_indicators"):
        data[f] = [x for x in data.get(f,[]) if _item_key(x) not in _TRIVIAL]
    merged = merge_contexts(existing, data)
    print(f"  Location : {merged.get('facility_type','Unknown')}")
    print(f"  Elements : {count_elements(merged)} total")
    return merged, data

def run_threat_detection(frame, scene):
    image  = frame_to_pil(frame)
    prompt = build_threat_prompt(scene)
    raw    = llm_infer(image, prompt, max_tokens=300)
    data   = parse_json(raw)
    if data is None:
        return {"detection":"Parse Error","alert_level":"CLEAR","confidence":0.0,
                "person_count":0,"person_location":"none","threat_description":""}
    result = {
        "detection":          str(data.get("detection","No Detection")),
        "alert_level":        str(data.get("alert_level","CLEAR")).upper(),
        "confidence":         safe_float(data.get("confidence",0.0)),
        "person_count":       safe_int(data.get("person_count",0)),
        "person_location":    str(data.get("person_location","none")),
        "threat_description": str(data.get("threat_description","")),
    }
    return result

def extract_clip(video_path, fps, alert_time, back=5, fwd=3, out_path=None):
    start = max(0.0, alert_time - back)
    cmd = ['ffmpeg','-y','-ss',f'{start:.3f}','-i',video_path,
           '-t',f'{back+fwd:.3f}','-c:v','libx264','-preset','fast',
           '-crf','23','-an', out_path]
    r = subprocess.run(cmd, capture_output=True)
    return out_path if r.returncode == 0 else None

def save_alert(frame, result, sample_t, ts, video_path, fps, suffix=""):
    safe_ts   = ts.replace(":", "_") + suffix
    level     = result["alert_level"]
    det       = result["detection"]
    annotated = frame.copy()
    h, w      = annotated.shape[:2]
    color = (0, 50, 220) if level == "ALERT" else (0, 140, 255)
    cv2.rectangle(annotated, (0,0), (w,60), color, -1)
    cv2.putText(annotated, f"{level}  [{ts}]  {det}",
                (10,22), cv2.FONT_HERSHEY_DUPLEX, 0.6, (255,255,255), 1)
    img_path = os.path.join(args.output, f"{level}_{safe_ts}.jpg")
    cv2.imwrite(img_path, annotated)

    clip_path = None
    if video_path and not video_path.startswith("rtsp"):
        clip_out  = os.path.join(args.output, f"clip_{level}_{safe_ts}.mp4")
        clip_path = extract_clip(video_path, fps, sample_t, out_path=clip_out)

    # Upload to Supabase
    urls = store.upload_incident(result, img_path, clip_path,
                                 client_id=args.client, video_tag=args.tag)
    print(f"  [Save] {level} screenshot saved. Cloud: {bool(urls['screenshot_url'])}")
    return img_path, clip_path

# ── Main pipeline ─────────────────────────────────────────────────────────────
print(f"\nOpening: {args.input}")
print(f"Rust core: {'YES — fast seek + parallel diff' if RUST_AVAILABLE else 'NO — Python fallback'}")

is_live = args.live or args.input.startswith(("rtsp://", "http://", "https://"))

# ── Frame source: Rust seek-based extractor for files, OpenCV for live ────────
_rust_frames_dir = None
_rust_frame_list = []  # list of (timestamp_s, path)

if RUST_AVAILABLE and not is_live:
    # Pre-extract all sample frames in parallel using Rust
    _rust_frames_dir = tempfile.mkdtemp(prefix="ee_frames_")
    print(f"[Rust] Pre-extracting frames to {_rust_frames_dir} ...")
    try:
        out = subprocess.check_output(
            [_RUST_BIN, "extract-frames",
             "--input", args.input,
             "--outdir", _rust_frames_dir,
             "--interval", str(args.interval)],
            stderr=subprocess.DEVNULL
        )
        data = json.loads(out)
        _rust_frame_list = [(e["timestamp_s"], e["path"]) for e in data["frames"]]
        print(f"[Rust] Extracted {data['total']} frames in {data['elapsed_ms']}ms")
    except Exception as e:
        print(f"[Rust] Frame extraction failed ({e}), falling back to OpenCV")
        _rust_frames_dir = None
        _rust_frame_list = []

USE_RUST_FRAMES = bool(_rust_frame_list)

cap = cv2.VideoCapture(args.input)
if not cap.isOpened():
    print(f"ERROR: Cannot open {args.input}")
    sys.exit(1)

fps          = cap.get(cv2.CAP_PROP_FPS) or 25.0
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
duration_s   = total_frames / fps if not is_live else float("inf")

print(f"FPS: {fps:.1f} | Live: {is_live} | Mode: {'Rust' if USE_RUST_FRAMES else 'Python'}")
print("=" * 70)

current_context = None
stable_count    = 0
phase           = "SCANNING"
last_frame      = None
results         = []
frame_count     = 0
last_sample_t   = -args.interval

def _iter_frames():
    """Yield (sample_t, frame) — from Rust pre-extracted files or OpenCV loop."""
    if USE_RUST_FRAMES:
        for ts, path in _rust_frame_list:
            frame = cv2.imread(path)
            if frame is not None:
                yield ts, frame
    else:
        fc = 0
        last_t = -args.interval
        while True:
            ret, frame = cap.read()
            if not ret:
                if is_live:
                    time.sleep(1)
                    continue
                break
            fc += 1
            t = fc / fps
            if t - last_t < args.interval:
                continue
            last_t = t
            yield t, frame

try:
    for sample_t, frame in _iter_frames():
        ts = f"{int(sample_t // 60):02d}:{int(sample_t % 60):02d}"

        # Skip dark frames
        if np.mean(frame) < 15:
            print(f"[{ts}]  SKIP     dark frame")
            continue

        # ── SCANNING PHASE ────────────────────────────────────────────────────
        if phase == "SCANNING":
            prev = current_context
            print(f"[{ts}] SCANNING ENVIRONMENT... ({count_elements(current_context)} elements so far)")
            current_context, new_scan = run_scene_intelligence(frame, current_context)

            if contexts_similar(prev, new_scan):
                stable_count += 1
                print(f"  Stable scan {stable_count}/2")
            else:
                stable_count = 0

            if stable_count >= 2:
                phase = "MONITORING"
                last_frame = frame.copy()
                print(f"\n{'='*70}")
                print(f"  ENVIRONMENT MAPPED | {current_context.get('facility_type','Unknown')}")
                print(f"  Entering THREAT MONITORING")
                print(f"{'='*70}\n")

        # ── MONITORING PHASE ──────────────────────────────────────────────────
        elif phase == "MONITORING":
            if scene_changed(last_frame, frame):
                print(f"[{ts}] SCENE CHANGE — re-scanning...")
                stable_count = 0
                phase = "SCANNING"
                continue

            yolo_hit, yolo_labels = yolo_prefilter(frame)
            if not yolo_hit:
                print(f"[{ts}]  SKIP     YOLO: nothing detected")
                last_frame = frame.copy()
                continue

            print(f"[{ts}]  YOLO:    {', '.join(yolo_labels)} -- running LLM")
            result = run_threat_detection(frame, current_context)
            result["timestamp"]   = ts
            result["environment"] = args.tag
            result["det_conf"]    = result.pop("confidence")
            result["phase"]       = "MONITORING"
            results.append(result)

            level = result["alert_level"]
            det   = result["detection"]
            conf  = result["det_conf"]
            print(f"[{ts}]  {level:<8}  {det:<35}  conf={conf:.2f}")

            if level in ("WARNING", "ALERT"):
                video_src = args.input if not is_live else None
                save_alert(frame, result, sample_t, ts, video_src, fps)

            last_frame = frame.copy()

except KeyboardInterrupt:
    print("\nStopped by user.")

cap.release()
if _rust_frames_dir and os.path.isdir(_rust_frames_dir):
    import shutil as _shutil
    _shutil.rmtree(_rust_frames_dir, ignore_errors=True)
print(f"\n{'='*70}")
print(f"Done. {len(results)} frames analysed.")
alerts = [r for r in results if r["alert_level"] in ("WARNING","ALERT")]
print(f"Flagged: {len(alerts)}")

# Save results locally
out_json = os.path.join(args.output, f"results_{args.tag.lower()}.json")
with open(out_json, "w") as f:
    json.dump(results, f, indent=2)
print(f"Results: {out_json}")

# Upload results JSON to Supabase
store.upload_results_json(out_json, client_id=args.client, video_tag=args.tag)
print("Done.")
