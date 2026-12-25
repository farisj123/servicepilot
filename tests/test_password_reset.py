import re, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from fastapi.testclient import TestClient
    from helpdesk.web import create_app
except ImportError:
    TestClient = None

PW = "StrongPass123"
NEW_PW = "NewStrongPass456"


@unittest.skipIf(TestClient is None, "fastapi not installed")
class PasswordResetTests(unittest.TestCase):
    def setUp(self):
        self.brevo = []
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(
            db_path=str(Path(self.tmp.name) / "t.db"), env={},
            brevo_sender=lambda to, s, b: self.brevo.append((to, s, b)))
        self.client = TestClient(self.app)
        h = self.csrf(self.client)
        r = self.client.post("/api/auth/signup", headers=h, json={
            "name": "Test User", "email": "t@example.com",
            "phone": "", "password": PW})
        self.assertEqual(r.status_code, 201, r.text)

    def tearDown(self):
        self.tmp.cleanup()

    def csrf(self, client):
        r = client.get("/api/auth/csrf")
        self.assertEqual(r.status_code, 200)
        return {"X-CSRF-Token": r.json()["csrf_token"]}

    def request_code(self, email="t@example.com"):
        c = TestClient(self.app)
        r = c.post("/api/auth/forgot-password", headers=self.csrf(c),
                   json={"email": email})
        return c, r

    def code_from_brevo(self):
        to, subject, body = self.brevo[-1]
        self.assertEqual(to, "t@example.com")
        return re.search(r"\b(\d{6})\b", body).group(1)

    def test_forgot_reset_happy_path_and_session_invalidated(self):
        c, r = self.request_code()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["delivery"], "sent")
        code = self.code_from_brevo()
        # Code is hashed at rest, not stored in plain text.
        store = self.app.state.store
        reset = store.latest_password_reset(1)
        self.assertNotIn(code, reset["code_hash"])
        r = c.post("/api/auth/reset-password", headers=self.csrf(c), json={
            "email": "t@example.com", "code": code, "new_password": NEW_PW})
        self.assertEqual(r.status_code, 200, r.text)
        # Old session invalidated, old password rejected, new one works.
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        bad = c.post("/api/auth/login", headers=self.csrf(c), json={
            "email": "t@example.com", "password": PW})
        self.assertEqual(bad.status_code, 401)
        ok = c.post("/api/auth/login", headers=self.csrf(c), json={
            "email": "t@example.com", "password": NEW_PW})
        self.assertEqual(ok.status_code, 200, ok.text)
        # Code is single-use.
        again = c.post("/api/auth/reset-password", headers=self.csrf(c), json={
            "email": "t@example.com", "code": code, "new_password": PW})
        self.assertEqual(again.status_code, 400)

    def test_wrong_and_expired_code(self):
        c, r = self.request_code()
        code = self.code_from_brevo()
        wrong = "000000" if code != "000000" else "111111"
        r = c.post("/api/auth/reset-password", headers=self.csrf(c), json={
            "email": "t@example.com", "code": wrong, "new_password": NEW_PW})
        self.assertEqual(r.status_code, 400)
        # Expire the code directly in the store.
        store = self.app.state.store
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        with store._lock, store._conn:
            store._conn.execute(
                "UPDATE password_resets SET expires_at=? WHERE used_at IS NULL",
                (past,))
        r = c.post("/api/auth/reset-password", headers=self.csrf(c), json={
            "email": "t@example.com", "code": code, "new_password": NEW_PW})
        self.assertEqual(r.status_code, 400)
        # Password unchanged.
        ok = c.post("/api/auth/login", headers=self.csrf(c), json={
            "email": "t@example.com", "password": PW})
        self.assertEqual(ok.status_code, 200)

    def test_unknown_email_generic_and_logged_without_brevo_key(self):
        c, r = self.request_code(email="nobody@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertIn("If an account exists", r.json()["message"])
        self.assertEqual(len(self.brevo), 0)
        # No Brevo key/sender -> logged outbox, clear status, no code stored.
        app = create_app(db_path=str(Path(self.tmp.name) / "t2.db"), env={})
        c2 = TestClient(app)
        h = self.csrf(c2)
        c2.post("/api/auth/signup", headers=h, json={
            "name": "Test User", "email": "u@example.com",
            "phone": "", "password": PW})
        h = {"X-CSRF-Token": c2.cookies.get("helpdesk_csrf")}
        r = c2.post("/api/auth/forgot-password", headers=h,
                    json={"email": "u@example.com"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["delivery"], "logged")
        notifs = c2.get("/api/notifications").json()["notifications"]
        self.assertEqual(notifs[0]["status"], "logged")
        self.assertIn("BREVO_API_KEY", notifs[0]["detail"])
        self.assertIsNone(re.search(r"\b\d{6}\b", notifs[0]["body"]))


if __name__ == "__main__":
    unittest.main()
