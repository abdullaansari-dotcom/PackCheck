"""Forgot-password flow: email a single-use reset link, then set a new password from it.

Kept free of FastAPI so it can be tested on its own; app/main.py turns the errors into HTTP answers."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import Callable, Dict, Optional
from urllib.parse import quote

from . import auth, config, db, mailer

log = logging.getLogger("packcheck.recovery")

SENT_MESSAGE = ("If an account with a recovery email matches, a reset link is on its way. "
                "Check your inbox (and spam) in a minute.")
COOLDOWN_S = 60  # at most one reset email per account per minute (stops inbox spamming)
_last_sent: Dict[str, float] = {}
_lock = threading.Lock()


class ResetError(Exception):
    """A problem the user should see (bad link, short password)."""


def _find_user(who: str) -> Optional[dict]:
    who = (who or "").strip()
    if "@" in who:
        try:
            email = auth.normalize_email(who)
        except ValueError:
            return None
        return db.get_user_by_email(email) if email else None
    phone = auth.normalize_phone(who)
    return db.get_user_by_phone(phone) if phone else None


def request_reset(who: str, base_url: str, now: Optional[float] = None,
                  send: Callable[[str, str, str, str], None] = None) -> str:
    """Emails a reset link when ``who`` (phone or email) matches an account that has a recovery email.

    Always returns the same message, so the form cannot be used to find out which numbers have accounts.
    Lookup or sending failures are logged, not shown."""
    send = send or mailer.send
    now = now or time.time()
    try:
        user = _find_user(who)
        if not user or not user.get("email"):
            return SENT_MESSAGE
        with _lock:
            if now - _last_sent.get(user["id"], 0) < COOLDOWN_S:
                return SENT_MESSAGE
            _last_sent[user["id"]] = now
        token = auth.make_reset_token(user["id"], user["pw_hash"], now)
        link = f"{(config.APP_URL or base_url).rstrip('/')}/?reset={quote(token)}"
        send(user["email"], *mailer.reset_email(link, auth.RESET_MINUTES))
    except Exception:
        log.exception("password reset email failed")
    return SENT_MESSAGE


def reset_password(token: str, password: str, now: Optional[float] = None) -> dict:
    """Checks the link, saves the new password and returns the user row (so the caller can log them in)."""
    if len(password or "") < 8:
        raise ResetError("Password must be at least 8 characters.")
    uid = auth.reset_token_user(token)
    try:
        uuid.UUID(uid or "")
    except ValueError:
        uid = None
    user = db.get_user_by_id(uid) if uid else None
    if not user or not auth.check_reset_token(token, user["pw_hash"], now):
        raise ResetError("This reset link has expired or was already used. Ask for a new one.")
    new_hash = auth.hash_password(password)
    db.update_password(user["id"], new_hash)
    with _lock:
        _last_sent.pop(user["id"], None)
    return {**user, "pw_hash": new_hash}
