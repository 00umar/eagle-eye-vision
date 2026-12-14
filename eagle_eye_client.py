"""
Eagle Eye Vision — Client Incident Viewer
Run: streamlit run eagle_eye_client.py

Storage modes:
  Local  — reads files from eagle_eye_alerts/ folder (default, for dev)
  Cloud  — reads from Supabase (when SUPABASE_URL is set via st.secrets or env)
"""

import streamlit as st
import json
import os

# ── Supabase (cloud mode) ─────────────────────────────────────────────────────
def _get_supabase():
    """Return a Supabase SupabaseStore if credentials are configured, else None."""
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
    page_title="Eagle Eye — Security Alerts",
    page_icon="🦅",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Styling ───────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}
.stApp {
    background-color: #0b0f14;
    color: #d1d9e0;
}
section[data-testid="stSidebar"] {
    background-color: #0f1419;
}

/* Tabs overrides */
.stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    background: transparent;
    border-bottom: 1px solid #1c2a38;
    padding-bottom: 0;
}
.stTabs [data-baseweb="tab"] {
    background: transparent;
    color: #4a7090;
    border-radius: 6px 6px 0 0;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 500;
    letter-spacing: 0.5px;
    border: 1px solid transparent;
    border-bottom: none;
}
.stTabs [aria-selected="true"] {
    background: #111820 !important;
    color: #e2e8f0 !important;
    border-color: #1c2a38 !important;
    border-bottom-color: #111820 !important;
}
.stTabs [data-baseweb="tab-panel"] {
    background: #111820;
    border: 1px solid #1c2a38;
    border-top: none;
    border-radius: 0 0 8px 8px;
    padding: 24px;
}

/* Header */
.client-header {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 28px 0 20px 0;
    border-bottom: 1px solid #1c2a38;
    margin-bottom: 24px;
}
.client-logo { font-size: 38px; line-height: 1; }
.client-title {
    font-size: 22px;
    font-weight: 600;
    color: #e2e8f0;
    letter-spacing: 1px;
}
.client-asset {
    font-size: 13px;
    color: #4a7090;
    margin-top: 2px;
}
.client-count {
    font-size: 12px;
    color: #4a7090;
    padding: 5px 14px;
    border: 1px solid #1c2a38;
    border-radius: 20px;
}
.client-counts { margin-left: auto; display: flex; gap: 8px; }

/* Section label */
.section-label {
    font-size: 10px;
    font-weight: 600;
    color: #2a4a65;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    margin-bottom: 12px;
}
.section-divider {
    border: none;
    border-top: 1px solid #1c2a38;
    margin: 28px 0;
}

/* Incident card */
.incident-card-alert {
    border-left: 4px solid #ef4444;
    background: #0d1520;
    border-radius: 0 8px 8px 0;
    padding: 18px 22px;
    margin-bottom: 16px;
}
.incident-card-warning {
    border-left: 4px solid #f59e0b;
    background: #0d1520;
    border-radius: 0 8px 8px 0;
    padding: 18px 22px;
    margin-bottom: 16px;
}
.incident-ts {
    font-size: 11px;
    font-weight: 500;
    color: #4a7090;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin-bottom: 8px;
}
.incident-level-alert {
    display: inline-block;
    background: #450a0a;
    color: #fca5a5;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.5px;
    padding: 2px 10px;
    border-radius: 4px;
    margin-bottom: 10px;
}
.incident-level-warning {
    display: inline-block;
    background: #431407;
    color: #fcd34d;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.5px;
    padding: 2px 10px;
    border-radius: 4px;
    margin-bottom: 10px;
}
.incident-desc {
    font-size: 15px;
    color: #c8d6e0;
    line-height: 1.65;
    margin-bottom: 4px;
}
.media-label {
    font-size: 10px;
    color: #2a4a65;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin-bottom: 6px;
    margin-top: 14px;
}
.no-incidents {
    text-align: center;
    color: #2a4a65;
    font-size: 15px;
    padding: 40px 0;
}

/* Footer */
.client-footer {
    text-align: center;
    font-size: 11px;
    color: #1c2a38;
    padding: 30px 0 10px 0;
    border-top: 1px solid #111820;
    margin-top: 20px;
}
</style>
""", unsafe_allow_html=True)

# ── Folder path (collapsed sidebar) ───────────────────────────────────────────
with st.sidebar:
    _default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eagle_eye_alerts")
    results_dir = st.text_input("Results folder", value=_default)

# ── Video registry ─────────────────────────────────────────────────────────────
VIDEOS = [
    {
        "tag":        "VIDEO 3",
        "label":      "Tower Collapse",
        "demo_video": "eagle_eye_demo.mp4",
        "results":    "results.json",
    },
    {
        "tag":        "VIDEO 1",
        "label":      "Tower Climber",
        "demo_video": "eagle_eye_v1_demo.mp4",
        "results":    "results_v1.json",
    },
]

# ── Helpers ────────────────────────────────────────────────────────────────────
def load_incidents(results_path, video_tag=None):
    """Return (list_of_incidents, all_results) or (None, None) if unavailable."""
    # Cloud mode: read from Supabase
    if CLOUD_MODE and video_tag:
        rows = _sb.fetch_incidents(client_id="demo", video_tag=video_tag)
        if not rows:
            return None, None
        incidents = [r for r in rows if r["alert_level"] in ("ALERT", "WARNING")]
        return incidents, rows
    # Local mode: read from file
    if not os.path.exists(results_path):
        return None, None
    with open(results_path) as f:
        all_results = json.load(f)
    incidents = [r for r in all_results if r["alert_level"] in ("ALERT", "WARNING")]
    return incidents, all_results

def incident_count_label(incidents):
    if incidents is None:
        return "no data"
    n = len(incidents)
    return f"{n} incident{'s' if n != 1 else ''}"

# ── Pre-load counts for header ─────────────────────────────────────────────────
counts = []
for v in VIDEOS:
    inc, _ = load_incidents(os.path.join(results_dir, v["results"]),
                            video_tag=v["tag"].replace(" ", "_"))
    counts.append(incident_count_label(inc))

# ── Header ────────────────────────────────────────────────────────────────────
counts_html = "".join(
    f'<div class="client-count">{v["tag"]}: {c}</div>'
    for v, c in zip(VIDEOS, counts)
)
st.markdown(f"""
<div class="client-header">
  <div class="client-logo">🦅</div>
  <div>
    <div class="client-title">Eagle Eye Vision</div>
    <div class="client-asset">Infrastructure Security Monitoring</div>
  </div>
  <div class="client-counts">{counts_html}</div>
</div>
""", unsafe_allow_html=True)

# ── Video tabs ────────────────────────────────────────────────────────────────
tab_labels = [f"  {v['tag']}  ·  {v['label']}  " for v in VIDEOS]
tabs = st.tabs(tab_labels)

for tab, video in zip(tabs, VIDEOS):
    with tab:
        demo_path    = os.path.join(results_dir, video["demo_video"])
        results_path = os.path.join(results_dir, video["results"])
        incidents, all_results = load_incidents(
            results_path, video_tag=video["tag"].replace(" ", "_")
        )

        # ── Full detection video ───────────────────────────────────────────
        st.markdown('<div class="section-label">Full Detection Recording</div>',
                    unsafe_allow_html=True)
        # Cloud mode: fetch demo video URL from Supabase storage
        if CLOUD_MODE:
            tag_key  = video["tag"].replace(" ", "_")
            demo_url = _sb._sb.storage.from_(_sb.BUCKET).get_public_url(
                f"demo/{tag_key}/{video['demo_video']}"
            ) if _sb.enabled else None
            if demo_url:
                vid_col, _ = st.columns([3, 1])
                with vid_col:
                    st.video(demo_url)
            else:
                st.info("Demo video not yet uploaded to cloud storage.")
        elif os.path.exists(demo_path):
            vid_col, _ = st.columns([3, 1])
            with vid_col:
                st.video(demo_path)
        else:
            st.markdown(
                '<div class="no-incidents">Demo video not found in results folder.</div>',
                unsafe_allow_html=True,
            )

        st.markdown('<hr class="section-divider">', unsafe_allow_html=True)

        # ── Incident log ───────────────────────────────────────────────────
        if incidents is None:
            st.markdown('<div class="section-label">Incident Log</div>',
                        unsafe_allow_html=True)
            st.info(
                "Pipeline has not been run on this video yet. "
                "Run Cell 6 in the notebook and download the results to populate the incident log."
            )

        elif not incidents:
            st.markdown('<div class="section-label">Incident Log</div>',
                        unsafe_allow_html=True)
            st.markdown('<div class="no-incidents">No incidents recorded for this session.</div>',
                        unsafe_allow_html=True)

        else:
            n   = len(incidents)
            lbl = f"{n} incident{'s' if n != 1 else ''} detected"
            st.markdown(
                f'<div class="section-label">Incident Log &nbsp;'
                f'<span style="color:#4a7090;font-weight:400">{lbl}</span></div>',
                unsafe_allow_html=True,
            )

            for r in incidents:
                level = r["alert_level"]
                ts    = r["timestamp"]
                desc  = r.get("threat_description", r.get("detection", "Incident detected."))

                card_cls = "incident-card-alert"   if level == "ALERT"   else "incident-card-warning"
                lvl_cls  = "incident-level-alert"  if level == "ALERT"   else "incident-level-warning"

                ts_safe = ts.replace(":", "_")
                suffix  = "_scan" if r.get("phase") == "SCANNING" else ""

                # Cloud mode: URLs come directly from Supabase row
                if CLOUD_MODE:
                    img_path  = r.get("screenshot_url") or None
                    clip_path = r.get("clip_url") or None
                else:
                    img_candidates = [
                        os.path.join(results_dir, f"{level}_{ts_safe}{suffix}.jpg"),
                        os.path.join(results_dir, f"{level}_{ts_safe}.jpg"),
                    ]
                    img_path = next((p for p in img_candidates if os.path.exists(p)), None)
                    clip_candidates = [
                        os.path.join(results_dir, f"clip_{level}_{ts_safe}{suffix}.mp4"),
                        os.path.join(results_dir, f"clip_{level}_{ts_safe}.mp4"),
                    ]
                    clip_path = next((p for p in clip_candidates if os.path.exists(p)), None)

                # Card header
                st.markdown(f"""
                <div class="{card_cls}">
                  <div class="incident-ts">Incident &nbsp;·&nbsp; {ts}</div>
                  <div class="{lvl_cls}">{level}</div>
                  <div class="incident-desc">{desc}</div>
                </div>
                """, unsafe_allow_html=True)

                # Media: screenshot + clip
                if img_path or clip_path:
                    left, right = st.columns(2)
                    with left:
                        if img_path:
                            st.markdown('<div class="media-label">Screenshot</div>',
                                        unsafe_allow_html=True)
                            st.image(img_path, use_container_width=True)
                    with right:
                        if clip_path:
                            st.markdown('<div class="media-label">Incident Clip</div>',
                                        unsafe_allow_html=True)
                            st.video(clip_path)
                            with open(clip_path, "rb") as _vf:
                                st.download_button(
                                    "Download clip",
                                    _vf,
                                    file_name=os.path.basename(clip_path),
                                    mime="video/mp4",
                                    key=f"dl_{video['tag']}_{ts}",
                                )

                st.markdown(
                    "<hr style='border-color:#0d1520;margin:6px 0 20px 0;'>",
                    unsafe_allow_html=True,
                )

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown(
    '<div class="client-footer">Secured by Eagle Eye Vision &nbsp;•&nbsp; Unauthorized access monitoring</div>',
    unsafe_allow_html=True,
)
