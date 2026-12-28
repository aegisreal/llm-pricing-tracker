"""Notification delivery channels.

All channels are optional: if the corresponding configuration is missing, the
channel silently no-ops (logging an info line). This keeps local development
and CI safe — nothing is sent inadvertently.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from ..config import get_settings

logger = logging.getLogger(__name__)


def send_webhook(url: str, payload: dict) -> bool:
    if not url:
        logger.info("webhook not configured; skipping")
        return False
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
        logger.info("webhook delivered to %s", url)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("webhook delivery failed: %s", exc)
        return False


def send_email(subject: str, body: str) -> bool:
    s = get_settings()
    if not (s.smtp_host and s.email_from and s.email_to):
        logger.info("email not configured; skipping")
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = s.email_from
        msg["To"] = s.email_to
        msg.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as server:
            if s.smtp_user or s.smtp_password:
                server.starttls()
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
        logger.info("email sent to %s", s.email_to)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("email delivery failed: %s", exc)
        return False


def send_github_issue(title: str, body: str) -> bool:
    s = get_settings()
    if not (s.github_token and s.github_repo):
        logger.info("github not configured; skipping")
        return False
    try:
        url = f"https://api.github.com/repos/{s.github_repo}/issues"
        headers = {"Authorization": f"Bearer {s.github_token}", "Accept": "application/vnd.github+json"}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=headers, json={"title": title, "body": body})
            resp.raise_for_status()
        logger.info("github issue created in %s", s.github_repo)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("github issue creation failed: %s", exc)
        return False
