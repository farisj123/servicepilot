import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from helpdesk.notify import Notifier, send_sms_works, sms_works_configured
from helpdesk.store import Store

class FakeResp:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return b'{"messageid":"1"}'

class SmsWorksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))
        self.user = self.store.create_user("Faris", "f@example.com", "+447777777777", "StrongPass123")
    def tearDown(self): self.tmp.cleanup()

    def test_send_sms_works_request_shape(self):
        seen = {}
        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["auth"] = req.headers.get("Authorization")
            seen["payload"] = json.loads(req.data.decode())
            return FakeResp()
        env = {"SMS_WORKS_API_KEY": "test-jwt"}
        self.assertTrue(sms_works_configured(env))
        with patch("helpdesk.notify.urllib.request.urlopen", fake_urlopen):
            send_sms_works("+44 7777 777777", "hello", env)
        self.assertEqual(seen["url"], "https://api.thesmsworks.co.uk/v1/message/send")
        self.assertEqual(seen["auth"], "test-jwt")
        self.assertEqual(seen["payload"], {"sender": "ITPilot",
            "destination": "447777777777", "content": "hello"})

    def test_ticket_and_recovery_sms_sent_when_key_set(self):
        calls = []
        def fake_urlopen(req, timeout=None):
            calls.append(json.loads(req.data.decode())); return FakeResp()
        env = {"SMS_WORKS_API_KEY": "test-jwt", "BREVO_API_KEY": "x"}
        n = Notifier(self.store, env=env, brevo_sender=lambda *a: None)
        ticket = self.store.create_ticket(self.user["id"], "wifi down", {
            "category": "Network", "priority": "Critical", "confidence": 0.9,
            "suggested_resolution": "restart router", "matched_keywords": [],
            "priority_reasons": [], "route_to_human": False})
        with patch("helpdesk.notify.urllib.request.urlopen", fake_urlopen):
            results = n.notify_ticket(self.user, ticket, "created")
            reset = n.send_password_reset(self.user, "123456")
        sms = [r for r in results if r["channel"] == "sms"][0]
        self.assertEqual(sms["status"], "sent")
        self.assertIn("SMS Works", sms["detail"])
        self.assertEqual(reset["sms_status"], "sent")
        self.assertTrue(any("123456" in c["content"] for c in calls))
        # Code never stored in outbox rows
        rows = self.store.list_notifications(self.user["id"])
        self.assertFalse(any("123456" in (r["body"] or "") for r in rows))

    def test_sms_logged_honestly_without_key(self):
        n = Notifier(self.store, env={}, brevo_sender=lambda *a: None)
        ticket = self.store.create_ticket(self.user["id"], "x", {
            "category": "Network", "priority": "Basic", "confidence": 0.9,
            "suggested_resolution": "y", "matched_keywords": [],
            "priority_reasons": [], "route_to_human": False})
        results = n.notify_ticket(self.user, ticket, "solved")
        sms = [r for r in results if r["channel"] == "sms"][0]
        self.assertEqual(sms["status"], "logged")
        reset = n.send_password_reset(self.user, "654321")
        self.assertEqual(reset["sms_status"], "logged")

if __name__ == "__main__":
    unittest.main()
