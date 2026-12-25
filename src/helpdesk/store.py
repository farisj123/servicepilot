"""SQLite storage for users, sessions, tickets and notification outbox.

Copyright (c) 2026 Faris Ali Javed. MIT licence — see LICENSE.
All queries are parameterised (no string-built SQL with user input).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .auth import hash_password, new_token, normalise_email, token_hash

SESSION_HOURS = 12

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  phone TEXT NOT NULL DEFAULT '', password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','agent','admin')),
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  csrf_hash TEXT NOT NULL, expires_at TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  text TEXT NOT NULL, category TEXT NOT NULL, priority TEXT NOT NULL,
  confidence REAL NOT NULL, suggested_resolution TEXT NOT NULL,
  matched_keywords TEXT NOT NULL, priority_reasons TEXT NOT NULL,
  route_to_human INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open'
    CHECK(status IN ('open','solved')),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, solved_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  ticket_id INTEGER REFERENCES tickets(id), channel TEXT NOT NULL,
  destination TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
  text TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS password_resets(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  code_hash TEXT NOT NULL, expires_at TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, used_at TEXT,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chat_messages(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  role TEXT NOT NULL CHECK(role IN ('user','assistant')), text TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attachments(
  id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  filename TEXT NOT NULL, content_type TEXT NOT NULL,
  size INTEGER NOT NULL, data BLOB NOT NULL, created_at TEXT NOT NULL);
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # One connection kept for :memory: support; WAL for file DBs.
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        with self._lock, self._conn:
            self._conn.executescript(_SCHEMA)
            cols=[r[1] for r in self._conn.execute("PRAGMA table_info(users)")]
            if "role" not in cols:
                self._conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")

    # --- users / sessions -------------------------------------------------
    def create_user(self, name: str, email: str, phone: str, password: str) -> dict | None:
        try:
            with self._lock, self._conn:
                cur = self._conn.execute(
                    "INSERT INTO users(name,email,phone,password_hash,created_at)"
                    " VALUES(?,?,?,?,?)",
                    (name.strip(), normalise_email(email), phone,
                     hash_password(password), _now().isoformat()),
                )
        except sqlite3.IntegrityError:
            return None  # email already registered
        return self.get_user(cur.lastrowid)

    def get_user(self, user_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT id,name,email,phone,role,created_at FROM users WHERE id=?", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    def count_users(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def list_users(self, limit: int = 200) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id,name,email,phone,role,created_at FROM users ORDER BY id LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]

    def user_by_email(self, email: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM users WHERE email=?", (normalise_email(email),)
        ).fetchone()
        return dict(row) if row else None

    def create_session(self, user_id: int) -> tuple[str, str]:
        token, csrf = new_token(), new_token()
        now = _now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO sessions VALUES(?,?,?,?,?)",
                (token_hash(token), user_id, token_hash(csrf),
                 (now + timedelta(hours=SESSION_HOURS)).isoformat(), now.isoformat()),
            )
        return token, csrf

    def session_user(self, token: str | None) -> tuple[dict, dict] | None:
        if not token:
            return None
        row = self._conn.execute(
            "SELECT s.*, u.name, u.email, u.phone, u.role FROM sessions s"
            " JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
            (token_hash(token),),
        ).fetchone()
        if not row:
            return None
        if datetime.fromisoformat(row["expires_at"]) <= _now():
            self.delete_session(token)
            return None
        user = {"id": row["user_id"], "name": row["name"],
                "email": row["email"], "phone": row["phone"],
                "role": row["role"] if "role" in row.keys() else "user"}
        return user, dict(row)

    # --- password recovery --------------------------------------------------
    def create_password_reset(self, user_id: int, code: str,
                              minutes: int = 30) -> dict:
        now = _now()
        with self._lock, self._conn:
            # Only the newest code is valid.
            self._conn.execute(
                "UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL",
                (now.isoformat(), user_id))
            cur = self._conn.execute(
                "INSERT INTO password_resets(user_id,code_hash,expires_at,created_at)"
                " VALUES(?,?,?,?)",
                (user_id, hash_password(code),
                 (now + timedelta(minutes=minutes)).isoformat(), now.isoformat()))
        row = self._conn.execute(
            "SELECT * FROM password_resets WHERE id=?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def latest_password_reset(self, user_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM password_resets WHERE user_id=? AND used_at IS NULL"
            " ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
        return dict(row) if row else None

    def record_reset_attempt(self, reset_id: int) -> int:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE password_resets SET attempts=attempts+1 WHERE id=?", (reset_id,))
        return self._conn.execute(
            "SELECT attempts FROM password_resets WHERE id=?", (reset_id,)).fetchone()[0]

    def complete_password_reset(self, reset_id: int, user_id: int,
                                new_password: str) -> None:
        now = _now().isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (hash_password(new_password), user_id))
            self._conn.execute(
                "UPDATE password_resets SET used_at=? WHERE id=?", (now, reset_id))
            self._conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def delete_session(self, token: str | None) -> None:
        if token:
            with self._lock, self._conn:
                self._conn.execute(
                    "DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))

    # --- tickets ----------------------------------------------------------
    def create_ticket(self, user_id: int, text: str, result: dict) -> dict:
        now = _now().isoformat()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO tickets(user_id,text,category,priority,confidence,"
                "suggested_resolution,matched_keywords,priority_reasons,"
                "route_to_human,status,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,'open',?,?)",
                (user_id, text, result["category"], result["priority"],
                 result["confidence"], result["suggested_resolution"],
                 json.dumps(result["matched_keywords"]),
                 json.dumps(result["priority_reasons"]),
                 int(result["route_to_human"]), now, now),
            )
        return self.get_ticket(user_id, cur.lastrowid)

    def get_ticket(self, user_id: int, ticket_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM tickets WHERE id=? AND user_id=?", (ticket_id, user_id)
        ).fetchone()
        return self._ticket(row) if row else None

    def list_tickets(self, user_id: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM tickets WHERE user_id=? ORDER BY id DESC", (user_id,)
        ).fetchall()
        return [self._ticket(r) for r in rows]

    def set_ticket_status(self, user_id: int, ticket_id: int, status: str) -> dict | None:
        now = _now().isoformat()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE tickets SET status=?, updated_at=?,"
                " solved_at=CASE WHEN ?='solved' THEN ? ELSE NULL END"
                " WHERE id=? AND user_id=?",
                (status, now, status, now, ticket_id, user_id),
            )
        if cur.rowcount == 0:
            return None
        return self.get_ticket(user_id, ticket_id)

    @staticmethod
    def _ticket(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["matched_keywords"] = json.loads(d["matched_keywords"])
        d["priority_reasons"] = json.loads(d["priority_reasons"])
        d["route_to_human"] = bool(d["route_to_human"])
        return d

    # --- reviews and ticket attachments ------------------------------------
    def add_review(self, user_id, rating, text):
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO reviews(user_id,rating,text,created_at) VALUES(?,?,?,?)",
                (user_id, rating, text[:1000], _now().isoformat()))
            rid = cur.lastrowid
        return self.list_reviews(limit=1)[0] if rid else None

    def list_reviews(self, limit=50):
        rows = self._conn.execute(
            "SELECT r.id,r.rating,r.text,r.created_at,u.name AS author"
            " FROM reviews r JOIN users u ON u.id=r.user_id"
            " ORDER BY r.id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def add_attachment(self, ticket_id, user_id, filename, content_type, data: bytes):
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO attachments(ticket_id,user_id,filename,content_type,size,data,created_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (ticket_id, user_id, filename[:200], content_type[:100],
                 len(data), data, _now().isoformat()))
            aid = cur.lastrowid
        row = self._conn.execute(
            "SELECT id,ticket_id,filename,content_type,size,created_at"
            " FROM attachments WHERE id=?", (aid,)).fetchone()
        return dict(row)

    def list_attachments(self, ticket_id):
        rows = self._conn.execute(
            "SELECT id,ticket_id,filename,content_type,size,created_at"
            " FROM attachments WHERE ticket_id=? ORDER BY id", (ticket_id,)).fetchall()
        return [dict(r) for r in rows]

    def get_attachment(self, attachment_id):
        row = self._conn.execute(
            "SELECT * FROM attachments WHERE id=?", (attachment_id,)).fetchone()
        return dict(row) if row else None

    # --- notifications outbox ---------------------------------------------
    def add_notification(self, user_id, ticket_id, channel, destination,
                         subject, body, status, detail="") -> dict:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO notifications(user_id,ticket_id,channel,destination,"
                "subject,body,status,detail,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (user_id, ticket_id, channel, destination, subject, body,
                 status, detail, _now().isoformat()),
            )
        row = self._conn.execute(
            "SELECT * FROM notifications WHERE id=?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def list_notifications(self, user_id: int, limit: int = 50) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


    # --- roles, search, stats, audit ---------------------------------------
    def set_role(self, user_id: int, role: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))

    def search_tickets(self, user: dict, q: str = "", status: str = "",
                       category: str = "") -> list[dict]:
        clauses, params = [], []
        if user.get("role") not in ("agent", "admin"):
            clauses.append("user_id=?"); params.append(user["id"])
        if status in ("open", "solved"):
            clauses.append("status=?"); params.append(status)
        if category:
            clauses.append("category=?"); params.append(category)
        if q:
            clauses.append("(text LIKE ? OR category LIKE ?)")
            params += [f"%{q}%", f"%{q}%"]
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM tickets{where} ORDER BY id DESC LIMIT 200", params).fetchall()
        return [self._ticket(r) for r in rows]

    def stats(self, user: dict) -> dict:
        scope = "" if user.get("role") in ("agent", "admin") else " WHERE user_id=?"
        params = () if scope == "" else (user["id"],)
        def one(sql):
            return self._conn.execute(sql, params).fetchone()[0]
        by_cat = self._conn.execute(
            f"SELECT category, COUNT(*) c FROM tickets{scope} GROUP BY category", params).fetchall()
        return {
            "total": one(f"SELECT COUNT(*) FROM tickets{scope}"),
            "open": one(f"SELECT COUNT(*) FROM tickets{scope + (' AND' if scope else ' WHERE')} status='open'"),
            "solved": one(f"SELECT COUNT(*) FROM tickets{scope + (' AND' if scope else ' WHERE')} status='solved'"),
            "route_to_human": one(f"SELECT COUNT(*) FROM tickets{scope + (' AND' if scope else ' WHERE')} route_to_human=1"),
            "by_category": {r["category"]: r["c"] for r in by_cat},
        }

    def audit(self, user_id, action: str, detail: str = "") -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO audit_log(user_id,action,detail,created_at) VALUES(?,?,?,?)",
                (user_id, action, detail[:500], _now().isoformat()))

    def list_audit(self, limit: int = 100) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_ticket_any(self, ticket_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        return self._ticket(row) if row else None

    def set_status_any(self, ticket_id: int, status: str) -> dict | None:
        now = _now().isoformat()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE tickets SET status=?, updated_at=?,"
                " solved_at=CASE WHEN ?='solved' THEN ? ELSE NULL END WHERE id=?",
                (status, now, status, now, ticket_id))
        return self.get_ticket_any(ticket_id) if cur.rowcount else None

    # --- assistant chat history / live queue / notification retry ---------
    def add_chat_message(self, user_id, role, text):
        with self._lock, self._conn:
            cur=self._conn.execute("INSERT INTO chat_messages(user_id,role,text,created_at) VALUES(?,?,?,?)",
                (user_id,role,text[:4000],_now().isoformat()))
        row=self._conn.execute("SELECT * FROM chat_messages WHERE id=?",(cur.lastrowid,)).fetchone()
        return dict(row)
    def list_chat_messages(self, user_id, limit=100):
        rows=self._conn.execute("SELECT * FROM chat_messages WHERE user_id=? ORDER BY id DESC LIMIT ?",(user_id,limit)).fetchall()
        return [dict(r) for r in reversed(rows)]
    def queue_status(self):
        def one(sql): return self._conn.execute(sql).fetchone()[0]
        recent=self._conn.execute("SELECT category,priority,status,created_at FROM tickets ORDER BY id DESC LIMIT 5").fetchall()
        notif={r[0]:r[1] for r in self._conn.execute("SELECT status,COUNT(*) FROM notifications GROUP BY status")}
        return {"total_tickets":one("SELECT COUNT(*) FROM tickets"),
          "open":one("SELECT COUNT(*) FROM tickets WHERE status='open'"),
          "solved":one("SELECT COUNT(*) FROM tickets WHERE status='solved'"),
          "urgent":one("SELECT COUNT(*) FROM tickets WHERE status='open' AND priority IN ('High','Critical')"),
          "total_users":self.count_users(),
          "notifications":{"queued":notif.get("queued",0),"sent":notif.get("sent",0),"failed":notif.get("failed",0),"logged":notif.get("logged",0)},
          "recent_tickets":[dict(r) for r in recent]}
    def get_notification(self, nid):
        row=self._conn.execute("SELECT * FROM notifications WHERE id=?",(nid,)).fetchone()
        return dict(row) if row else None
    def update_notification(self, nid, status, detail):
        with self._lock, self._conn:
            self._conn.execute("UPDATE notifications SET status=?,detail=? WHERE id=?",(status,detail[:300],nid))
        return self.get_notification(nid)
