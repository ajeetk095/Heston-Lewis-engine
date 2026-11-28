"""Contact-form validation and delivery (SMTP or HTTPS webhook).

Gmail (simplest) - Streamlit secrets or environment variables:
  GMAIL_ADDRESS               the Gmail account that sends the mail (also receives it unless CONTACT_TO_EMAIL is set)
  GMAIL_APP_PASSWORD          16-character Google App Password (spaces are ignored; NOT your normal password)
  CONTACT_TO_EMAIL            optional, deliver to a different inbox

Any other SMTP provider / webhook:
  CONTACT_TO_EMAIL            where messages are delivered
  SMTP_HOST, SMTP_PORT        e.g. smtp.gmail.com, 587 (465 = implicit SSL)
  SMTP_USERNAME, SMTP_PASSWORD  (Gmail: use an App Password)
  SMTP_FROM                   optional sender address (defaults to SMTP_USERNAME)
  CONTACT_WEBHOOK_URL         alternative to SMTP: JSON POST endpoint (e.g. a Formspree form URL)

The visitor's address is only ever used as Reply-To, never as From, and CR/LF are stripped from every header
field, so the form cannot be used for header injection or sender spoofing.
"""
from __future__ import annotations

import os
import re
import smtplib
import ssl
from email.message import EmailMessage

import requests

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
LIMITS = dict(name=80, email=120, subject=120, message=3000)


def _cfg(name):
    val = None
    try:
        import streamlit as st
        val = st.secrets.get(name)
    except Exception:
        pass
    val = val or os.environ.get(name)
    return str(val).strip() if val else None


def _smtp_settings():
    """(to, host, port, user, password) from explicit SMTP_* secrets, or Gmail defaults; None if incomplete."""
    gmail, gpw = _cfg("GMAIL_ADDRESS"), _cfg("GMAIL_APP_PASSWORD")
    if _cfg("SMTP_HOST") and _cfg("SMTP_USERNAME") and _cfg("SMTP_PASSWORD"):
        host, user, pw = _cfg("SMTP_HOST"), _cfg("SMTP_USERNAME"), _cfg("SMTP_PASSWORD")
        port = int(_cfg("SMTP_PORT") or 587)
        to = _cfg("CONTACT_TO_EMAIL")
    elif gmail and gpw:
        host, port, user, pw = "smtp.gmail.com", 587, gmail, gpw.replace(" ", "")   # Google displays app passwords with spaces
        to = _cfg("CONTACT_TO_EMAIL") or gmail
    else:
        return None
    return (to, host, port, user, pw) if to else None


def is_configured() -> bool:
    return bool(_cfg("CONTACT_WEBHOOK_URL") or _smtp_settings())


def _line(x: str) -> str:
    return re.sub(r"[\r\n\t]+", " ", x or "").strip()


def validate(name, email, subject, message):
    """Return (clean dict, error string or None)."""
    d = dict(name=_line(name), email=_line(email), subject=_line(subject), message=(message or "").strip())
    if not d["name"]:
        return d, "Please enter your name."
    if not EMAIL_RE.match(d["email"]):
        return d, "Please enter a valid email address."
    if not d["subject"]:
        return d, "Please enter a subject."
    if len(d["message"]) < 10:
        return d, "Please write a message of at least 10 characters."
    for k, lim in LIMITS.items():
        if len(d[k]) > lim:
            return d, f"{k.capitalize()} is too long (max {lim} characters)."
    return d, None


def send(d: dict) -> tuple[bool, str]:
    """Deliver a validated message.  Returns (ok, visitor-safe message); never leaks credentials."""
    hook = _cfg("CONTACT_WEBHOOK_URL")
    if hook:
        try:
            r = requests.post(hook, json=dict(name=d["name"], email=d["email"], subject=d["subject"], message=d["message"]),
                              headers={"Accept": "application/json"}, timeout=15)
            if r.status_code < 300:
                return True, "Thank you, your message has been sent."
            return False, f"The message service rejected the request (HTTP {r.status_code}). Please try again later."
        except requests.RequestException:
            return False, "Could not reach the message service. Please try again later."
    cfg = _smtp_settings()
    if not cfg:
        return False, "The contact form is not configured yet, so your message was not sent."
    to, host, port, user, pw = cfg
    msg = EmailMessage()
    msg["Subject"] = f"[Heston-Lewis Engine] {d['subject']}"
    msg["From"] = user if host == "smtp.gmail.com" else (_cfg("SMTP_FROM") or user)   # Gmail rewrites From to the account anyway
    msg["To"] = to
    msg["Reply-To"] = d["email"]
    msg.set_content(f"From: {d['name']} <{d['email']}>\nSubject: {d['subject']}\n\n{d['message']}\n")
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as s:
                s.login(user, pw); s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.starttls(context=ctx); s.login(user, pw); s.send_message(msg)
        return True, "Thank you, your message has been sent."
    except smtplib.SMTPAuthenticationError:
        return False, "The mail server rejected the site's login. The site owner needs to check the Gmail address and App Password."
    except (smtplib.SMTPException, OSError):
        return False, "Could not send the message right now. Please try again later."
