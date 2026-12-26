"""Secure FastAPI web app: signup/login, roles, AI ticket triage, ticket
history, dashboard stats, audit log, email/SMS notifications.

Copyright (c) 2026 Faris Ali Javed. MIT licence — see LICENSE.
Run: PYTHONPATH=src uvicorn helpdesk.web:app --reload
Security: PBKDF2 hashing, HttpOnly SameSite session cookie (token stored
hashed), CSRF on every mutating request, rate limiting, validation,
security headers, no secrets in code (.env.example / docs/SECURITY.md).
"""
from __future__ import annotations
import base64, binascii, os, re, secrets, time
from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .auth import (DUMMY_HASH, new_token, normalise_email, normalise_phone,
                   tokens_match, validate_password, validate_signup,
                   verify_password)
from .assistant import answer as assistant_answer
from .classifier import classify_ticket
from .notify import (Notifier, free_channels_status, get_or_create_vapid,
                     meta_status, send_telegram, telegram_configured)
from .store import SESSION_HOURS, Store

STATIC = Path(__file__).parent / "static"
VERSION = "1.1.0"
SESSION_COOKIE, CSRF_COOKIE = "helpdesk_session", "helpdesk_csrf"

class RateLimiter:
    """Basic in-memory limiter; use a shared store in production."""
    def __init__(self, limit=10, window_seconds=900):
        self.limit, self.window = limit, window_seconds
        self._hits = defaultdict(deque)
    def allow(self, key):
        now = time.monotonic(); hits = self._hits[key]
        while hits and hits[0] <= now - self.window: hits.popleft()
        if len(hits) >= self.limit: return False
        hits.append(now); return True

class SignupRequest(BaseModel):
    name: str = Field(..., max_length=80)
    email: str = Field(..., max_length=254)
    phone: str = Field(default="", max_length=20)
    password: str = Field(..., max_length=128)
class LoginRequest(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=128)
class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., max_length=254)
class ResetPasswordRequest(BaseModel):
    email: str = Field(..., max_length=254)
    code: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., max_length=128)
class TicketRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=2000)
    confirm_duplicate: bool = False
class BatchRequest(BaseModel):
    tickets: list[str] = Field(..., min_length=1, max_length=50)
class StatusRequest(BaseModel):
    status: str = Field(..., pattern="^(open|solved)$")
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=2000)
    create_ticket: bool = False
class RoleRequest(BaseModel):
    role: str = Field(..., pattern="^(user|agent|admin)$")
class ReviewRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    text: str = Field(..., min_length=2, max_length=1000)
class PushSubscriptionRequest(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2000)
    keys: dict = Field(...)
class PushUnsubscribeRequest(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2000)
class TelegramRequest(BaseModel):
    chat_id: str = Field(default="", max_length=30)
class AttachmentRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    content_type: str = Field(default="application/octet-stream", max_length=100)
    data_base64: str = Field(..., max_length=3_000_000)

_STOP = {"the","a","an","is","are","my","i","to","and","or","of","in","on","for","it","not","no","can","cannot","will","with","this","that","me","please"}
def _tokens(text):
    import re
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) > 1}
def _similar(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb: return 0.0
    return len(ta & tb) / len(ta | tb)

def create_app(db_path=None, email_sender=None, sms_sender=None, env=None,
               brevo_sender=None):
    env = os.environ if env is None else env
    # Production: DATABASE_URL (Postgres) so all data persists across
    # redeploys. Local/tests: SQLite file (or explicit db_path).
    if db_path:
        store = Store(db_path)
    elif env.get("DATABASE_URL"):
        store = Store(database_url=env["DATABASE_URL"])
    else:
        store = Store(env.get("HELPDESK_DB", "data/helpdesk.db"))
    notifier = Notifier(store, email_sender=email_sender, sms_sender=sms_sender,
                        env=env, brevo_sender=brevo_sender)
    secure = env.get("HELPDESK_SECURE_COOKIES", "0") == "1"
    admin_emails = {e.strip().lower() for e in env.get("HELPDESK_ADMIN_EMAILS", "").split(",") if e.strip()}
    limiter = RateLimiter(int(env.get("HELPDESK_RATE_LIMIT", "10")),
                          int(env.get("HELPDESK_RATE_WINDOW", "900")))
    app = FastAPI(title="IT Pilot — IT Helpdesk", version=VERSION,
        description="IT Pilot: secure, explainable IT ticket triage with human oversight, by Faris Ali Javed.")
    app.state.store = store

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "same-origin"
        r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; "
            "style-src 'self'; img-src 'self' data:; "
            "media-src 'self'; connect-src 'self' https://api.open-meteo.com https://geocoding-api.open-meteo.com; "
            "worker-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"): r.headers["Cache-Control"] = "no-store"
        return r

    def require_csrf(request, session=None):
        presented, cookie = request.headers.get("x-csrf-token"), request.cookies.get(CSRF_COOKIE)
        if not presented or not cookie or presented != cookie:
            raise HTTPException(403, "CSRF token missing or invalid.")
        if session is not None and not tokens_match(presented, session["csrf_hash"]):
            raise HTTPException(403, "CSRF token missing or invalid.")
    def require_user(request):
        found = store.session_user(request.cookies.get(SESSION_COOKIE))
        if not found: raise HTTPException(401, "Please log in.")
        return found
    def key(request, email):
        return f"{request.client.host if request.client else 'unknown'}:{normalise_email(email)}"
    def start_session(response, user):
        token, csrf = store.create_session(user["id"])
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_HOURS*3600,
                            httponly=True, samesite="lax", secure=secure, path="/")
        response.set_cookie(CSRF_COOKIE, csrf, max_age=SESSION_HOURS*3600,
                            httponly=False, samesite="lax", secure=secure, path="/")
        return {"user": {k: user.get(k, "") for k in ("id","name","email","phone","telegram_chat_id","role")}}

    @app.get("/api/health", tags=["system"])
    def health(): return {"status": "ok", "service": "ai-it-helpdesk",
        "version": VERSION, "database": store.backend,
        "persistent": store.persistent}
    @app.get("/", include_in_schema=False)
    @app.get("/login", include_in_schema=False)
    @app.get("/signup", include_in_schema=False)
    @app.get("/dashboard", include_in_schema=False)
    @app.get("/forgot-password", include_in_schema=False)
    def index(): return FileResponse(STATIC / "index.html")

    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        return FileResponse(STATIC / "sw.js",
                            media_type="application/javascript",
                            headers={"Service-Worker-Allowed": "/",
                                     "Cache-Control": "no-cache"})
    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        return FileResponse(STATIC / "manifest.webmanifest",
                            media_type="application/manifest+json")

    _demo_cache = {}
    def _demo_bytes():
        if "data" not in _demo_cache:
            parts = sorted(STATIC.glob("it-pilot-demo.part*.txt"))
            if parts:
                b64 = "".join(f.read_text() for f in parts)
                _demo_cache["data"] = base64.b64decode(re.sub(r"\s", "", b64))
            else:
                _demo_cache["data"] = (STATIC / "it-pilot-demo.mp4").read_bytes()
        return _demo_cache["data"]

    @app.api_route("/demo-video.mp4", methods=["GET", "HEAD"], include_in_schema=False)
    def demo_video(request: Request):
        """Serve the demo as a real MP4 (iPhone Safari needs Range + MIME,
        blob URLs are blocked by CSP and lose the tap gesture)."""
        data = _demo_bytes(); total = len(data)
        headers = {"Accept-Ranges": "bytes",
                   "Cache-Control": "public, max-age=86400"}
        if request.method == "HEAD":
            headers["Content-Length"] = str(total)
            return Response(status_code=200, media_type="video/mp4", headers=headers)
        rng = request.headers.get("range", "")
        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else total - 1
            else:  # suffix range
                start = max(0, total - int(m.group(2))); end = total - 1
            if start > end or start >= total:
                return Response(status_code=416, headers={
                    "Content-Range": f"bytes */{total}"})
            end = min(end, total - 1)
            headers["Content-Range"] = f"bytes {start}-{end}/{total}"
            return Response(content=data[start:end + 1], status_code=206,
                            media_type="video/mp4", headers=headers)
        return Response(content=data, media_type="video/mp4", headers=headers)

    @app.get("/api/meta-status", tags=["system"])
    def meta_api_status():
        """Meta APIs integration status (env presence only, never fake)."""
        return {"meta_apis": meta_status(env),
                "free_channels": free_channels_status(store, env)}

    @app.get("/api/queue", tags=["system"])
    def queue():
        return store.queue_status()

    @app.post("/api/auth/check-email", tags=["auth"])
    def check_email(req: ForgotPasswordRequest, request: Request):
        require_csrf(request)
        signed_in = store.session_user(request.cookies.get(SESSION_COOKIE))
        if signed_in and normalise_email(req.email) == signed_in[0]["email"]:
            return {"registered": True, "already_signed_in": True,
                    "message": f"Already signed in as {signed_in[0]['email']}."}
        if not limiter.allow("checkemail:" + key(request, req.email)):
            raise HTTPException(429, "Too many attempts. Try again later.")
        registered = store.user_by_email(req.email) is not None
        return {"registered": registered, "already_signed_in": False,
                "message": ("Already registered — please sign in, or use "
                            "forgot password." if registered else
                            "This email is not registered yet.")}

    @app.get("/api/auth/csrf", tags=["auth"])
    def csrf_token(response: Response):
        token = new_token()
        response.set_cookie(CSRF_COOKIE, token, max_age=3600, httponly=False,
                            samesite="lax", secure=secure, path="/")
        return {"csrf_token": token}

    @app.post("/api/auth/signup", status_code=201, tags=["auth"])
    def signup(req: SignupRequest, request: Request, response: Response):
        require_csrf(request)
        signed_in = store.session_user(request.cookies.get(SESSION_COOKIE))
        if signed_in:
            raise HTTPException(409, "Already signed in as "
                f"{signed_in[0]['email']}. You are already registered — "
                "use the dashboard, or log out to create another account.")
        if not limiter.allow("signup:" + key(request, req.email)):
            raise HTTPException(429, "Too many attempts. Try again later.")
        errors = validate_signup(req.name, req.email, req.password, req.phone)
        if errors: raise HTTPException(422, "; ".join(errors))
        user = store.create_user(req.name, req.email, normalise_phone(req.phone), req.password)
        if user is None: raise HTTPException(409, "Already registered — "
            "an account with this email already exists. Please sign in, "
            "or use forgot password.")
        if normalise_email(req.email) in admin_emails:
            store.set_role(user["id"], "admin"); user = store.get_user(user["id"])
        store.audit(user["id"], "signup", user["email"])
        return start_session(response, user)

    @app.post("/api/auth/login", tags=["auth"])
    def login(req: LoginRequest, request: Request, response: Response):
        require_csrf(request)
        signed_in = store.session_user(request.cookies.get(SESSION_COOKIE))
        if signed_in and normalise_email(req.email) == signed_in[0]["email"]:
            return {"user": {k: signed_in[0].get(k, "") for k in
                    ("id", "name", "email", "phone", "telegram_chat_id", "role")},
                    "already_signed_in": True,
                    "message": f"Already signed in as {signed_in[0]['email']}."}
        if not limiter.allow("login:" + key(request, req.email)):
            raise HTTPException(429, "Too many attempts. Try again later.")
        user = store.user_by_email(req.email)
        ok = verify_password(req.password, user["password_hash"] if user else DUMMY_HASH)
        if not user or not ok:
            store.audit(user["id"] if user else None, "login_failed", normalise_email(req.email))
            raise HTTPException(401, "Invalid email or password.")
        store.delete_session(request.cookies.get(SESSION_COOKIE))
        if normalise_email(req.email) in admin_emails and user.get("role") != "admin":
            store.set_role(user["id"], "admin"); user = store.get_user(user["id"])
        store.audit(user["id"], "login", user["email"])
        return start_session(response, user)

    @app.post("/api/auth/forgot-password", tags=["auth"])
    def forgot_password(req: ForgotPasswordRequest, request: Request):
        require_csrf(request)
        if not limiter.allow("forgot:" + key(request, req.email)):
            raise HTTPException(429, "Too many attempts. Try again later.")
        generic = ("If an account exists for this email, a 6-digit recovery "
                   "code has been sent to the registered email. It expires "
                   "in 30 minutes.")
        user = store.user_by_email(req.email)
        if not user:
            return {"status": "ok", "message": generic, "delivery": "queued"}
        code = f"{secrets.randbelow(1_000_000):06d}"
        store.create_password_reset(user["id"], code, minutes=30)
        delivery = notifier.send_password_reset(user, code)
        store.audit(user["id"], "password_reset_requested", delivery["status"])
        return {"status": "ok", "message": generic,
                "delivery": delivery["status"], "detail": delivery["detail"],
                "sms_delivery": delivery.get("sms_status"),
                "sms_detail": delivery.get("sms_detail"),
                "whatsapp_delivery": delivery.get("whatsapp_status"),
                "telegram_delivery": delivery.get("telegram_status"),
                "push_delivery": delivery.get("push_status")}

    @app.post("/api/auth/reset-password", tags=["auth"])
    def reset_password(req: ResetPasswordRequest, request: Request):
        require_csrf(request)
        if not limiter.allow("reset:" + key(request, req.email)):
            raise HTTPException(429, "Too many attempts. Try again later.")
        errors = validate_password(req.new_password)
        if errors: raise HTTPException(422, "; ".join(errors))
        invalid = HTTPException(400, "Code is invalid or expired. Request a new code.")
        user = store.user_by_email(req.email)
        if not user: raise invalid
        reset = store.latest_password_reset(user["id"])
        if not reset: raise invalid
        if datetime.fromisoformat(reset["expires_at"]) <= datetime.now(timezone.utc):
            raise invalid
        if reset["attempts"] >= 5: raise invalid
        if not verify_password(req.code, reset["code_hash"]):
            store.record_reset_attempt(reset["id"])
            store.audit(user["id"], "password_reset_failed", "wrong code")
            raise invalid
        store.complete_password_reset(reset["id"], user["id"], req.new_password)
        store.audit(user["id"], "password_reset_completed", "")
        return {"status": "ok",
                "message": "Password updated. Please sign in with your new password."}

    @app.post("/api/auth/logout", tags=["auth"])
    def logout(request: Request, response: Response):
        user, session = require_user(request); require_csrf(request, session)
        store.delete_session(request.cookies.get(SESSION_COOKIE))
        store.audit(user["id"], "logout", "")
        response.delete_cookie(SESSION_COOKIE, path="/")
        response.delete_cookie(CSRF_COOKIE, path="/")
        return {"status": "logged_out"}

    @app.get("/api/auth/me", tags=["auth"])
    def me(request: Request, response: Response):
        user, session = require_user(request)
        # Sliding remember-me: renew the 30-day session when it is over a
        # day old, so returning users stay signed in and never need to
        # register again. Account itself is permanent in Postgres.
        try:
            created = datetime.fromisoformat(session["created_at"])
            if datetime.now(timezone.utc) - created > timedelta(days=1):
                store.delete_session(request.cookies.get(SESSION_COOKIE))
                return start_session(response, user)
        except Exception:
            pass
        return {"user": user}

    @app.patch("/api/admin/users/{user_id}/role", tags=["admin"])
    def set_role(user_id: int, req: RoleRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        if user.get("role") != "admin": raise HTTPException(403, "Admin only.")
        if not store.get_user(user_id): raise HTTPException(404, "User not found.")
        store.set_role(user_id, req.role)
        store.audit(user["id"], "role_change", f"user {user_id} -> {req.role}")
        return {"user": store.get_user(user_id)}

    @app.get("/api/admin/audit", tags=["admin"])
    def audit_log(request: Request):
        user, _ = require_user(request)
        if user.get("role") != "admin": raise HTTPException(403, "Admin only.")
        return {"audit": store.list_audit()}

    @app.get("/api/users", tags=["users"])
    def users(request: Request):
        user, _ = require_user(request)
        staff = user.get("role") in ("agent", "admin")
        return {"total": store.count_users(),
                "users": store.list_users() if staff else []}

    @app.get("/api/stats", tags=["tickets"])
    def stats(request: Request):
        user, _ = require_user(request); return store.stats(user)

    @app.post("/api/tickets", status_code=201, tags=["tickets"])
    def create_ticket(req: TicketRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        text = " ".join(req.text.split())
        if len(text) < 3: raise HTTPException(422, "Describe the issue in a few words.")
        if not req.confirm_duplicate:
            dupes = [t for t in store.search_tickets(user, "", "open", "")
                     if t["user_id"] == user["id"] and _similar(text, t["text"]) >= 0.5]
            if dupes:
                raise HTTPException(409, detail={
                    "message": "You already have a similar open ticket. "
                               "Please check it first, or confirm this is a different issue.",
                    "duplicate_tickets": [{"id": t["id"], "text": t["text"],
                        "status": t["status"], "category": t["category"],
                        "priority": t["priority"], "created_at": t["created_at"]}
                        for t in dupes[:3]]})
        try: result = classify_ticket(text).to_dict()
        except ValueError as exc: raise HTTPException(422, str(exc)) from exc
        ticket = store.create_ticket(user["id"], text, result)
        store.audit(user["id"], "ticket_created", f"ticket {ticket['id']} {ticket['category']}")
        return {"ticket": ticket, "notifications": notifier.notify_ticket(user, ticket, "created")}

    @app.get("/api/tickets", tags=["tickets"])
    def list_tickets(request: Request, q: str = "", status: str = "", category: str = ""):
        user, _ = require_user(request)
        return {"tickets": store.search_tickets(user, q[:100], status, category[:50])}

    @app.get("/api/tickets/{ticket_id}", tags=["tickets"])
    def get_ticket(ticket_id: int, request: Request):
        user, _ = require_user(request)
        ticket = (store.get_ticket_any(ticket_id) if user.get("role") in ("agent","admin")
                  else store.get_ticket(user["id"], ticket_id))
        if not ticket: raise HTTPException(404, "Ticket not found.")
        return {"ticket": ticket}

    @app.patch("/api/tickets/{ticket_id}", tags=["tickets"])
    def update_ticket(ticket_id: int, req: StatusRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        staff = user.get("role") in ("agent", "admin")
        before = store.get_ticket_any(ticket_id) if staff else store.get_ticket(user["id"], ticket_id)
        if not before: raise HTTPException(404, "Ticket not found.")
        if req.status == "solved" and not staff:
            raise HTTPException(403, "Only an admin or agent can solve tickets. "
                                     "You can reopen a solved ticket if the issue returns.")
        ticket = (store.set_status_any(ticket_id, req.status) if staff
                  else store.set_ticket_status(user["id"], ticket_id, req.status))
        store.audit(user["id"], "ticket_status", f"ticket {ticket_id} -> {req.status}")
        notifications = []
        if before["status"] != req.status:
            owner = store.get_user(ticket["user_id"]) or user
            event = "solved" if req.status == "solved" else "reopened"
            notifications = notifier.notify_ticket(owner, ticket, event)
        return {"ticket": ticket, "notifications": notifications}

    @app.get("/api/reviews", tags=["reviews"])
    def reviews(request: Request):
        require_user(request); return {"reviews": store.list_reviews()}

    @app.post("/api/reviews", status_code=201, tags=["reviews"])
    def create_review(req: ReviewRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        review = store.add_review(user["id"], req.rating, " ".join(req.text.split()))
        store.audit(user["id"], "review_created", f"rating {req.rating}")
        return {"review": review}

    @app.get("/api/tickets/{ticket_id}/attachments", tags=["tickets"])
    def list_attachments(ticket_id: int, request: Request):
        user, _ = require_user(request)
        ticket = (store.get_ticket_any(ticket_id) if user.get("role") in ("agent", "admin")
                  else store.get_ticket(user["id"], ticket_id))
        if not ticket: raise HTTPException(404, "Ticket not found.")
        return {"attachments": store.list_attachments(ticket_id)}

    @app.post("/api/tickets/{ticket_id}/attachments", status_code=201, tags=["tickets"])
    def add_attachment(ticket_id: int, req: AttachmentRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        ticket = (store.get_ticket_any(ticket_id) if user.get("role") in ("agent", "admin")
                  else store.get_ticket(user["id"], ticket_id))
        if not ticket: raise HTTPException(404, "Ticket not found.")
        allowed = ("image/png", "image/jpeg", "image/gif", "image/webp",
                   "application/pdf", "video/mp4", "text/plain")
        if req.content_type not in allowed:
            raise HTTPException(422, "Only images, PDF, MP4 video or text files can be attached.")
        try: data = base64.b64decode(req.data_base64, validate=True)
        except (binascii.Error, ValueError): raise HTTPException(422, "Invalid file data.")
        if not data or len(data) > 2_000_000:
            raise HTTPException(422, "File must be between 1 byte and 2 MB.")
        attachment = store.add_attachment(ticket_id, user["id"],
            req.filename.replace("/", "_").replace("\\", "_"), req.content_type, data)
        store.audit(user["id"], "attachment_added", f"ticket {ticket_id} {attachment['filename']}")
        return {"attachment": attachment}

    @app.get("/api/attachments/{attachment_id}", tags=["tickets"])
    def download_attachment(attachment_id: int, request: Request):
        from fastapi.responses import Response as RawResponse
        user, _ = require_user(request)
        att = store.get_attachment(attachment_id)
        if not att: raise HTTPException(404, "Attachment not found.")
        ticket = (store.get_ticket_any(att["ticket_id"]) if user.get("role") in ("agent", "admin")
                  else store.get_ticket(user["id"], att["ticket_id"]))
        if not ticket: raise HTTPException(404, "Attachment not found.")
        return RawResponse(content=att["data"], media_type=att["content_type"],
            headers={"Content-Disposition": f'attachment; filename="{att["filename"]}"',
                     "X-Content-Type-Options": "nosniff"})

    @app.post("/api/assistant/chat", tags=["assistant"])
    def assistant_chat(req: ChatRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        store.add_chat_message(user["id"], "user", req.message)
        result = assistant_answer(req.message)
        store.add_chat_message(user["id"], "assistant", result["reply"])
        ticket, notifications = None, []
        if req.create_ticket and result["classification"] and not result["refused"]:
            text = " ".join(req.message.split())
            ticket = store.create_ticket(user["id"], text, result["classification"])
            store.audit(user["id"], "ticket_created_via_chat", f"ticket {ticket['id']}")
            notifications = notifier.notify_ticket(user, ticket, "created")
        return {**result, "ticket": ticket, "notifications": notifications}

    @app.post("/api/assistant/public-chat", tags=["assistant"])
    def assistant_public_chat(req: ChatRequest, request: Request):
        require_csrf(request)
        if not limiter.allow("publicchat:" + (request.client.host if request.client else "unknown")):
            raise HTTPException(429, "Too many attempts. Try again later.")
        return assistant_answer(req.message)

    @app.get("/api/assistant/history", tags=["assistant"])
    def assistant_history(request: Request):
        user, _ = require_user(request)
        return {"messages": store.list_chat_messages(user["id"])}

    @app.post("/api/notifications/{notification_id}/retry", tags=["tickets"])
    def retry_notification(notification_id: int, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        row = store.get_notification(notification_id)
        if not row or (row["user_id"] != user["id"] and user.get("role") not in ("agent","admin")):
            raise HTTPException(404, "Update not found.")
        updated = notifier.retry_notification(row)
        store.audit(user["id"], "notification_retry", f"{notification_id} -> {updated['status']}")
        return {"notification": updated}

    @app.post("/api/notifications/test", tags=["tickets"])
    def test_delivery(request: Request):
        user, session = require_user(request); require_csrf(request, session)
        results = notifier.test_delivery(user)
        store.audit(user["id"], "test_delivery", ",".join(r["status"] for r in results))
        return {"notifications": results}

    @app.get("/api/notifications", tags=["tickets"])
    def notifications(request: Request):
        user, _ = require_user(request)
        return {"notifications": store.list_notifications(user["id"])}

    @app.get("/api/push/status", tags=["notifications"])
    def push_status(request: Request):
        user, _ = require_user(request)
        pub, priv = get_or_create_vapid(store, env)
        return {"web_push": {"configured": bool(pub and priv),
                             "public_key": pub,
                             "subscribed_devices":
                                 len(store.list_push_subscriptions(user["id"])),
                             "note": "Free unlimited browser notifications."},
                "telegram": {"configured": telegram_configured(env),
                             "linked": bool(user.get("telegram_chat_id")),
                             "chat_id": user.get("telegram_chat_id") or "",
                             "note": "Free unlimited Telegram updates when "
                                     "the bot token is set."}}

    @app.post("/api/push/subscribe", status_code=201, tags=["notifications"])
    def push_subscribe(req: PushSubscriptionRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        p256dh = str(req.keys.get("p256dh") or "")
        auth = str(req.keys.get("auth") or "")
        if not req.endpoint.startswith("https://"):
            raise HTTPException(422, "Push endpoint must be https.")
        if not (20 <= len(p256dh) <= 200 and 8 <= len(auth) <= 100):
            raise HTTPException(422, "Invalid push subscription keys.")
        subs = store.add_push_subscription(user["id"], req.endpoint,
                                           p256dh, auth)
        store.audit(user["id"], "push_subscribed", f"devices {len(subs)}")
        return {"subscribed_devices": len(subs),
                "message": "Notifications enabled on this device."}

    @app.post("/api/push/unsubscribe", tags=["notifications"])
    def push_unsubscribe(req: PushUnsubscribeRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        removed = store.delete_push_subscription(user["id"], req.endpoint)
        store.audit(user["id"], "push_unsubscribed", f"removed {removed}")
        return {"removed": removed,
                "subscribed_devices":
                    len(store.list_push_subscriptions(user["id"]))}

    @app.post("/api/push/test", tags=["notifications"])
    def push_test(request: Request):
        user, session = require_user(request); require_csrf(request, session)
        result = notifier.send_test_push(user)
        store.audit(user["id"], "push_test", result["status"])
        return {"notification": result}

    @app.put("/api/profile/telegram", tags=["notifications"])
    def link_telegram(req: TelegramRequest, request: Request):
        user, session = require_user(request); require_csrf(request, session)
        chat_id = req.chat_id.strip()
        if chat_id and not re.fullmatch(r"-?\d{5,20}", chat_id):
            raise HTTPException(422, "Enter your numeric Telegram chat ID, "
                                     "or leave blank to unlink.")
        updated = store.set_telegram_chat_id(user["id"], chat_id)
        store.audit(user["id"], "telegram_link",
                    "linked" if chat_id else "unlinked")
        detail = ("Telegram unlinked." if not chat_id else
                  "Chat ID saved. Telegram bot is not configured on this "
                  "server yet (TELEGRAM_BOT_TOKEN missing).")
        if chat_id and telegram_configured(env):
            try:
                send_telegram(chat_id, "IT Pilot linked. Ticket and "
                              "recovery updates will arrive here (free).", env)
                detail = "Telegram linked — confirmation message sent."
            except Exception:
                detail = ("Chat ID saved, but the confirmation message "
                          "failed. Message the bot once (/start), then "
                          "save again.")
        return {"user": {k: updated.get(k, "") for k in
                ("id", "name", "email", "phone", "telegram_chat_id", "role")},
                "telegram_configured": telegram_configured(env),
                "detail": detail}

    @app.post("/api/classify", tags=["triage"])
    def classify(req: TicketRequest, request: Request):
        _, session = require_user(request); require_csrf(request, session)
        try: return classify_ticket(req.text).to_dict()
        except ValueError as exc: raise HTTPException(422, str(exc)) from exc

    @app.post("/api/classify/batch", tags=["triage"])
    def classify_batch(req: BatchRequest, request: Request):
        _, session = require_user(request); require_csrf(request, session)
        results = []
        for text in req.tickets:
            if len(text) > 2000:
                results.append({"input": text[:100], "error": "Invalid ticket text."}); continue
            try: results.append({"input": text, **classify_ticket(text).to_dict()})
            except ValueError as exc: results.append({"input": text, "error": str(exc)})
        return {"count": len(results), "results": results}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app

app = create_app()
