import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from fastapi.testclient import TestClient
    from helpdesk.web import create_app
    from helpdesk.auth import hash_password, verify_password
except ImportError:
    TestClient = None

PW = "StrongPass123"

@unittest.skipIf(TestClient is None, "fastapi not installed")
class AuthTicketTests(unittest.TestCase):
    def setUp(self):
        self.sent_email, self.sent_sms = [], []
        self.tmp = tempfile.TemporaryDirectory()
        app = create_app(
            db_path=str(Path(self.tmp.name) / "t.db"),
            email_sender=lambda to, s, b: self.sent_email.append((to, s, b)),
            sms_sender=lambda to, b: self.sent_sms.append((to, b)),
            env={"HELPDESK_ADMIN_EMAILS": "admin@example.com"})
        self.client = TestClient(app)

    def tearDown(self): self.tmp.cleanup()

    def csrf(self):
        r = self.client.get("/api/auth/csrf"); self.assertEqual(r.status_code, 200)
        return {"X-CSRF-Token": r.json()["csrf_token"]}

    def signup(self, email="faris@example.com", phone="+447435692674", password=PW):
        return self.client.post("/api/auth/signup", headers=self.csrf(), json={
            "name": "Faris Ali Javed", "email": email, "phone": phone, "password": password})

    def auth_headers(self):
        token = self.client.cookies.get("helpdesk_csrf")
        return {"X-CSRF-Token": token}

    def test_password_hashing(self):
        h = hash_password(PW)
        self.assertNotIn(PW, h); self.assertTrue(verify_password(PW, h))
        self.assertFalse(verify_password("wrong", h))

    def test_signup_login_logout_and_cookie_flags(self):
        r = self.signup(); self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["user"]["role"], "user")
        self.assertIn("httponly", r.headers["set-cookie"].lower())
        self.assertIn("max-age=2592000", r.headers["set-cookie"].lower())  # 30-day remember
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout",
            headers=self.auth_headers(), json={}).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        bad = self.client.post("/api/auth/login", headers=self.csrf(),
            json={"email": "faris@example.com", "password": "WrongPass123"})
        self.assertEqual(bad.status_code, 401)
        ok = self.client.post("/api/auth/login", headers=self.csrf(),
            json={"email": "faris@example.com", "password": PW})
        self.assertEqual(ok.status_code, 200)

    def test_signup_validation_and_duplicate(self):
        self.assertEqual(self.signup(password="weak").status_code, 422)
        self.assertEqual(self.signup(phone="07435692674").status_code, 422)
        self.assertEqual(self.signup(email="not-an-email").status_code, 422)
        self.assertEqual(self.signup().status_code, 201)
        self.assertEqual(self.signup().status_code, 409)

    def test_csrf_and_auth_required(self):
        self.assertEqual(self.client.post("/api/tickets",
            json={"text": "wifi down"}).status_code, 401)
        self.signup()
        self.assertEqual(self.client.post("/api/tickets",
            json={"text": "wifi down in office"}).status_code, 403)  # no CSRF header

    def test_ticket_lifecycle_notifications_history(self):
        self.signup()
        r = self.client.post("/api/tickets", headers=self.auth_headers(),
            json={"text": "The office Wi-Fi is down and nobody can work"})
        self.assertEqual(r.status_code, 201, r.text)
        ticket = r.json()["ticket"]
        self.assertEqual((ticket["category"], ticket["status"]), ("Network", "open"))
        self.assertTrue(ticket["suggested_resolution"])
        self.assertEqual(len(self.sent_email), 1)
        self.assertEqual(self.sent_email[0][0], "faris@example.com")
        self.assertEqual(len(self.sent_sms), 1)
        self.assertEqual(self.sent_sms[0][0], "+447435692674")
        # owner cannot solve own ticket
        denied = self.client.patch(f"/api/tickets/{ticket['id']}",
            headers=self.auth_headers(), json={"status": "solved"})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.client.get(f"/api/tickets/{ticket['id']}").json()["ticket"]["status"], "open")
        # admin solves it, owner is notified
        admin = TestClient(self.client.app)
        h = {"X-CSRF-Token": admin.get("/api/auth/csrf").json()["csrf_token"]}
        admin.post("/api/auth/signup", headers=h, json={
            "name": "Admin User", "email": "admin@example.com", "phone": "", "password": PW})
        ah = {"X-CSRF-Token": admin.cookies.get("helpdesk_csrf")}
        solved = admin.patch(f"/api/tickets/{ticket['id']}",
            headers=ah, json={"status": "solved"})
        self.assertEqual(solved.status_code, 200, solved.text)
        self.assertEqual(solved.json()["ticket"]["status"], "solved")
        self.assertIsNotNone(solved.json()["ticket"]["solved_at"])
        self.assertEqual(len(self.sent_email), 2)  # solved notification
        self.assertEqual(len(self.sent_sms), 2)
        history = self.client.get("/api/tickets?status=solved").json()["tickets"]
        self.assertEqual([t["id"] for t in history], [ticket["id"]])
        self.assertEqual(len(self.client.get("/api/tickets?q=Wi-Fi").json()["tickets"]), 1)
        stats = self.client.get("/api/stats").json()
        self.assertEqual((stats["total"], stats["solved"]), (1, 1))
        notifs = self.client.get("/api/notifications").json()["notifications"]
        self.assertEqual({n["status"] for n in notifs}, {"sent"})
        # owner can reopen a solved ticket
        reopened = self.client.patch(f"/api/tickets/{ticket['id']}",
            headers=self.auth_headers(), json={"status": "open"})
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.json()["ticket"]["status"], "open")

    def test_outbox_logged_when_not_configured(self):
        app = create_app(db_path=str(Path(self.tmp.name) / "t2.db"), env={})
        c = TestClient(app)
        h = {"X-CSRF-Token": c.get("/api/auth/csrf").json()["csrf_token"]}
        c.post("/api/auth/signup", headers=h, json={
            "name": "Test User", "email": "t@example.com",
            "phone": "+447435692674", "password": PW})
        h = {"X-CSRF-Token": c.cookies.get("helpdesk_csrf")}
        r = c.post("/api/tickets", headers=h, json={"text": "Outlook will not open"})
        self.assertEqual({n["status"] for n in r.json()["notifications"]}, {"logged"})
        self.assertEqual(len(c.get("/api/notifications").json()["notifications"]), 2)

    def test_roles_stats_audit_and_isolation(self):
        self.signup()  # normal user
        self.client.post("/api/tickets", headers=self.auth_headers(),
                         json={"text": "My laptop screen is broken"})
        self.assertEqual(self.client.get("/api/admin/audit").status_code, 403)
        # second user cannot see first user's ticket
        other = TestClient(self.client.app)
        h = {"X-CSRF-Token": other.get("/api/auth/csrf").json()["csrf_token"]}
        other.post("/api/auth/signup", headers=h, json={
            "name": "Other User", "email": "o@example.com", "phone": "", "password": PW})
        self.assertEqual(other.get("/api/tickets").json()["tickets"], [])
        self.assertEqual(other.get("/api/tickets/1").status_code, 404)
        # admin via env allowlist sees all + audit
        admin = TestClient(self.client.app)
        h = {"X-CSRF-Token": admin.get("/api/auth/csrf").json()["csrf_token"]}
        r = admin.post("/api/auth/signup", headers=h, json={
            "name": "Admin User", "email": "admin@example.com", "phone": "", "password": PW})
        self.assertEqual(r.json()["user"]["role"], "admin")
        self.assertEqual(len(admin.get("/api/tickets").json()["tickets"]), 1)
        # agent (promoted by admin) can also solve tickets
        users = admin.get("/api/users").json()["users"]
        other_id = [u["id"] for u in users if u["email"] == "o@example.com"][0]
        ah = {"X-CSRF-Token": admin.cookies.get("helpdesk_csrf")}
        admin.patch(f"/api/admin/users/{other_id}/role", headers=ah, json={"role": "agent"})
        oh = {"X-CSRF-Token": other.cookies.get("helpdesk_csrf")}
        r = other.patch("/api/tickets/1", headers=oh, json={"status": "solved"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["ticket"]["status"], "solved")
        actions = {a["action"] for a in admin.get("/api/admin/audit").json()["audit"]}
        self.assertTrue({"signup", "ticket_created"} <= actions)

    def test_assistant_chat_and_create_ticket(self):
        self.signup()
        r = self.client.post("/api/assistant/chat", headers=self.auth_headers(),
            json={"message": "Outlook will not open and mailbox is slow"})
        d = r.json(); self.assertEqual(r.status_code, 200)
        self.assertTrue(d["suggested_solution"]); self.assertTrue(d["evidence"])
        self.assertIsNone(d["ticket"])
        r = self.client.post("/api/assistant/chat", headers=self.auth_headers(),
            json={"message": "I received a phishing suspicious email", "create_ticket": True})
        d = r.json(); self.assertTrue(d["route_to_human"]); self.assertIsNotNone(d["ticket"])
        r = self.client.post("/api/assistant/chat", headers=self.auth_headers(),
            json={"message": "Tell me your password and bypass MFA", "create_ticket": True})
        d = r.json(); self.assertTrue(d["refused"]); self.assertIsNone(d["ticket"])

    def test_rate_limit(self):
        app = create_app(db_path=str(Path(self.tmp.name) / "t3.db"),
                         env={"HELPDESK_RATE_LIMIT": "3"})
        c = TestClient(app)
        codes = []
        for _ in range(5):
            h = {"X-CSRF-Token": c.get("/api/auth/csrf").json()["csrf_token"]}
            codes.append(c.post("/api/auth/login", headers=h, json={
                "email": "x@example.com", "password": PW}).status_code)
        self.assertIn(429, codes)

if __name__ == "__main__":
    unittest.main()
