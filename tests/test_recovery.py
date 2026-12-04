"""Recovery email + password reset (no network: the database and the mail sender are faked)."""
import sys
import types
from urllib.parse import unquote

import pytest

try:
    import httpx  # noqa: F401
    _STUB = False
except ImportError:  # these tests never touch the network; a stand-in lets them run without httpx installed
    sys.modules["httpx"] = types.SimpleNamespace(post=None, get=None, patch=None, delete=None, Client=None,
                                                 HTTPError=Exception)
    _STUB = True

from app import auth, config, db, mailer, recovery  # noqa: E402

if _STUB:  # don't let other test files mistake the stand-in for the real library
    del sys.modules["httpx"]

UID = "11111111-2222-3333-4444-555555555555"


def test_normalize_email():
    assert auth.normalize_email("  Ravi.K@Gmail.com ") == "ravi.k@gmail.com"
    assert auth.normalize_email("") is None and auth.normalize_email(None) is None
    for bad in ("ravi", "ravi@", "@gmail.com", "ravi@gmail", "a b@x.com"):
        with pytest.raises(ValueError):
            auth.normalize_email(bad)


def test_reset_token_expires_and_is_single_use():
    t = auth.make_reset_token(UID, "hash-1", now=1_000_000)
    assert auth.reset_token_user(t) == UID
    assert auth.check_reset_token(t, "hash-1", now=1_000_000 + 60)
    assert not auth.check_reset_token(t, "hash-1", now=1_000_000 + 31 * 60)   # expired after 30 min
    assert not auth.check_reset_token(t, "hash-2", now=1_000_000 + 60)        # password changed -> used up
    assert not auth.check_reset_token(t[:-4] + "AAAA", "hash-1", now=1_000_000 + 60)
    assert not auth.check_reset_token("junk", "hash-1") and auth.reset_token_user("%%%") is None


@pytest.fixture
def fake(monkeypatch):
    users = {UID: {"id": UID, "phone": "+919876543210", "pw_hash": auth.hash_password("old-password"),
                   "email": "ravi@example.com"}}
    sent = []
    monkeypatch.setattr(db, "get_user_by_phone", lambda p: next((u for u in users.values() if u["phone"] == p), None))
    monkeypatch.setattr(db, "get_user_by_email", lambda e: next((u for u in users.values() if u["email"] == e), None))
    monkeypatch.setattr(db, "get_user_by_id", lambda i: users.get(i))
    monkeypatch.setattr(db, "update_password", lambda i, h: users[i].update(pw_hash=h))
    monkeypatch.setattr(config, "APP_URL", "")
    recovery._last_sent.clear()

    def send(to, subject, text, html):
        sent.append({"to": to, "subject": subject, "text": text, "html": html})
    return users, sent, send


def _token_from(mail):
    link = next(w for w in mail["text"].split() if "?reset=" in w)
    return unquote(link.split("?reset=", 1)[1])


def test_reset_by_phone_end_to_end(fake):
    users, sent, send = fake
    msg = recovery.request_reset("98765 43210", "http://127.0.0.1:8000/", now=5_000, send=send)
    assert msg == recovery.SENT_MESSAGE and len(sent) == 1 and sent[0]["to"] == "ravi@example.com"
    assert "http://127.0.0.1:8000/?reset=" in sent[0]["text"]
    user = recovery.reset_password(_token_from(sent[0]), "new-password-1", now=5_060)
    assert user["id"] == UID and auth.verify_password("new-password-1", users[UID]["pw_hash"])
    with pytest.raises(recovery.ResetError, match="expired or was already used"):   # second use fails
        recovery.reset_password(_token_from(sent[0]), "another-pass", now=5_100)


def test_reset_by_email_uses_app_url(fake, monkeypatch):
    _, sent, send = fake
    monkeypatch.setattr(config, "APP_URL", "https://packcheck.example.com")
    recovery.request_reset("RAVI@example.com", "http://internal:8000/", now=5_000, send=send)
    assert "https://packcheck.example.com/?reset=" in sent[0]["text"]


def test_same_answer_for_unknown_or_no_email(fake):
    users, sent, send = fake
    assert recovery.request_reset("9123456789", "http://x/", send=send) == recovery.SENT_MESSAGE
    assert recovery.request_reset("nobody@example.com", "http://x/", send=send) == recovery.SENT_MESSAGE
    assert recovery.request_reset("not a thing", "http://x/", send=send) == recovery.SENT_MESSAGE
    users[UID]["email"] = None                                   # account without a recovery email
    assert recovery.request_reset("9876543210", "http://x/", send=send) == recovery.SENT_MESSAGE
    assert sent == []


def test_cooldown_and_send_failure_are_silent(fake):
    _, sent, send = fake
    recovery.request_reset("9876543210", "http://x/", now=1_000, send=send)
    recovery.request_reset("9876543210", "http://x/", now=1_030, send=send)   # within a minute: not resent
    recovery.request_reset("9876543210", "http://x/", now=1_100, send=send)
    assert len(sent) == 2

    def broken(*a):
        raise RuntimeError("provider down")
    assert recovery.request_reset("9876543210", "http://x/", now=9_000, send=broken) == recovery.SENT_MESSAGE


def test_reset_rejects_short_password_and_bad_tokens(fake):
    with pytest.raises(recovery.ResetError, match="8 characters"):
        recovery.reset_password("anything", "short")
    for bad in ("", "garbage", auth.make_reset_token("not-a-uuid", "h")):
        with pytest.raises(recovery.ResetError):
            recovery.reset_password(bad, "long-enough-pass")


def test_email_content_escapes_link():
    subject, text, html = mailer.reset_email('https://x.test/?reset=a"b<c', 30)
    assert "PackCheck" in subject and "30 minutes" in text
    assert 'a"b<c' not in html and "a&quot;b&lt;c" in html


def test_brevo_request(monkeypatch):
    calls = []

    class R:
        is_success, status_code, text = True, 201, ""
    monkeypatch.setattr(config, "BREVO_API_KEY", "xkeysib-test")
    monkeypatch.setattr(config, "MAIL_FROM", "team@example.com")
    monkeypatch.setattr(mailer.httpx, "post", lambda url, **kw: calls.append((url, kw)) or R())
    mailer.send("ravi@example.com", "S", "T", "<p>H</p>")
    url, kw = calls[0]
    assert url == mailer.BREVO_URL and kw["headers"]["api-key"] == "xkeysib-test"
    assert kw["json"]["sender"]["email"] == "team@example.com" and kw["json"]["to"] == [{"email": "ravi@example.com"}]


def test_mail_enabled_needs_sender_and_provider(monkeypatch):
    for k in ("BREVO_API_KEY", "SMTP_HOST", "MAIL_FROM"):
        monkeypatch.setattr(config, k, "")
    assert not config.mail_enabled()
    monkeypatch.setattr(config, "BREVO_API_KEY", "k")
    assert not config.mail_enabled()
    monkeypatch.setattr(config, "MAIL_FROM", "a@b.com")
    assert config.mail_enabled()
