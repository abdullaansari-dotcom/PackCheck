"""Supabase logging over the REST API (no SDK needed). Every function degrades gracefully:
if Supabase is not configured or a call fails, the scan still works and nothing is raised."""
from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, List, Optional

import httpx

from . import config
from .models import ScanResult

log = logging.getLogger("packcheck.db")
_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def _h(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    h = {"apikey": config.SUPABASE_SERVICE_KEY, "Authorization": f"Bearer {config.SUPABASE_SERVICE_KEY}"}
    h.update(extra or {})
    return h


def save_scan(result: ScanResult, image_bytes: Optional[bytes] = None,
              content_type: str = "image/jpeg", user_id: Optional[str] = None) -> Optional[str]:
    """Saved only for a logged-in user (anonymous scans keep no history)."""
    if not config.supabase_enabled() or not user_id:
        return None
    sid = str(uuid.uuid4())
    try:
        with httpx.Client(timeout=20) as c:
            image_path = None
            if image_bytes:
                path = f"{sid}.{_EXT.get(content_type, 'jpg')}"
                r = c.post(f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{path}",
                           headers=_h({"Content-Type": content_type, "x-upsert": "true"}), content=image_bytes)
                if r.is_success:
                    image_path = path
                else:
                    log.warning("image upload failed: %s %s", r.status_code, r.text[:200])
            row = {
                "id": sid,
                "category": result.category,
                "pack_type": result.pack_type,
                "input_mode": result.input_mode,
                "image_path": image_path,
                "raw_text": result.raw_text,
                "avg_ocr_confidence": result.avg_ocr_confidence,
                "verdict": result.verdict,
                "fail_count": result.summary.get("FAIL", 0),
                "review_count": result.summary.get("REVIEW", 0),
                "result": result.model_dump(mode="json"),
                "user_id": user_id,
            }
            r = c.post(f"{config.SUPABASE_URL}/rest/v1/scans",
                       headers=_h({"Content-Type": "application/json", "Prefer": "return=minimal"}), json=row)
            r.raise_for_status()
        prune_scans(user_id)
        return sid
    except Exception:
        log.exception("could not save scan to Supabase")
        return None


def list_scans(limit: int = 10, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    if not config.supabase_enabled() or not user_id:
        return []
    try:
        r = httpx.get(f"{config.SUPABASE_URL}/rest/v1/scans", headers=_h(), timeout=15, params={
            "select": "id,created_at,category,verdict,fail_count,review_count,input_mode",
            "user_id": f"eq.{user_id}", "order": "created_at.desc", "limit": str(limit)})
        r.raise_for_status()
        return r.json()
    except Exception:
        log.exception("could not list scans")
        return []


def get_scan(scan_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """A scan is only returned to the user who owns it."""
    if not config.supabase_enabled() or not user_id:
        return None
    try:
        r = httpx.get(f"{config.SUPABASE_URL}/rest/v1/scans", headers=_h(), timeout=15,
                      params={"select": "result", "id": f"eq.{scan_id}", "user_id": f"eq.{user_id}", "limit": "1"})
        r.raise_for_status()
        rows = r.json()
        return rows[0]["result"] if rows else None
    except Exception:
        log.exception("could not fetch scan")
        return None


def prune_scans(user_id: str, keep: int = config.HISTORY_LIMIT) -> None:
    """Keep only the newest ``keep`` scans of this user."""
    try:
        r = httpx.get(f"{config.SUPABASE_URL}/rest/v1/scans", headers=_h(), timeout=15, params={
            "select": "id", "user_id": f"eq.{user_id}", "order": "created_at.desc", "offset": str(keep), "limit": "200"})
        r.raise_for_status()
        ids = [row["id"] for row in r.json()]
        if ids:
            d = httpx.delete(f"{config.SUPABASE_URL}/rest/v1/scans", headers=_h(), timeout=15,
                             params={"id": f"in.({','.join(ids)})"})
            d.raise_for_status()
    except Exception:
        log.exception("could not prune old scans")


_USER_COLS = "id,phone,pw_hash,email"


def _one_user(params: Dict[str, str]) -> Optional[Dict[str, Any]]:
    url = f"{config.SUPABASE_URL}/rest/v1/users"
    r = httpx.get(url, headers=_h(), timeout=15, params={"select": _USER_COLS, "limit": "1", **params})
    if r.status_code == 400 and "email" in r.text and "email" not in params:
        # schema.sql not re-run yet (no email column): logins keep working, recovery email is just unavailable
        log.warning("users.email column missing: run supabase/schema.sql again to enable recovery emails")
        r = httpx.get(url, headers=_h(), timeout=15, params={"select": "id,phone,pw_hash", "limit": "1", **params})
    r.raise_for_status()
    rows = r.json()
    return rows[0] if rows else None


def get_user_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    return _one_user({"phone": f"eq.{phone}"})


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    return _one_user({"email": f"eq.{email}"})


def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    return _one_user({"id": f"eq.{user_id}"})


def create_user(phone: str, pw_hash: str, email: Optional[str] = None) -> Dict[str, Any]:
    row: Dict[str, Any] = {"phone": phone, "pw_hash": pw_hash}
    if email:
        row["email"] = email
    r = httpx.post(f"{config.SUPABASE_URL}/rest/v1/users", headers=_h({"Content-Type": "application/json",
                   "Prefer": "return=representation"}), timeout=15, json=row)
    r.raise_for_status()
    return r.json()[0]


def update_password(user_id: str, pw_hash: str) -> None:
    r = httpx.patch(f"{config.SUPABASE_URL}/rest/v1/users", headers=_h({"Content-Type": "application/json",
                    "Prefer": "return=minimal"}), timeout=15, params={"id": f"eq.{user_id}"}, json={"pw_hash": pw_hash})
    r.raise_for_status()


# ------------------------------------------------------------------ connection check
def check() -> Dict[str, Any]:
    """Tells the user exactly what is wrong with the Supabase set-up (used by /api/db-test). Never raises."""
    out: Dict[str, Any] = {"enabled": config.supabase_enabled(), "ok": False, "table": None, "bucket": None, "problem": None}
    if not out["enabled"]:
        out["problem"] = "SUPABASE_URL and SUPABASE_SERVICE_KEY are not both set in .env (restart the server after editing it)."
        return out
    url = config.SUPABASE_URL
    if not url.startswith("https://") or ".supabase." not in url or "/dashboard" in url or url.count("/") > 2:
        out["problem"] = ("SUPABASE_URL looks wrong. It must look like https://abcdxyz.supabase.co "
                          "(Project Settings > API > Project URL), with nothing after .co")
        return out
    try:
        with httpx.Client(timeout=15) as c:
            r = c.get(f"{url}/rest/v1/scans", headers=_h(), params={"select": "id", "limit": "1"})
            if r.status_code == 200:
                out["table"] = True
            elif r.status_code in (401, 403):
                out["table"] = False
                out["problem"] = ("Supabase refused the key. Use the 'service_role' secret key "
                                  "(Project Settings > API Keys), not the anon / publishable key, and no extra spaces or quotes.")
                return out
            elif r.status_code == 404 or "PGRST205" in r.text or "does not exist" in r.text:
                out["table"] = False
                out["problem"] = "The 'scans' table does not exist yet. Run supabase/schema.sql in the Supabase SQL editor."
            else:
                out["table"] = False
                out["problem"] = f"Supabase answered {r.status_code}: {r.text[:200]}"
            u = c.get(f"{url}/rest/v1/users", headers=_h(), params={"select": "id,email", "limit": "1"})
            if u.status_code != 200 and not out["problem"]:
                out["problem"] = ("The 'users' table or its 'email' column is missing. Run supabase/schema.sql again "
                                  "(it is safe to re-run) to enable accounts and recovery emails.")
            b = c.get(f"{url}/storage/v1/bucket/{config.SUPABASE_BUCKET}", headers=_h())
            out["bucket"] = b.status_code == 200
            if not out["bucket"] and not out["problem"]:
                out["problem"] = (f"The storage bucket '{config.SUPABASE_BUCKET}' does not exist. "
                                  "Run supabase/schema.sql (it creates it) or create a private bucket with that name.")
    except httpx.HTTPError as e:
        out["problem"] = f"Could not reach Supabase: {e}. Check the URL and your internet connection."
        return out
    out["ok"] = bool(out["table"] and out["bucket"])
    return out
