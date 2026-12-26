import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from fastapi.testclient import TestClient
    from helpdesk.web import create_app
except ImportError:
    TestClient = None

@unittest.skipIf(TestClient is None, "fastapi not installed")
class SpaceFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sent = []
        self.client = TestClient(create_app(
            db_path=str(Path(self.tmp.name) / "t.db"),
            env={"HELPDESK_ADMIN_EMAILS": "admin@example.com"},
            brevo_sender=lambda to, s, b: self.sent.append((to, s))))
        h = {"X-CSRF-Token": self.client.get("/api/auth/csrf").json()["csrf_token"]}
        self.client.post("/api/auth/signup", headers=h, json={
            "name": "Test User", "email": "t@example.com",
            "phone": "+447700900123", "password": "StrongPass123"})
        self.headers = {"X-CSRF-Token": self.client.cookies.get("helpdesk_csrf")}

    def tearDown(self): self.tmp.cleanup()

    def test_queue_public_and_check_email(self):
        q = self.client.get("/api/queue"); self.assertEqual(q.status_code, 200)
        self.assertEqual(q.json()["total_users"], 1)
        r = self.client.post("/api/auth/check-email", headers=self.headers,
                             json={"email": "t@example.com"})
        self.assertTrue(r.json()["registered"])
        r = self.client.post("/api/auth/check-email", headers=self.headers,
                             json={"email": "new@example.com"})
        self.assertFalse(r.json()["registered"])

    def test_chat_history_and_public_assistant(self):
        r = self.client.post("/api/assistant/public-chat", headers=self.headers,
                             json={"message": "Outlook will not open"})
        self.assertEqual(r.status_code, 200)
        self.client.post("/api/assistant/chat", headers=self.headers,
                         json={"message": "Outlook will not open"})
        h = self.client.get("/api/assistant/history").json()["messages"]
        self.assertEqual([m["role"] for m in h], ["user", "assistant"])

    def test_ticket_email_brevo_status_notify_and_retry(self):
        r = self.client.post("/api/tickets", headers=self.headers,
                             json={"text": "Office Wi-Fi is down for everyone"})
        self.assertEqual(r.status_code, 201)
        notes = r.json()["notifications"]
        email = [n for n in notes if n["channel"] == "email"][0]
        sms = [n for n in notes if n["channel"] == "sms"][0]
        self.assertEqual(email["status"], "sent")          # Brevo sender used
        self.assertEqual(sms["status"], "logged")          # no SMS provider, honest
        tid = r.json()["ticket"]["id"]
        # owner cannot solve; admin solves; owner reopens
        denied = self.client.patch(f"/api/tickets/{tid}", headers=self.headers,
                          json={"status": "solved"})
        self.assertEqual(denied.status_code, 403)
        admin = TestClient(self.client.app)
        h = {"X-CSRF-Token": admin.get("/api/auth/csrf").json()["csrf_token"]}
        admin.post("/api/auth/signup", headers=h, json={
            "name": "Admin User", "email": "admin@example.com",
            "phone": "", "password": "StrongPass123"})
        ah = {"X-CSRF-Token": admin.cookies.get("helpdesk_csrf")}
        self.assertEqual(admin.patch(f"/api/tickets/{tid}", headers=ah,
                          json={"status": "solved"}).status_code, 200)
        self.client.patch(f"/api/tickets/{tid}", headers=self.headers,
                          json={"status": "open"})        # reopen also notifies
        subjects = [s for _, s in self.sent]
        self.assertTrue(any("solved" in s for s in subjects))
        self.assertTrue(any("reopened" in s for s in subjects))
        r = self.client.post(f"/api/notifications/{sms['id']}/retry",
                             headers=self.headers, json={})
        self.assertEqual(r.json()["notification"]["status"], "logged")

    def test_duplicate_ticket_warn_and_confirm(self):
        r = self.client.post("/api/tickets", headers=self.headers,
                             json={"text": "Office Wi-Fi is down for everyone"})
        self.assertEqual(r.status_code, 201)
        dup = self.client.post("/api/tickets", headers=self.headers,
                               json={"text": "Office Wi-Fi down for everyone today"})
        self.assertEqual(dup.status_code, 409)
        detail = dup.json()["detail"]
        self.assertEqual(detail["duplicate_tickets"][0]["id"], r.json()["ticket"]["id"])
        ok = self.client.post("/api/tickets", headers=self.headers, json={
            "text": "Office Wi-Fi down for everyone today", "confirm_duplicate": True})
        self.assertEqual(ok.status_code, 201)
        other = self.client.post("/api/tickets", headers=self.headers,
                                 json={"text": "Printer paper jam on second floor"})
        self.assertEqual(other.status_code, 201)

    def test_attachment_admin_can_download(self):
        import base64
        r = self.client.post("/api/tickets", headers=self.headers,
                             json={"text": "Laptop screen flickering badly"})
        tid = r.json()["ticket"]["id"]
        data = base64.b64encode(b"hello attachment").decode()
        up = self.client.post(f"/api/tickets/{tid}/attachments", headers=self.headers,
            json={"filename": "note.txt", "content_type": "text/plain", "data_base64": data})
        self.assertEqual(up.status_code, 201, up.text)
        att_id = up.json()["attachment"]["id"]
        admin = TestClient(self.client.app)
        h = {"X-CSRF-Token": admin.get("/api/auth/csrf").json()["csrf_token"]}
        admin.post("/api/auth/signup", headers=h, json={
            "name": "Admin User", "email": "admin@example.com",
            "phone": "", "password": "StrongPass123"})
        listed = admin.get(f"/api/tickets/{tid}/attachments").json()["attachments"]
        self.assertEqual([a["filename"] for a in listed], ["note.txt"])
        dl = admin.get(f"/api/attachments/{att_id}")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, b"hello attachment")
        self.assertIn("attachment", dl.headers["content-disposition"])

    def test_test_delivery(self):
        r = self.client.post("/api/notifications/test", headers=self.headers, json={})
        self.assertEqual(r.status_code, 200)
        statuses = {n["channel"]: n["status"] for n in r.json()["notifications"]}
        self.assertEqual(statuses, {"email": "sent", "sms": "logged", "web_push": "logged"})

if __name__ == "__main__":
    unittest.main()
