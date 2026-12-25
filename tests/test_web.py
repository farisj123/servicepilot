import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from fastapi.testclient import TestClient
    from helpdesk.web import create_app
except ImportError:
    TestClient = None

@unittest.skipIf(TestClient is None, "fastapi not installed")
class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(create_app(
            db_path=str(Path(self.tmp.name) / "t.db"), env={}))
        h = {"X-CSRF-Token": self.client.get("/api/auth/csrf").json()["csrf_token"]}
        self.client.post("/api/auth/signup", headers=h, json={
            "name": "Test User", "email": "t@example.com", "phone": "",
            "password": "StrongPass123"})
        self.headers = {"X-CSRF-Token": self.client.cookies.get("helpdesk_csrf")}

    def tearDown(self): self.tmp.cleanup()

    def test_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200); self.assertEqual(r.json()["status"], "ok")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")

    def test_classify_network(self):
        r = self.client.post("/api/classify", headers=self.headers,
            json={"text": "The office Wi-Fi is down and nobody can work"})
        self.assertEqual(r.status_code, 200); d = r.json()
        self.assertEqual(d["category"], "Network"); self.assertEqual(d["priority"], "Critical")

    def test_security_routes_to_human(self):
        r = self.client.post("/api/classify", headers=self.headers,
            json={"text": "I received a phishing suspicious email"})
        self.assertTrue(r.json()["route_to_human"])

    def test_homepage_and_auth_pages(self):
        for path in ("/", "/login", "/signup", "/dashboard"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertIn("IT Pilot", r.text)

    def test_demo_video_mp4_range(self):
        r = self.client.get("/demo-video.mp4")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "video/mp4")
        self.assertEqual(r.headers["accept-ranges"], "bytes")
        self.assertEqual(r.content[4:8], b"ftyp")
        r = self.client.get("/demo-video.mp4", headers={"Range": "bytes=0-99"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(len(r.content), 100)
        self.assertTrue(r.headers["content-range"].startswith("bytes 0-99/"))

if __name__ == "__main__":
    unittest.main()
