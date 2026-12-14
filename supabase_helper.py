"""
Eagle Eye Vision — Supabase Helper
Handles uploading results, clips, and screenshots to Supabase so the
dashboard can read them from anywhere.

Usage:
    from supabase_helper import SupabaseStore
    store = SupabaseStore(url=os.getenv("SUPABASE_URL"), key=os.getenv("SUPABASE_KEY"))
    store.upload_incident(result, img_path, clip_path, client_id="demo")
"""

import os
import json
import mimetypes
from datetime import datetime, timezone


def _get_client(url: str, key: str):
    from supabase import create_client
    return create_client(url, key)


class SupabaseStore:
    BUCKET = "eagle-eye-media"

    def __init__(self, url: str = None, key: str = None):
        self.url = url or os.getenv("SUPABASE_URL", "")
        self.key = key or os.getenv("SUPABASE_KEY", "")
        self._sb = None
        self.enabled = bool(self.url and self.key)
        if self.enabled:
            self._sb = _get_client(self.url, self.key)
            print(f"[Supabase] Connected to {self.url[:40]}...")
        else:
            print("[Supabase] No credentials — results stay local only.")

    # ── Upload a file to Storage ──────────────────────────────────────────────
    def upload_file(self, local_path: str, remote_path: str) -> str | None:
        """Upload local_path to Storage at remote_path. Returns public URL or None."""
        if not self.enabled or not os.path.exists(local_path):
            return None
        try:
            mime = mimetypes.guess_type(local_path)[0] or "application/octet-stream"
            with open(local_path, "rb") as f:
                self._sb.storage.from_(self.BUCKET).upload(
                    remote_path, f,
                    file_options={"content-type": mime, "upsert": "true"},
                )
            url = self._sb.storage.from_(self.BUCKET).get_public_url(remote_path)
            return url
        except Exception as e:
            print(f"[Supabase] Upload failed ({remote_path}): {e}")
            return None

    # ── Write one incident row ────────────────────────────────────────────────
    def write_incident(self, result: dict, screenshot_url: str = None,
                       clip_url: str = None, client_id: str = "demo",
                       video_tag: str = "VIDEO") -> bool:
        """Insert one incident row into the incidents table."""
        if not self.enabled:
            return False
        try:
            row = {
                "client_id":          client_id,
                "video_tag":          video_tag,
                "timestamp":          result.get("timestamp", ""),
                "alert_level":        result.get("alert_level", "CLEAR"),
                "detection":          result.get("detection", ""),
                "threat_description": result.get("threat_description", ""),
                "confidence":         float(result.get("det_conf", result.get("confidence", 0.0))),
                "person_count":       int(result.get("person_count", 0)),
                "person_location":    result.get("person_location", "none"),
                "phase":              result.get("phase", "MONITORING"),
                "environment":        result.get("environment", ""),
                "screenshot_url":     screenshot_url,
                "clip_url":           clip_url,
                "created_at":         datetime.now(timezone.utc).isoformat(),
            }
            self._sb.table("incidents").insert(row).execute()
            return True
        except Exception as e:
            print(f"[Supabase] Write incident failed: {e}")
            return False

    # ── Upload demo video ─────────────────────────────────────────────────────
    def upload_demo_video(self, local_path: str, client_id: str = "demo",
                          video_tag: str = "VIDEO") -> str | None:
        filename = os.path.basename(local_path)
        remote   = f"{client_id}/{video_tag}/{filename}"
        url      = self.upload_file(local_path, remote)
        if url:
            print(f"[Supabase] Demo video uploaded: {url[:60]}...")
        return url

    # ── Full incident upload (screenshot + clip + DB row) ─────────────────────
    def upload_incident(self, result: dict, img_path: str = None,
                        clip_path: str = None, client_id: str = "demo",
                        video_tag: str = "VIDEO") -> dict:
        """
        Upload screenshot and clip to Storage, then write the incident row.
        Returns dict with screenshot_url and clip_url (None if upload failed).
        """
        ts_safe = result.get("timestamp", "00_00").replace(":", "_")
        level   = result.get("alert_level", "CLEAR")
        phase   = "_scan" if result.get("phase") == "SCANNING" else ""

        screenshot_url = None
        clip_url       = None

        if img_path and os.path.exists(img_path):
            remote = f"{client_id}/{video_tag}/{level}_{ts_safe}{phase}.jpg"
            screenshot_url = self.upload_file(img_path, remote)

        if clip_path and os.path.exists(clip_path):
            remote = f"{client_id}/{video_tag}/clip_{level}_{ts_safe}{phase}.mp4"
            clip_url = self.upload_file(clip_path, remote)

        self.write_incident(result, screenshot_url, clip_url, client_id, video_tag)

        return {"screenshot_url": screenshot_url, "clip_url": clip_url}

    # ── Fetch incidents for dashboard ─────────────────────────────────────────
    def fetch_incidents(self, client_id: str = "demo",
                        video_tag: str = None) -> list[dict]:
        """Fetch all incidents for a client, optionally filtered by video_tag."""
        if not self.enabled:
            return []
        try:
            q = self._sb.table("incidents").select("*").eq("client_id", client_id)
            if video_tag:
                q = q.eq("video_tag", video_tag)
            q = q.order("created_at", desc=False)
            return q.execute().data or []
        except Exception as e:
            print(f"[Supabase] Fetch failed: {e}")
            return []

    # ── Upload local results.json to storage ──────────────────────────────────
    def upload_results_json(self, local_path: str, client_id: str = "demo",
                            video_tag: str = "VIDEO") -> str | None:
        remote = f"{client_id}/{video_tag}/results.json"
        return self.upload_file(local_path, remote)
