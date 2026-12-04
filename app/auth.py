"""Phone + password accounts (no SMS code yet). Passwords are PBKDF2-hashed; sessions are signed tokens.
An optional recovery email lets a user reset a forgotten password through an emailed link (see app/recovery.py).
To add real phone verification later, send an OTP before ``signup`` and only then create the user."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from typing import Optional

from . import config

TOKEN_DAYS = 30
_ITER = 200_000


def normalize_phone(raw: str) -> Optional[str]:
    """Indian mobile numbers: 10 digits starting 6-9, optional +91 / 91 / 0 in front. Returns '+91XXXXXXXXXX'."""
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    elif len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return "+91" + d if re.fullmatch(r"[6-9]\d{9}", d) else None


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITER).hex()
    return f"{salt}${h}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$", 1)
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITER).hex()
        return hmac.compare_digest(calc, h)
    except Exception:
        return False


def _secret() -> bytes:
    return (config.AUTH_SECRET or config.SUPABASE_SERVICE_KEY or "packcheck-dev-secret").encode()


def make_token(user_id: str, now: Optional[float] = None) -> str:
    exp = int((now or time.time()) + TOKEN_DAYS * 86400)
    body = f"{user_id}.{exp}"
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{body}.{sig}".encode()).decode()


def user_from_token(token: Optional[str], now: Optional[float] = None) -> Optional[str]:
    try:
        uid, exp, sig = base64.urlsafe_b64decode((token or "").encode()).decode().rsplit(".", 2)
        good = hmac.new(_secret(), f"{uid}.{exp}".encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(sig, good) and int(exp) > (now or time.time()):
            return uid
    except Exception:
        pass
    return None


# ------------------------------------------------------------------ recovery email + password reset
RESET_MINUTES = 30
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")


def normalize_email(raw: Optional[str]) -> Optional[str]:
    """Lower-cased email, or None when empty. Raises ValueError for something that is not an email."""
    e = (raw or "").strip().lower()
    if not e:
        return None
    if len(e) > 254 or not _EMAIL_RE.fullmatch(e):
        raise ValueError("That email address doesn't look right.")
    return e


def _reset_sig(user_id: str, exp: int, pw_hash: str) -> str:
    # The current password hash is part of the signature, so the link stops working once the password changes
    # (single use) without needing a table of issued tokens.
    msg = f"reset.{user_id}.{exp}.{pw_hash}".encode()
    return hmac.new(_secret(), msg, hashlib.sha256).hexdigest()


def make_reset_token(user_id: str, pw_hash: str, now: Optional[float] = None) -> str:
    exp = int((now or time.time()) + RESET_MINUTES * 60)
    return base64.urlsafe_b64encode(f"{user_id}.{exp}.{_reset_sig(user_id, exp, pw_hash)}".encode()).decode()


def reset_token_user(token: Optional[str]) -> Optional[str]:
    """User id inside a reset token, NOT yet verified (verify with ``check_reset_token``)."""
    try:
        return base64.urlsafe_b64decode((token or "").encode()).decode().rsplit(".", 2)[0] or None
    except Exception:
        return None


def check_reset_token(token: Optional[str], pw_hash: str, now: Optional[float] = None) -> bool:
    try:
        uid, exp, sig = base64.urlsafe_b64decode((token or "").encode()).decode().rsplit(".", 2)
        return hmac.compare_digest(sig, _reset_sig(uid, int(exp), pw_hash)) and int(exp) > (now or time.time())
    except Exception:
        return False
