"""Optional email/Telegram escalation configured entirely through environment variables."""
import logging
import smtplib
import threading
import http.client
import urllib.parse
from email.message import EmailMessage

from ..config import SMTP_FROM, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USERNAME, TELEGRAM_CHAT_ID, TELEGRAM_TOKEN


def _send(user, title: str, body: str) -> None:
    try:
        if SMTP_HOST and SMTP_FROM and "@" in user.username:
            msg = EmailMessage()
            msg["From"] = SMTP_FROM
            msg["To"] = user.username
            msg["Subject"] = f"KII Store: {title}"
            msg.set_content(body or title)
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=8) as smtp:
                smtp.starttls()
                if SMTP_USERNAME:
                    smtp.login(SMTP_USERNAME, SMTP_PASSWORD or "")
                smtp.send_message(msg)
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
    if not ((SMTP_HOST and SMTP_FROM) or (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID)):
        return
    threading.Thread(target=_send, args=(user, title, body), daemon=True).start()
