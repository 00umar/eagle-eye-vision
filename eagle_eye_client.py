"""
Eagle Eye Vision — Command Center Dashboard
Run: streamlit run eagle_eye_client.py
"""

import streamlit as st
import json
import os
import base64
from datetime import datetime, timezone

# ── Supabase (cloud mode) ─────────────────────────────────────────────────────
def _get_supabase():
    try:
        url = st.secrets.get("SUPABASE_URL") or os.getenv("SUPABASE_URL", "")
        key = st.secrets.get("SUPABASE_KEY") or os.getenv("SUPABASE_KEY", "")
        if url and key:
            from supabase_helper import SupabaseStore
            return SupabaseStore(url=url, key=key)
    except Exception:
        pass
    return None

_sb = _get_supabase()
CLOUD_MODE = _sb is not None and _sb.enabled

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Eagle Eye — Command Center",
    page_icon="🦅",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Rajdhani:wght@500;600;700&display=swap');

*, *::before, *::after { box-sizing: border-box; }

html, body, [class*="css"] {
    font-family: 'Rajdhani', sans-serif;
    background-color: #050a0f;
    color: #c0d4e0;
}
.stApp { background-color: #050a0f; }

/* ── HIDE STREAMLIT CHROME ───────────────────────────────────────────── */
#MainMenu { visibility: hidden; }
header[data-testid="stHeader"] { display: none; }
footer { visibility: hidden; }
[data-testid="stToolbar"] { display: none; }
.stDeployButton { display: none; }
section[data-testid="stSidebar"] { background-color: #040c14; }
.block-container { padding-top: 1rem; padding-bottom: 2rem; max-width: 1400px; }

/* ── HUD TOP BAR ─────────────────────────────────────────────────────── */
.hud-topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 16px 0 16px 0;
    margin-bottom: 24px;
    border-bottom: 1px solid #0a2030;
    position: relative;
}
.hud-topbar::after {
    content: '';
    position: absolute;
    bottom: -1px; left: 10%; right: 10%;
    height: 1px;
    background: linear-gradient(90deg, transparent, #0a6adc80, transparent);
}
.hud-brand { display: flex; align-items: center; gap: 16px; }
.hud-ring {
    width: 46px; height: 46px;
    border: 1px solid #0a4a8a;
    border-radius: 50%;
    display: flex; align-items: center; justify-content: center;
    font-size: 22px;
    position: relative;
    background: #040e1a;
}
.hud-ring::before {
    content: '';
    position: absolute;
    top: -5px; right: -5px;
    width: 8px; height: 8px;
    background: #0a7af4;
    border-radius: 50%;
    box-shadow: 0 0 6px #0a7af4;
}
.hud-name {
    font-family: 'Rajdhani', sans-serif;
    font-size: 22px; font-weight: 700;
    color: #ddeeff;
    letter-spacing: 4px; text-transform: uppercase;
    line-height: 1;
}
.hud-sub {
    font-family: 'Space Mono', monospace;
    font-size: 9px; color: #1a5070;
    letter-spacing: 1.5px; margin-top: 4px;
}
.hud-pill {
    display: inline-flex; align-items: center; gap: 8px;
    background: #030c16;
    border: 1px solid #0a2535;
    border-radius: 20px;
    padding: 7px 18px;
    font-family: 'Space Mono', monospace;
    font-size: 10px; color: #22c55e;
    letter-spacing: 1.5px;
}
.hud-dot {
    width: 6px; height: 6px;
    background: #22c55e; border-radius: 50%;
    animation: blink 2s ease-in-out infinite;
}
@keyframes blink { 0%,100%{opacity:1;} 50%{opacity:0.25;} }
.hud-right { text-align: right; }
.hud-utc {
    font-family: 'Space Mono', monospace;
    font-size: 11px; color: #0a7af4; letter-spacing: 1px;
}
.hud-build {
    font-family: 'Space Mono', monospace;
    font-size: 9px; color: #0a2535; margin-top: 3px; letter-spacing: 1px;
}

/* ── STAT TILES ──────────────────────────────────────────────────────── */
.stat-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
    margin-bottom: 24px;
}
.stat-tile {
    background: #040e18;
    border: 1px solid #0a2030;
    border-radius: 3px;
    padding: 18px 16px 14px;
    position: relative;
    overflow: hidden;
}
.stat-tile::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: var(--tile-color);
}
.stat-tile::after {
    content: '';
    position: absolute;
    bottom: 7px; right: 7px;
    width: 12px; height: 12px;
    border-bottom: 1px solid #0a2030;
    border-right: 1px solid #0a2030;
}
.stat-label {
    font-family: 'Space Mono', monospace;
    font-size: 8px; color: #1a5070;
    letter-spacing: 2px; text-transform: uppercase;
    margin-bottom: 10px;
}
.stat-num {
    font-family: 'Space Mono', monospace;
    font-size: 40px; font-weight: 700;
    line-height: 1;
    color: var(--tile-color);
}
.stat-unit {
    font-family: 'Space Mono', monospace;
    font-size: 8px; color: #0a3050;
    letter-spacing: 1px; margin-top: 5px;
}

/* ── SECTION LABEL ───────────────────────────────────────────────────── */
.sec-lbl {
    font-family: 'Space Mono', monospace;
    font-size: 8px; color: #0f3a55;
    letter-spacing: 2.5px; text-transform: uppercase;
    display: flex; align-items: center; gap: 12px;
    margin-bottom: 10px;
}
.sec-lbl::after { content:''; flex:1; height:1px; background:#0a2030; }

/* ── HUD VIDEO FRAME ─────────────────────────────────────────────────── */
.hud-frame {
    position: relative;
    background: #020810;
    border: 1px solid #0a2030;
    padding: 3px;
    margin-bottom: 24px;
}
.hud-frame .c { position:absolute; width:18px; height:18px; }
.hud-frame .c.tl { top:-1px; left:-1px; border-top:2px solid #0a7af4; border-left:2px solid #0a7af4; }
.hud-frame .c.tr { top:-1px; right:-1px; border-top:2px solid #0a7af4; border-right:2px solid #0a7af4; }
.hud-frame .c.bl { bottom:-1px; left:-1px; border-bottom:2px solid #0a7af4; border-left:2px solid #0a7af4; }
.hud-frame .c.br { bottom:-1px; right:-1px; border-bottom:2px solid #0a7af4; border-right:2px solid #0a7af4; }
.hud-frame-lbl {
    position:absolute; top:10px; left:28px;
    font-family:'Space Mono',monospace; font-size:9px;
    color:#0a7af4; letter-spacing:1px; opacity:0.6; z-index:1;
}
.hud-frame-ts {
    position:absolute; bottom:10px; right:28px;
    font-family:'Space Mono',monospace; font-size:9px;
    color:#0a7af4; letter-spacing:1px; opacity:0.6; z-index:1;
}
.hud-frame img {
    width: 100%;
    display: block;
}

/* ── INCIDENT CARDS ──────────────────────────────────────────────────── */
.inc-card {
    background: #040e18;
    border: 1px solid #0a2030;
    border-radius: 2px;
    padding: 16px 20px;
    margin-bottom: 10px;
    position: relative;
}
.inc-card.alert  { border-left: 3px solid #ef2222; }
.inc-card.warn   { border-left: 3px solid #f59e0b; }
.inc-header { display:flex; align-items:center; gap:14px; margin-bottom:10px; }
.inc-badge {
    font-family:'Space Mono',monospace;
    font-size:9px; font-weight:700; letter-spacing:2px;
    padding:3px 10px; border-radius:2px;
}
.inc-badge.alert { background:#140303; color:#ef2222; border:1px solid #ef222228; }
.inc-badge.warn  { background:#140a00; color:#f59e0b; border:1px solid #f59e0b28; }
.inc-ts { font-family:'Space Mono',monospace; font-size:10px; color:#0f3a55; letter-spacing:1px; }
.inc-detect { font-size:16px; font-weight:600; color:#ddeeff; margin-bottom:5px; letter-spacing:0.5px; }
.inc-desc { font-size:13px; color:#3a6a8a; line-height:1.65; }
.inc-meta {
    display:flex; gap:22px; margin-top:12px; padding-top:10px;
    border-top:1px solid #071525;
}
.inc-meta-k { font-family:'Space Mono',monospace; font-size:8px; color:#0f3a55; letter-spacing:1.5px; }
.inc-meta-v { font-family:'Space Mono',monospace; font-size:11px; color:#2a7aaa; display:block; margin-top:2px; }
.media-lbl { font-family:'Space Mono',monospace; font-size:8px; color:#0f3a55; letter-spacing:2px; margin:14px 0 6px 0; }

/* ── TABS ────────────────────────────────────────────────────────────── */
.stTabs [data-baseweb="tab-list"] {
    gap: 2px; background: transparent;
    border-bottom: 1px solid #0a2030;
}
.stTabs [data-baseweb="tab"] {
    background: transparent; color: #0f3a55;
    border-radius: 3px 3px 0 0; padding: 10px 24px;
    font-family: 'Space Mono', monospace;
    font-size: 10px; letter-spacing: 1px; text-transform: uppercase;
    border: 1px solid transparent; border-bottom: none;
}
.stTabs [aria-selected="true"] {
    background: #040e18 !important; color: #0a7af4 !important;
    border-color: #0a2030 !important; border-bottom-color: #040e18 !important;
}
.stTabs [data-baseweb="tab-panel"] {
    background: #040e18;
    border: 1px solid #0a2030; border-top: none;
    border-radius: 0 0 4px 4px; padding: 20px;
}

/* ── NO DATA ─────────────────────────────────────────────────────────── */
.no-data {
    font-family: 'Space Mono', monospace;
    font-size: 11px; color: #0f3a55;
    text-align: center; padding: 50px 0; letter-spacing: 1px;
}

/* ── FOOTER ──────────────────────────────────────────────────────────── */
.hud-footer {
    font-family: 'Space Mono', monospace;
    font-size: 9px; color: #0a2030;
    text-align: center; padding: 24px 0 8px 0;
    letter-spacing: 2px;
}
</style>
""", unsafe_allow_html=True)

# ── Sidebar (folder path, collapsed by default) ───────────────────────────────
with st.sidebar:
    _default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eagle_eye_alerts")
    results_dir = st.text_input("Results folder", value=_default)

# ── Video registry ────────────────────────────────────────────────────────────
VIDEOS = [
    {"tag": "VIDEO_3", "label": "Tower Collapse",
     "demo_video": "eagle_eye_demo.mp4", "results": "results.json"},
    {"tag": "VIDEO_1", "label": "Tower Climber",
     "demo_video": "eagle_eye_v1_demo.mp4", "results": "results_v1.json"},
]

# ── Helpers ───────────────────────────────────────────────────────────────────
def load_incidents(results_path, video_tag=None):
    if CLOUD_MODE and video_tag:
        rows = _sb.fetch_incidents(client_id="demo", video_tag=video_tag)
        if not rows:
            return None, None
        return [r for r in rows if r["alert_level"] in ("ALERT", "WARNING")], rows
    if not os.path.exists(results_path):
        return None, None
    with open(results_path) as f:
        all_results = json.load(f)
    return [r for r in all_results if r["alert_level"] in ("ALERT", "WARNING")], all_results

def img_to_b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()

def _stat(label, value, color, unit=""):
    return f"""
<div class="stat-tile" style="--tile-color:{color}">
  <div class="stat-label">{label}</div>
  <div class="stat-num">{value}</div>
  <div class="stat-unit">{unit}</div>
</div>"""

# ── UTC clock ─────────────────────────────────────────────────────────────────
now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d  %H:%M UTC")

# ── HUD Top Bar ───────────────────────────────────────────────────────────────
st.markdown(f"""
<div class="hud-topbar">
  <div class="hud-brand">
    <div class="hud-ring">🦅</div>
    <div>
      <div class="hud-name">Eagle Eye Vision</div>
      <div class="hud-sub">INFRASTRUCTURE SECURITY MONITORING  ·  AI THREAT DETECTION</div>
    </div>
  </div>
  <div>
    <div class="hud-pill"><div class="hud-dot"></div>SYSTEM ACTIVE</div>
  </div>
  <div class="hud-right">
    <div class="hud-utc">{now_utc}</div>
    <div class="hud-build">GEMINI 2.0 FLASH  ·  YOLO v11  ·  v2.0</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab_labels = [f"  {v['tag'].replace('_',' ')}  ·  {v['label']}  " for v in VIDEOS]
tabs = st.tabs(tab_labels)

for tab, video in zip(tabs, VIDEOS):
    with tab:
        results_path = os.path.join(results_dir, video["results"])
        demo_path    = os.path.join(results_dir, video["demo_video"])
        incidents, all_results = load_incidents(results_path, video_tag=video["tag"])

        # ── Stat tiles ────────────────────────────────────────────────────
        n_alert  = len([r for r in (incidents or []) if r["alert_level"] == "ALERT"])
        n_warn   = len([r for r in (incidents or []) if r["alert_level"] == "WARNING"])
        n_total  = len(incidents) if incidents is not None else 0
        n_person = sum(r.get("person_count", 0) for r in (incidents or []))
        avg_conf = (
            sum(r.get("det_conf", r.get("confidence", 0)) for r in (incidents or []))
            / max(n_total, 1)
        ) if n_total else 0

        st.markdown(f"""
        <div class="stat-grid">
          {_stat("ALERTS", n_alert, "#ef2222", "CRITICAL")}
          {_stat("WARNINGS", n_warn, "#f59e0b", "CAUTION")}
          {_stat("PERSONS", n_person, "#0a7af4", "DETECTED")}
          {_stat("CONF", f"{avg_conf:.2f}", "#22c55e", "AVG CONFIDENCE")}
        </div>
        """, unsafe_allow_html=True)

        # ── Full detection video ───────────────────────────────────────────
        st.markdown('<div class="sec-lbl">Full Detection Recording</div>',
                    unsafe_allow_html=True)

        st.markdown("""
        <div class="hud-frame">
          <span class="c tl"></span><span class="c tr"></span>
          <span class="c bl"></span><span class="c br"></span>
          <div class="hud-frame-lbl">EAGLE EYE  ·  DETECTION FEED</div>
        """, unsafe_allow_html=True)

        if CLOUD_MODE:
            tag_key  = video["tag"]
            demo_url = _sb._sb.storage.from_(_sb.BUCKET).get_public_url(
                f"demo/{tag_key}/{video['demo_video']}"
            ) if _sb.enabled else None
            if demo_url:
                st.video(demo_url)
            else:
                st.markdown('<div class="no-data">— DEMO VIDEO NOT YET UPLOADED —</div>',
                            unsafe_allow_html=True)
        elif os.path.exists(demo_path):
            st.video(demo_path)
        else:
            st.markdown('<div class="no-data">— NO RECORDING AVAILABLE —</div>',
                        unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        # ── Incident log ───────────────────────────────────────────────────
        if incidents is None:
            st.markdown(
                '<div class="no-data">— PIPELINE NOT YET RUN ON THIS VIDEO —<br>'
                '<span style="font-size:9px;color:#071525">RUN CELL 6 IN NOTEBOOK AND DOWNLOAD RESULTS</span></div>',
                unsafe_allow_html=True,
            )
        elif not incidents:
            st.markdown('<div class="no-data">— NO INCIDENTS RECORDED —</div>',
                        unsafe_allow_html=True)
        else:
            lbl = f"{n_total} INCIDENT{'S' if n_total != 1 else ''} DETECTED"
            st.markdown(f'<div class="sec-lbl">{lbl}</div>', unsafe_allow_html=True)

            for r in incidents:
                level   = r["alert_level"]
                ts      = r.get("timestamp", "--:--")
                detect  = r.get("detection", "Unknown")
                desc    = r.get("threat_description", r.get("detection", ""))
                conf    = r.get("det_conf", r.get("confidence", 0))
                persons = r.get("person_count", 0)
                phase   = r.get("phase", "MONITORING")
                lc      = level.lower()

                ts_safe = ts.replace(":", "_")
                suffix  = "_scan" if phase == "SCANNING" else ""

                # Cloud: URLs from Supabase row
                if CLOUD_MODE:
                    img_url  = r.get("screenshot_url") or None
                    clip_url = r.get("clip_url") or None
                else:
                    img_cands = [
                        os.path.join(results_dir, f"{level}_{ts_safe}{suffix}.jpg"),
                        os.path.join(results_dir, f"{level}_{ts_safe}.jpg"),
                    ]
                    img_url = next((p for p in img_cands if os.path.exists(p)), None)
                    clip_cands = [
                        os.path.join(results_dir, f"clip_{level}_{ts_safe}{suffix}.mp4"),
                        os.path.join(results_dir, f"clip_{level}_{ts_safe}.mp4"),
                    ]
                    clip_url = next((p for p in clip_cands if os.path.exists(p)), None)

                # Card
                st.markdown(f"""
                <div class="inc-card {lc}">
                  <div class="inc-header">
                    <span class="inc-badge {lc}">{level}</span>
                    <span class="inc-ts">T+ {ts}  ·  {phase}</span>
                  </div>
                  <div class="inc-detect">{detect}</div>
                  <div class="inc-desc">{desc}</div>
                  <div class="inc-meta">
                    <div><div class="inc-meta-k">CONFIDENCE</div><div class="inc-meta-v">{float(conf):.2f}</div></div>
                    <div><div class="inc-meta-k">PERSONS</div><div class="inc-meta-v">{persons}</div></div>
                    <div><div class="inc-meta-k">LOCATION</div><div class="inc-meta-v">{r.get('person_location','none').upper()}</div></div>
                    <div><div class="inc-meta-k">PHASE</div><div class="inc-meta-v">{phase}</div></div>
                  </div>
                </div>
                """, unsafe_allow_html=True)

                # Media
                if img_url or clip_url:
                    left, right = st.columns(2)
                    with left:
                        if img_url:
                            st.markdown('<div class="media-lbl">INCIDENT FRAME</div>',
                                        unsafe_allow_html=True)
                            if CLOUD_MODE:
                                st.markdown(f"""
                                <div class="hud-frame">
                                  <span class="c tl"></span><span class="c tr"></span>
                                  <span class="c bl"></span><span class="c br"></span>
                                  <img src="{img_url}">
                                </div>""", unsafe_allow_html=True)
                            else:
                                b64 = img_to_b64(img_url)
                                st.markdown(f"""
                                <div class="hud-frame">
                                  <span class="c tl"></span><span class="c tr"></span>
                                  <span class="c bl"></span><span class="c br"></span>
                                  <img src="data:image/jpeg;base64,{b64}">
                                </div>""", unsafe_allow_html=True)
                    with right:
                        if clip_url:
                            st.markdown('<div class="media-lbl">INCIDENT CLIP</div>',
                                        unsafe_allow_html=True)
                            st.video(clip_url)
                            if not CLOUD_MODE:
                                with open(clip_url, "rb") as _vf:
                                    st.download_button(
                                        "↓ Download clip",
                                        _vf,
                                        file_name=os.path.basename(clip_url),
                                        mime="video/mp4",
                                        key=f"dl_{video['tag']}_{ts}",
                                    )

                st.markdown(
                    "<div style='height:16px;border-bottom:1px solid #071525;margin-bottom:16px;'></div>",
                    unsafe_allow_html=True,
                )

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown(
    '<div class="hud-footer">EAGLE EYE VISION  ·  UNAUTHORIZED ACCESS MONITORING  ·  AI-POWERED THREAT DETECTION</div>',
    unsafe_allow_html=True,
)
