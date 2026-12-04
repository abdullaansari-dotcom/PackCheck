"""Sends the password-reset email through Brevo's HTTP API, or through SMTP when no Brevo key is set."""
from __future__ import annotations

import html
import smtplib
import ssl
from email.message import EmailMessage

import httpx

from . import config

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def reset_email(link: str, minutes: int) -> tuple[str, str, str]:
    """(subject, plain text, html) of the reset email."""
    subject = "Reset your PackCheck password"
    text = (f"Someone asked to reset the password of your PackCheck account.\n\n"
            f"Open this link to choose a new password (it works once, for {minutes} minutes):\n{link}\n\n"
            f"If this wasn't you, ignore this email. Your password stays the same.")
    safe = html.escape(link, quote=True)
    body = (f'<div style="font-family:Arial,sans-serif;font-size:15px;color:#1B3A4B;max-width:480px">'
            f'<h2 style="margin:0 0 12px">Reset your PackCheck password</h2>'
            f'<p>Someone asked to reset the password of your PackCheck account.</p>'
            f'<p><a href="{safe}" style="display:inline-block;background:#1B3A4B;color:#F3EBDD;padding:10px 18px;'
            f'border-radius:999px;text-decoration:none">Choose a new password</a></p>'
            f'<p style="color:#5F6F76;font-size:13px">The link works once, for {minutes} minutes. If this wasn\'t you, '
            f'ignore this email. Your password stays the same.</p>'
            f'<p style="color:#5F6F76;font-size:12px;word-break:break-all">{safe}</p></div>')
    return subject, text, body


def send(to: str, subject: str, text: str, body_html: str) -> None:
    """Raises on failure (the caller logs it; the user is never told whether the account exists)."""
    if config.BREVO_API_KEY:
        r = httpx.post(BREVO_URL, timeout=20, headers={"api-key": config.BREVO_API_KEY, "accept": "application/json"},
                       json={"sender": {"name": config.MAIL_FROM_NAME, "email": config.MAIL_FROM},
                             "to": [{"email": to}], "subject": subject,
                             "textContent": text, "htmlContent": body_html})
        if not r.is_success:
            raise RuntimeError(f"Brevo answered {r.status_code}: {r.text[:300]}")
        return
    if not config.SMTP_HOST:
        raise RuntimeError("No email provider configured (set BREVO_API_KEY or SMTP_HOST in .env).")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, f"{config.MAIL_FROM_NAME} <{config.MAIL_FROM}>", to
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    ctx = ssl.create_default_context()
    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(config.SMTP_HOST, 465, context=ctx, timeout=20) as s:
            s.login(config.SMTP_USER, config.SMTP_PASSWORD)
            s.send_message(msg)
    else:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as s:
            s.starttls(context=ctx)
            if config.SMTP_USER:
                s.login(config.SMTP_USER, config.SMTP_PASSWORD)
            s.send_message(msg)
