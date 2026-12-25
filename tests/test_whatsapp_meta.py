import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from helpdesk.notify import Notifier, meta_status, send_whatsapp, whatsapp_configured
from helpdesk.store import Store
try:
    from fastapi.testclient import TestClient
    from helpdesk.web import create_app
except ImportError:
    TestClient = None

class FakeResp:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return b'{"messages":[{"id":"wamid.1"}]}'

ENV = {"WHATSAPP_TOKEN": "test-token", "WHATSAPP_PHONE_NUMBER_ID": "12345",
       "BREVO_API_KEY": "x"}

class WhatsAppMetaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))
        self.user = self.store.create_user("Faris", "f@example.com",
                                           "+447777777777", "StrongPass123")
    def tearDown(self): self.tmp.cleanup()

    def test_send_whatsapp_text_request_shape(self):
        seen = {}
        def fake(req, timeout=None):
            seen["url"] = req.full_url
            seen["auth"] = req.headers.get("Authorization")
            seen["payload"] = json.loads(req.data.decode())
            return FakeResp()
        self.assertTrue(whatsapp_configured(ENV))
        with patch("helpdesk.notify.urllib.request.urlopen", fake):
            send_whatsapp("+44 7777 777777", "hello", ENV)
        self.assertEqual(seen["url"],
            "https://graph.facebook.com/v21.0/12345/messages")
        self.assertEqual(seen["auth"], "Bearer test-token")
        self.assertEqual(seen["payload"]["messaging_product"], "whatsapp")
        self.assertEqual(seen["payload"]["to"], "447777777777")
        self.assertEqual(seen["payload"]["type"], "text")
        self.assertEqual(seen["payload"]["text"]["body"], "hello")

    def test_send_whatsapp_template(self):
        seen = {}
        def fake(req, timeout=None):
            seen["payload"] = json.loads(req.data.decode()); return FakeResp()
        env = dict(ENV, WHATSAPP_TEMPLATE_NAME="ticket_update")
        with patch("helpdesk.notify.urllib.request.urlopen", fake):
            send_whatsapp("+447777777777", "ticket solved", env)
        self.assertEqual(seen["payload"]["type"], "template")
        self.assertEqual(seen["payload"]["template"]["name"], "ticket_update")
        self.assertEqual(seen["payload"]["template"]["language"]["code"], "en_GB")

    def test_ticket_and_recovery_via_whatsapp(self):
        calls = []
        def fake(req, timeout=None):
            calls.append(json.loads(req.data.decode())); return FakeResp()
        n = Notifier(self.store, env=ENV, brevo_sender=lambda *a: None)
        ticket = self.store.create_ticket(self.user["id"], "wifi down", {
            "category": "Network", "priority": "Critical", "confidence": 0.9,
            "suggested_resolution": "restart", "matched_keywords": [],
            "priority_reasons": [], "route_to_human": False})
        with patch("helpdesk.notify.urllib.request.urlopen", fake):
            results = n.notify_ticket(self.user, ticket, "solved")
            reset = n.send_password_reset(self.user, "123456")
        wa = [r for r in results if r["channel"] == "whatsapp"][0]
        self.assertEqual(wa["status"], "sent")
        self.assertIn("WhatsApp", wa["detail"])
        self.assertEqual(reset["whatsapp_status"], "sent")
        rows = self.store.list_notifications(self.user["id"])
        self.assertFalse(any("123456" in (r["body"] or "") for r in rows))

    def test_meta_status_honest(self):
        st = meta_status({})
        self.assertFalse(st["whatsapp_business_cloud_api"]["configured"])
        self.assertEqual(st["meta_graph_api"]["status"], "not configured")
        st = meta_status(dict(ENV, META_ACCESS_TOKEN="t", META_PAGE_ID="p"))
        self.assertTrue(st["whatsapp_business_cloud_api"]["configured"])
        self.assertTrue(st["facebook_page"]["configured"])
        self.assertFalse(st["instagram"]["configured"])
        self.assertIn("not unlimited",
                      st["whatsapp_business_cloud_api"]["note"])

    @unittest.skipIf(TestClient is None, "fastapi not installed")
    def test_meta_status_endpoint(self):
        app = create_app(db_path=str(Path(self.tmp.name) / "w.db"), env={})
        r = TestClient(app).get("/api/meta-status")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["meta_apis"]["whatsapp_business_cloud_api"]["configured"])

if __name__ == "__main__":
    unittest.main()
