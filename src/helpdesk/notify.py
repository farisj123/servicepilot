"""Email (Brevo), WhatsApp/SMS, Telegram and Web Push notifications.

Copyright (c) 2026 Faris Ali Javed. MIT licence — see LICENSE.

No credentials are hardcoded. If SMTP/Twilio env vars are absent the
message is written to the in-app outbox (status ``logged``) instead of
being sent, so the demo works with zero configuration and nothing is
silently lost. Senders are injectable for tests.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import smtplib
import urllib.parse
import urllib.request
from email.message import EmailMessage

log = logging.getLogger("helpdesk.notify")



# --- free unlimited channels: Telegram Bot API + Web Push (VAPID) --------
def telegram_configured(env=os.environ) -> bool:
    return bool(env.get("TELEGRAM_BOT_TOKEN"))


def send_telegram(chat_id: str, body: str, env=os.environ) -> None:
    """Telegram Bot API sendMessage. Free, no per-message charge.
    Env: TELEGRAM_BOT_TOKEN (secret, host only, from @BotFather).
    The user must message the bot once, then link their numeric chat id
    in Profile; bots cannot message a user who never started them."""
    payload = {"chat_id": str(chat_id), "text": body}
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{env['TELEGRAM_BOT_TOKEN']}/sendMessage",
        data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode() or "{}")
    if not data.get("ok"):
        raise RuntimeError("Telegram API rejected the message")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def get_or_create_vapid(store, env=os.environ):
    """Return (public_key_b64url, private_key_pem) or (None, None).

    Env VAPID_PUBLIC_KEY + VAPID_PRIVATE_KEY win. Otherwise a key pair is
    generated once server-side and stored in the app_settings table of the
    (persistent) database, so subscriptions survive redeploys. The private
    key is never sent to browsers or logged."""
    pub, priv = env.get("VAPID_PUBLIC_KEY"), env.get("VAPID_PRIVATE_KEY")
    if pub and priv:
        return pub, priv
    try:
        from py_vapid import Vapid
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        return None, None
    if store is not None:
        pub = store.get_setting("vapid_public_key")
        priv = store.get_setting("vapid_private_key")
        if pub and priv:
            return pub, priv
    vapid = Vapid()
    vapid.generate_keys()
    raw = vapid.public_key.public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint)
    pub = _b64url(raw)
    priv = vapid.private_pem().decode()
    if store is not None:
        store.set_setting("vapid_public_key", pub)
        store.set_setting("vapid_private_key", priv)
    return pub, priv


def web_push_configured(store=None, env=os.environ) -> bool:
    pub, priv = get_or_create_vapid(store, env)
    return bool(pub and priv)


def send_web_push(subscription: dict, payload: dict, private_key: str,
                  env=os.environ) -> None:
    """Send one Web Push message (RFC 8030/8291/8292) via pywebpush.
    Raises WebPushException with .response.status_code 404/410 when the
    subscription is gone."""
    from pywebpush import webpush
    from py_vapid import Vapid
    # Accept PEM (DB-generated) or raw base64url private key (env).
    vapid_key = (Vapid.from_pem(private_key.encode())
                 if "BEGIN" in private_key
                 else Vapid.from_string(private_key))
    sub = {"endpoint": subscription["endpoint"],
           "keys": {"p256dh": subscription["p256dh"],
                    "auth": subscription["auth"]}}
    subject = env.get("VAPID_SUBJECT") or "https://it-pilot.onrender.com"
    webpush(subscription_info=sub, data=json.dumps(payload),
            vapid_private_key=vapid_key,
            vapid_claims={"sub": subject}, ttl=86400, timeout=15)


def free_channels_status(store=None, env=os.environ) -> dict:
    """Honest status of the free unlimited channels (no fake connected)."""
    def st(configured, note):
        return {"configured": bool(configured),
                "status": "configured" if configured else "not configured",
                "note": note}
    return {
        "web_push": st(web_push_configured(store, env),
                       "Free unlimited browser notifications to subscribed "
                       "devices (VAPID). Tap Enable notifications in Profile."),
        "telegram": st(telegram_configured(env),
                       "Free unlimited Telegram Bot API updates when "
                       "TELEGRAM_BOT_TOKEN is set and the user links a chat id."),
    }

def brevo_configured(env=os.environ) -> bool:
    return bool(env.get("BREVO_API_KEY"))


def send_brevo_email(to: str, subject: str, body: str, env=os.environ) -> None:
    """Brevo transactional API (automated sender, never a personal mailbox).

    Env: BREVO_API_KEY (secret, host only), BREVO_SENDER_EMAIL,
    BREVO_SENDER_NAME. The sender must be a verified Brevo sender.
    """
    payload = {
        "sender": {"name": env.get("BREVO_SENDER_NAME") or "IT Pilot",
                   "email": env.get("BREVO_SENDER_EMAIL") or "farisjaved31@gmail.com"},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": body,
    }
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode(), method="POST",
        headers={"api-key": env["BREVO_API_KEY"],
                 "Content-Type": "application/json",
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 (fixed host)
        resp.read()


def smtp_configured(env=os.environ) -> bool:
    return bool(env.get("SMTP_HOST") and env.get("SMTP_FROM"))


def whatsapp_configured(env=os.environ) -> bool:
    return bool(env.get("WHATSAPP_TOKEN") and env.get("WHATSAPP_PHONE_NUMBER_ID"))


def send_whatsapp(to: str, body: str, env=os.environ) -> None:
    """Meta WhatsApp Business Cloud API.

    Env: WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID (secrets, host only),
    optional WHATSAPP_TEMPLATE_NAME / WHATSAPP_TEMPLATE_LANG (default en_GB).
    Without a template a free-form text is sent (only works inside the
    24-hour customer service window); with a template, the message text is
    passed as the template's single body parameter. Note: WhatsApp is not
    unlimited - Meta includes 1,000 free service conversations/month, then
    utility/authentication template messages are charged per message.
    """
    destination = "".join(ch for ch in to if ch.isdigit())
    payload = {"messaging_product": "whatsapp", "recipient_type": "individual",
               "to": destination}
    template = env.get("WHATSAPP_TEMPLATE_NAME")
    if template:
        payload["type"] = "template"
        payload["template"] = {
            "name": template,
            "language": {"code": env.get("WHATSAPP_TEMPLATE_LANG") or "en_GB"},
            "components": [{"type": "body", "parameters": [
                {"type": "text", "text": body}]}]}
    else:
        payload["type"] = "text"
        payload["text"] = {"preview_url": False, "body": body}
    version = env.get("META_GRAPH_VERSION") or "v21.0"
    req = urllib.request.Request(
        f"https://graph.facebook.com/{version}/"
        f"{env['WHATSAPP_PHONE_NUMBER_ID']}/messages",
        data=json.dumps(payload).encode(), method="POST",
        headers={"Authorization": f"Bearer {env['WHATSAPP_TOKEN']}",
                 "Content-Type": "application/json",
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def meta_status(env=os.environ) -> dict:
    """Honest Meta integration status from env presence only (no fake checks)."""
    def st(configured, note):
        return {"configured": bool(configured),
                "status": "configured" if configured else "not configured",
                "note": note}
    return {
        "whatsapp_business_cloud_api": st(
            whatsapp_configured(env),
            "Phone ticket/recovery updates via WhatsApp when configured. "
            "Meta: 1,000 free service conversations/month, then utility/"
            "authentication templates are charged per message (UK ~1.59p) - "
            "not unlimited."),
        "meta_graph_api": st(bool(env.get("META_ACCESS_TOKEN")),
                             "Graph API access token for Meta app features."),
        "facebook_page": st(bool(env.get("META_PAGE_ID") and env.get("META_ACCESS_TOKEN")),
                            "Facebook Page integration (needs page id + token)."),
        "instagram": st(bool(env.get("INSTAGRAM_ACCOUNT_ID") and env.get("META_ACCESS_TOKEN")),
                        "Instagram integration (needs account id + token)."),
        "sms_works": st(sms_works_configured(env),
                        "Optional SMS fallback via The SMS Works."),
    }


def phone_channel(env=os.environ) -> str:
    return "whatsapp" if whatsapp_configured(env) else "sms"


def sms_works_configured(env=os.environ) -> bool:
    return bool(env.get("SMS_WORKS_API_KEY"))


def send_sms_works(to: str, body: str, env=os.environ) -> None:
    """The SMS Works API: POST /v1/message/send, JWT in Authorization header.

    Env: SMS_WORKS_API_KEY (JWT from account API Key tab, secret),
    SMS_WORKS_SENDER (default ITPilot, max 11 chars).
    Destination sent as digits only, e.g. 447777777777.
    """
    destination = "".join(ch for ch in to if ch.isdigit())
    payload = {"sender": (env.get("SMS_WORKS_SENDER") or "ITPilot")[:11],
               "destination": destination, "content": body}
    req = urllib.request.Request(
        "https://api.thesmsworks.co.uk/v1/message/send",
        data=json.dumps(payload).encode(), method="POST",
        headers={"Authorization": env["SMS_WORKS_API_KEY"],
                 "Content-Type": "application/json",
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def sms_configured(env=os.environ) -> bool:
    return (whatsapp_configured(env) or sms_works_configured(env)
            or twilio_configured(env))


def twilio_configured(env=os.environ) -> bool:
    return bool(env.get("TWILIO_ACCOUNT_SID") and env.get("TWILIO_AUTH_TOKEN")
                and env.get("TWILIO_FROM_NUMBER"))


def send_email(to: str, subject: str, body: str, env=os.environ) -> None:
    msg = EmailMessage()
    msg["From"] = env["SMTP_FROM"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    port = int(env.get("SMTP_PORT", "587"))
    with smtplib.SMTP(env["SMTP_HOST"], port, timeout=15) as smtp:
        if env.get("SMTP_USE_TLS", "1") != "0":
            smtp.starttls()
        if env.get("SMTP_USERNAME"):
            smtp.login(env["SMTP_USERNAME"], env.get("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


def send_sms(to: str, body: str, env=os.environ) -> None:
    """Twilio REST API via stdlib HTTPS (no SDK dependency)."""
    sid = env["TWILIO_ACCOUNT_SID"]
    data = urllib.parse.urlencode(
        {"To": to, "From": env["TWILIO_FROM_NUMBER"], "Body": body}).encode()
    req = urllib.request.Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        data=data, method="POST")
    import base64
    creds = base64.b64encode(f"{sid}:{env['TWILIO_AUTH_TOKEN']}".encode()).decode()
    req.add_header("Authorization", f"Basic {creds}")
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 (fixed host)
        resp.read()


class Notifier:
    """Dispatches to email + SMS, always recording an outbox row."""

    def __init__(self, store, email_sender=None, sms_sender=None, env=None,
                 brevo_sender=None, telegram_sender=None, push_sender=None):
        self.store = store
        self.env = os.environ if env is None else env
        self.email_sender = email_sender  # None -> real SMTP if configured
        self.sms_sender = sms_sender
        self.brevo_sender = brevo_sender  # injectable for tests
        self.telegram_sender = telegram_sender  # injectable for tests
        self.push_sender = push_sender  # injectable for tests

    def _dispatch_telegram(self, user, ticket_id, subject, body,
                           outbox_body=None) -> dict:
        chat_id = str(user.get("telegram_chat_id") or "")
        if self.telegram_sender is None and not telegram_configured(self.env):
            status = "logged"
            detail = ("Telegram not configured (TELEGRAM_BOT_TOKEN missing); "
                      "logged in app outbox")
        else:
            try:
                if self.telegram_sender is not None:
                    self.telegram_sender(chat_id, body)
                else:
                    send_telegram(chat_id, body, self.env)
                status, detail = "sent", "Sent via Telegram Bot API (free)"
            except Exception as exc:
                status = "failed"
                detail = f"Telegram delivery failed: {type(exc).__name__}"[:300]
        return self.store.add_notification(
            user["id"], ticket_id, "telegram", chat_id, subject,
            outbox_body if outbox_body is not None else body, status, detail)

    def _dispatch_push(self, user, ticket_id, subject, body,
                       outbox_body=None) -> dict:
        subs = self.store.list_push_subscriptions(user["id"])
        payload = {"title": subject, "body": body, "url": "/dashboard"}
        if not subs:
            status = "logged"
            detail = ("No subscribed devices yet; tap Enable notifications "
                      "in Profile")
        else:
            sent = failed = 0
            pub, priv = (None, None) if self.push_sender is not None else \
                get_or_create_vapid(self.store, self.env)
            for sub in subs:
                try:
                    if self.push_sender is not None:
                        self.push_sender(sub, payload)
                    elif not priv:
                        raise RuntimeError("VAPID keys unavailable")
                    else:
                        send_web_push(sub, payload, priv, self.env)
                    sent += 1
                except Exception as exc:
                    failed += 1
                    code = getattr(getattr(exc, "response", None),
                                   "status_code", None)
                    if code in (404, 410):
                        self.store.delete_push_endpoint(sub["endpoint"])
            if sent:
                status = "sent"
                detail = (f"Web Push sent to {sent} device(s) (free)"
                          + (f"; {failed} failed" if failed else ""))
            else:
                status = "failed"
                detail = f"Web Push failed on {failed} device(s)"
        return self.store.add_notification(
            user["id"], ticket_id, "web_push", "subscribed device(s)",
            subject, outbox_body if outbox_body is not None else body,
            status, detail)

    def send_test_push(self, user: dict) -> dict:
        return self._dispatch_push(
            user, None, "IT Pilot test notification",
            "Web Push is working. Ticket updates will arrive like this.")

    def send_password_reset(self, user: dict, code: str) -> dict:
        """Email a 6-digit recovery code via Brevo; record outbox status.

        The code itself is never written to the outbox/log. Without a
        BREVO_API_KEY the status is 'logged' with a clear detail.
        """
        subject = "IT Pilot password recovery code"
        body = (f"Hello {user['name']},\n\n"
                f"Your IT Pilot password recovery code is {code}.\n"
                "It expires in 30 minutes and can be used once.\n"
                "If you did not request this, ignore this email.\n\n"
                "— IT Pilot (Faris Ali Javed)")
        if self.brevo_sender is None and not brevo_configured(self.env):
            status = "logged"
            detail = "Brevo not configured (BREVO_API_KEY missing); code not emailed, logged in app outbox"
            log.info("password reset logged user=%s", user["id"])
        else:
            try:
                if self.brevo_sender is not None:
                    self.brevo_sender(user["email"], subject, body)
                else:
                    send_brevo_email(user["email"], subject, body, self.env)
                status, detail = "sent", "Sent via Brevo API"
            except Exception as exc:
                status = "failed"
                detail = f"Brevo delivery failed: {type(exc).__name__}"[:300]
                log.warning("password reset delivery failed user=%s", user["id"])
        row = self.store.add_notification(
            user["id"], None, "email", user["email"], subject,
            "Password recovery code requested. The code was sent to your "
            "registered email if delivery is configured; it is not stored here.",
            status, detail)
        result = {"status": status, "detail": detail, "notification_id": row["id"]}
        if user.get("phone"):
            sms_body = (f"IT Pilot recovery code: {code}. "
                        "Expires in 30 minutes. Do not share it.")
            if self.sms_sender is None and not sms_configured(self.env):
                sms_status = "logged"
                sms_detail = "SMS not configured; code not texted, logged in app outbox"
            else:
                try:
                    if self.sms_sender is not None:
                        self.sms_sender(user["phone"], sms_body)
                    elif whatsapp_configured(self.env):
                        send_whatsapp(user["phone"], sms_body, self.env)
                    elif sms_works_configured(self.env):
                        send_sms_works(user["phone"], sms_body, self.env)
                    else:
                        send_sms(user["phone"], sms_body, self.env)
                    sms_status = "sent"
                    sms_detail = ("Sent via WhatsApp Business Cloud API"
                                  if whatsapp_configured(self.env)
                                  else "Sent via The SMS Works API"
                                  if sms_works_configured(self.env) else "Sent via Twilio")
                except Exception as exc:
                    sms_status = "failed"
                    sms_detail = f"SMS delivery failed: {type(exc).__name__}"[:300]
            sms_row = self.store.add_notification(
                user["id"], None, phone_channel(self.env), user["phone"], subject,
                "Password recovery code requested. The code was texted to your "
                "registered phone if SMS delivery is configured; it is not stored here.",
                sms_status, sms_detail)
            result.update({"sms_status": sms_status, "sms_detail": sms_detail,
                           "whatsapp_status": sms_status if whatsapp_configured(self.env) else None,
                           "sms_notification_id": sms_row["id"]})
        safe = ("Password recovery code requested. The code was sent to your "
                "linked Telegram / subscribed devices if configured; "
                "it is not stored here.")
        if user.get("telegram_chat_id"):
            tg = self._dispatch_telegram(
                user, None, subject,
                f"IT Pilot recovery code: {code}. Expires in 30 minutes. "
                "Do not share it.", outbox_body=safe)
            result.update({"telegram_status": tg["status"],
                           "telegram_detail": tg["detail"]})
        if self.store.list_push_subscriptions(user["id"]):
            push = self._dispatch_push(
                user, None, subject,
                f"IT Pilot recovery code: {code}. Expires in 30 minutes.",
                outbox_body=safe)
            result.update({"push_status": push["status"],
                           "push_detail": push["detail"]})
        return result

    def notify_ticket(self, user: dict, ticket: dict, event: str) -> list[dict]:
        """event: 'created' or 'solved'."""
        subject = f"Ticket #{ticket['id']} {event} — {ticket['category']} ({ticket['priority']})"
        body = (
            f"Hello {user['name']},\n\n"
            f"Your IT helpdesk ticket #{ticket['id']} has been {event}.\n"
            f"Issue: {ticket['text']}\n"
            f"Category: {ticket['category']} · Priority: {ticket['priority']} · "
            f"Status: {ticket['status']}\n"
            f"Suggested solution: {ticket['suggested_resolution']}\n\n"
            "— AI IT Helpdesk Assistant (Faris Ali Javed)"
        )
        results = [self._dispatch(user, ticket, "email", user["email"], subject, body)]
        if user.get("phone"):
            sms_body = (f"IT Pilot: ticket #{ticket['id']} {event}. "
                        f"{ticket['category']}/{ticket['priority']}, status {ticket['status']}.")
            results.append(self._dispatch(user, ticket, phone_channel(self.env), user["phone"], subject, sms_body))
        short = (f"IT Pilot: ticket #{ticket['id']} {event}. "
                 f"{ticket['category']}/{ticket['priority']}, "
                 f"status {ticket['status']}.")
        if user.get("telegram_chat_id"):
            results.append(self._dispatch_telegram(
                user, ticket["id"] or None, subject, short))
        if ticket["id"] and self.store.list_push_subscriptions(user["id"]):
            results.append(self._dispatch_push(
                user, ticket["id"], subject, short))
        return results

    def _dispatch(self, user, ticket, channel, destination, subject, body) -> dict:
        sender = self.email_sender if channel == "email" else self.sms_sender  # sms/whatsapp
        configured = ((smtp_configured(self.env) or brevo_configured(self.env)
                       or self.brevo_sender is not None) if channel == "email"
                      else sms_configured(self.env))
        if sender is None and not configured:
            status, detail = "logged", f"{channel} not configured; shown in app outbox"
            log.info("notification logged channel=%s ticket=%s", channel, ticket["id"])
        else:
            try:
                if sender is not None:
                    sender(destination, subject, body) if channel == "email" \
                        else sender(destination, body)
                elif channel == "email" and self.brevo_sender is not None:
                    self.brevo_sender(destination, subject, body)
                elif channel == "email" and brevo_configured(self.env):
                    send_brevo_email(destination, subject, body, self.env)
                elif channel == "email":
                    send_email(destination, subject, body, self.env)
                elif channel == "whatsapp":
                    send_whatsapp(destination, body, self.env)
                elif sms_works_configured(self.env):
                    send_sms_works(destination, body, self.env)
                else:
                    send_sms(destination, body, self.env)
                status = "sent"
                detail = ("Sent via Brevo API" if channel == "email" and (brevo_configured(self.env) or self.brevo_sender is not None)
                          else "Sent via WhatsApp Business Cloud API" if channel == "whatsapp"
                          else "Sent via The SMS Works API" if channel == "sms" and sms_works_configured(self.env)
                          else "Sent via Twilio" if channel == "sms" else "")
            except Exception as exc:  # never fail the ticket because of notify
                status, detail = "failed", f"{type(exc).__name__}: {exc}"[:300]
                log.warning("notification failed channel=%s ticket=%s", channel, ticket["id"])
        return self.store.add_notification(
            user["id"], ticket["id"] or None, channel, destination, subject, body, status, detail)

    def retry_notification(self, row: dict) -> dict:
        """Re-dispatch an existing outbox row; update its status honestly.
        SMS without a provider stays 'logged' — never claimed sent."""
        channel, destination = row["channel"], row["destination"]
        subject, body = row["subject"], row["body"]
        if "recovery code" in subject.lower():
            return self.store.update_notification(row["id"], row["status"],
                "Recovery codes cannot be retried; request a new code.")
        if channel in ("telegram", "web_push"):
            user = self.store.get_user(row["user_id"]) or {"id": row["user_id"]}
            fresh = (self._dispatch_telegram(user, row["ticket_id"], subject, body)
                     if channel == "telegram" else
                     self._dispatch_push(user, row["ticket_id"], subject, body))
            return self.store.update_notification(row["id"], fresh["status"],
                                                  fresh["detail"])
        sender = self.email_sender if channel == "email" else self.sms_sender  # sms/whatsapp
        configured = ((smtp_configured(self.env) or brevo_configured(self.env)
                       or self.brevo_sender is not None) if channel == "email"
                      else sms_configured(self.env))
        if sender is None and not configured:
            return self.store.update_notification(row["id"], "logged",
                f"{channel} not configured; shown in app outbox")
        try:
            if sender is not None:
                sender(destination, subject, body) if channel == "email" else sender(destination, body)
            elif channel == "email" and self.brevo_sender is not None:
                self.brevo_sender(destination, subject, body)
            elif channel == "email" and brevo_configured(self.env):
                send_brevo_email(destination, subject, body, self.env)
            elif channel == "email":
                send_email(destination, subject, body, self.env)
            elif channel == "whatsapp":
                send_whatsapp(destination, body, self.env)
            elif sms_works_configured(self.env):
                send_sms_works(destination, body, self.env)
            else:
                send_sms(destination, body, self.env)
            return self.store.update_notification(row["id"], "sent",
                "Sent via Brevo API" if channel == "email" and (brevo_configured(self.env) or self.brevo_sender is not None)
                else "Sent via WhatsApp Business Cloud API" if channel == "whatsapp"
                else "Sent via The SMS Works API" if channel == "sms" and sms_works_configured(self.env)
                else "Sent via Twilio" if channel == "sms" else "")
        except Exception as exc:
            return self.store.update_notification(row["id"], "failed", f"{type(exc).__name__}: {exc}")

    def test_delivery(self, user: dict) -> list[dict]:
        fake = {"id": 0, "category": "Test", "priority": "Medium", "status": "open"}
        subject = "IT Pilot test update"
        body = (f"Hello {user['name']},\n\nThis is a test email from IT Pilot. "
                "Ticket updates will arrive like this.\n\n— IT Pilot (Faris Ali Javed)")
        results = [self._dispatch(user, fake, "email", user["email"], subject, body)]
        if user.get("phone"):
            results.append(self._dispatch(user, fake, phone_channel(self.env), user["phone"], subject,
                                         "IT Pilot test message. Ticket updates will arrive like this."))
        if user.get("telegram_chat_id"):
            results.append(self._dispatch_telegram(
                user, None, subject,
                "IT Pilot test message. Ticket updates will arrive like this."))
        results.append(self._dispatch_push(
            user, None, subject,
            "IT Pilot test notification. Ticket updates will arrive like this."))
        return results
