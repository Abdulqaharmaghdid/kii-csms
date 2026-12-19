"""Optional email/Telegram escalation configured entirely through environment variables."""
import http.client
import json
import logging
import smtplib
import ssl
import threading
import urllib.parse
import urllib.request
from email.message import EmailMessage

from ..config import (EMAIL_WEBHOOK_SECRET, EMAIL_WEBHOOK_URL, RESEND_API_KEY, RESEND_FROM,
                      SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USERNAME,
                      TELEGRAM_CHAT_ID, TELEGRAM_TOKEN)


def _post_json(url: str, payload: dict, headers: dict) -> None:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "KIIStore/3.0", **headers})
    with urllib.request.urlopen(req, timeout=10, context=ssl.create_default_context()) as resp:
        resp.read()


def send_email(to: str, subject: str, body: str) -> str:
    """Send one email synchronously and return the transport used.

    Railway containers cannot reach SMTP ports, so HTTPS transports are tried
    first; plain SMTP remains for deployments that allow it.
    """
    if RESEND_API_KEY:
        _post_json("https://api.resend.com/emails",
                   {"from": RESEND_FROM, "to": [to], "subject": subject, "text": body},
                   {"Authorization": f"Bearer {RESEND_API_KEY}"})
        return "resend"
    if EMAIL_WEBHOOK_URL:
        payload = {"to": to, "subject": subject, "body": body}
        if EMAIL_WEBHOOK_SECRET:
            payload["secret"] = EMAIL_WEBHOOK_SECRET
        _post_json(EMAIL_WEBHOOK_URL, payload, {})
        return "webhook"
    if SMTP_HOST and SMTP_FROM:
        msg = EmailMessage()
        msg["From"] = SMTP_FROM
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=8) as smtp:
            smtp.starttls()
            if SMTP_USERNAME:
                smtp.login(SMTP_USERNAME, SMTP_PASSWORD or "")
            smtp.send_message(msg)
        return "smtp"
    raise RuntimeError("No email transport is configured")


def email_configured() -> bool:
    return bool(RESEND_API_KEY or EMAIL_WEBHOOK_URL or (SMTP_HOST and SMTP_FROM))


def _send(user, title: str, body: str) -> None:
    try:
        if email_configured() and "@" in user.username:
            send_email(user.username, f"KII Store: {title}", body or title)
        if TELEGRAM_TOKEN and TELEGRAM_CHAT_ID:
            payload = urllib.parse.urlencode({
                "chat_id": TELEGRAM_CHAT_ID,
                "text": f"*{title}*" + chr(10) + body[:3400],
                "parse_mode": "Markdown",
            })
            conn = http.client.HTTPSConnection("api.telegram.org", timeout=8)
            try:
                conn.request("POST", f"/bot{TELEGRAM_TOKEN}/sendMessage", body=payload,
                             headers={"Content-Type": "application/x-www-form-urlencoded"})
                conn.getresponse().read(100)
            finally:
                conn.close()
    except Exception:
        logging.exception("Notification escalation failed for user %s", user.id)


def escalate_notification(user, title: str, body: str, kind: str) -> None:
    if not (email_configured() or (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID)):
        return
    threading.Thread(target=_send, args=(user, title, body), daemon=True).start()
