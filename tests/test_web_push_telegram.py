import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from helpdesk.notify import (Notifier, free_channels_status,
                             get_or_create_vapid, send_telegram,
                             telegram_configured)
from helpdesk.store import Store
try:
    from fastapi.testclient import TestClient
    from helpdesk.web import create_app
except ImportError:
    TestClient = None

class FakeResp:
    def __init__(self, body=b'{"ok":true}'): self._body = body
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return self._body

TICKET = {"category": "Network", "priority": "Critical", "confidence": 0.9,
          "suggested_resolution": "restart", "matched_keywords": [],
          "priority_reasons": [], "route_to_human": False}

class WebPushTelegramTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))
        self.user = self.store.create_user("Test User", "t@example.com",
                                           "", "StrongPass123")
    def tearDown(self): self.tmp.cleanup()

    def test_telegram_request_shape_and_status(self):
        seen = {}
        def fake(req, timeout=None):
            seen["url"] = req.full_url
            seen["payload"] = json.loads(req.data.decode())
            return FakeResp()
        env = {"TELEGRAM_BOT_TOKEN": "bot-token"}
        self.assertTrue(telegram_configured(env))
        self.assertFalse(telegram_configured({}))
        with patch("helpdesk.notify.urllib.request.urlopen", fake):
            send_telegram("123456789", "hello", env)
        self.assertIn("api.telegram.org/bot", seen["url"])
        self.assertTrue(seen["url"].endswith("/sendMessage"))
        self.assertEqual(seen["payload"], {"chat_id": "123456789",
                                           "text": "hello"})

    def test_vapid_generated_once_and_stored_in_db(self):
        try:
            import pywebpush  # noqa: F401
        except ImportError:
            self.skipTest("pywebpush not installed")
        pub1, priv1 = get_or_create_vapid(self.store, {})
        pub2, priv2 = get_or_create_vapid(self.store, {})
        self.assertTrue(pub1 and priv1)
        self.assertEqual((pub1, priv1), (pub2, priv2))  # persisted, stable
        self.assertEqual(len(pub1), 87)  # b64url uncompressed P-256 point
        self.assertIn("PRIVATE KEY", priv1)
        # env wins over DB
        pub3, _ = get_or_create_vapid(
            self.store, {"VAPID_PUBLIC_KEY": "envpub",
                         "VAPID_PRIVATE_KEY": "envpriv"})
        self.assertEqual(pub3, "envpub")
        st = free_channels_status(self.store, {})
        self.assertTrue(st["web_push"]["configured"])
        self.assertFalse(st["telegram"]["configured"])

    def test_ticket_push_and_telegram_and_recovery(self):
        self.store.set_telegram_chat_id(self.user["id"], "123456789")
        self.store.add_push_subscription(
            self.user["id"], "https://push.example.com/sub/1",
            "p256dh-key", "auth-key")
        user = self.store.get_user(self.user["id"])
        tg, pushes = [], []
        n = Notifier(self.store, env={}, brevo_sender=lambda *a: None,
                     telegram_sender=lambda cid, body: tg.append((cid, body)),
                     push_sender=lambda sub, payload: pushes.append(payload))
        ticket = self.store.create_ticket(user["id"], "wifi down", TICKET)
        results = n.notify_ticket(user, ticket, "solved")
        by_channel = {r["channel"]: r for r in results}
        self.assertEqual(by_channel["telegram"]["status"], "sent")
        self.assertEqual(by_channel["web_push"]["status"], "sent")
        self.assertIn("solved", tg[0][1])
        self.assertIn("solved", pushes[0]["body"])
        reset = n.send_password_reset(user, "123456")
        self.assertEqual(reset["telegram_status"], "sent")
        self.assertEqual(reset["push_status"], "sent")
        self.assertIn("123456", tg[-1][1])
        rows = self.store.list_notifications(user["id"])
        self.assertFalse(any("123456" in (r["body"] or "") for r in rows))

    def test_push_no_devices_logged_honestly_and_gone_sub_removed(self):
        n = Notifier(self.store, env={}, brevo_sender=lambda *a: None)
        row = n.send_test_push(self.user)
        self.assertEqual(row["status"], "logged")
        self.assertIn("Enable notifications", row["detail"])
        self.store.add_push_subscription(
            self.user["id"], "https://push.example.com/gone", "k" * 30, "a" * 16)
        class Gone(Exception):
            response = type("R", (), {"status_code": 410})()
        def gone(sub, payload): raise Gone()
        n2 = Notifier(self.store, env={}, push_sender=gone)
        row = n2.send_test_push(self.user)
        self.assertEqual(row["status"], "failed")
        self.assertEqual(self.store.list_push_subscriptions(self.user["id"]), [])

    @unittest.skipIf(TestClient is None, "fastapi not installed")
    def test_push_telegram_endpoints_and_sw(self):
        app = create_app(db_path=str(Path(self.tmp.name) / "w.db"), env={})
        c = TestClient(app)
        r = c.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("showNotification", r.text)
        self.assertEqual(r.headers.get("service-worker-allowed"), "/")
        self.assertEqual(c.get("/manifest.webmanifest").status_code, 200)
        c.get("/api/auth/csrf")
        csrf = c.cookies.get("helpdesk_csrf")
        h = {"X-CSRF-Token": csrf}
        r = c.post("/api/auth/signup", headers=h, json={
            "name": "Test User", "email": "web@example.com", "phone": "",
            "password": "StrongPass123"})
        self.assertEqual(r.status_code, 201, r.text)
        csrf = c.cookies.get("helpdesk_csrf"); h = {"X-CSRF-Token": csrf}
        st = c.get("/api/push/status").json()
        self.assertEqual(st["web_push"]["subscribed_devices"], 0)
        self.assertFalse(st["telegram"]["configured"])  # honest
        r = c.post("/api/push/subscribe", headers=h, json={
            "endpoint": "https://push.example.com/sub/9",
            "keys": {"p256dh": "k" * 40, "auth": "a" * 16}})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["subscribed_devices"], 1)
        r = c.post("/api/push/subscribe", headers=h, json={
            "endpoint": "http://insecure.example.com/x",
            "keys": {"p256dh": "k" * 40, "auth": "a" * 16}})
        self.assertEqual(r.status_code, 422)
        r = c.put("/api/profile/telegram", headers=h,
                  json={"chat_id": "123456789"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["telegram_configured"])
        self.assertEqual(r.json()["user"]["telegram_chat_id"], "123456789")
        r = c.put("/api/profile/telegram", headers=h,
                  json={"chat_id": "not-a-number"})
        self.assertEqual(r.status_code, 422)
        meta = c.get("/api/meta-status").json()
        self.assertIn("web_push", meta["free_channels"])
        self.assertFalse(meta["free_channels"]["telegram"]["configured"])
        home = c.get("/").text
        self.assertIn("Enable notifications", home)
        self.assertIn("manifest.webmanifest", home)

if __name__ == "__main__":
    unittest.main()
