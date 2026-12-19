import os
import secrets
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import create_app


class RenderDemo(unittest.TestCase):
    def setUp(self):
        self.host = "kochi-test-123.onrender.com"
        self.password = secrets.token_urlsafe(32)
        self.enterContext(patch.dict(os.environ, {
            "RENDER": "true",
            "RENDER_EXTERNAL_HOSTNAME": self.host,
            "TRANSIT_DEMO_PASSWORD": self.password,
            "TRANSIT_MODEL": "offline",
            "TRANSIT_RETENTION_TICKS": "240",
        }))

    def test_configuration_fails_closed(self):
        for key, value in [
            ("TRANSIT_DEMO_PASSWORD", ""),
            ("TRANSIT_DEMO_PASSWORD", "short"),
            ("TRANSIT_MODEL", "gemini"),
            ("RENDER_EXTERNAL_HOSTNAME", "*.onrender.com"),
            ("RENDER_EXTERNAL_HOSTNAME", "test.onrender.com.example"),
        ]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}):
                with self.assertRaises(RuntimeError):
                    create_app(":memory:")
        del os.environ["RENDER_EXTERNAL_HOSTNAME"]
        with self.assertRaises(RuntimeError):
            create_app(":memory:")

    def test_access(self):
        app = create_app(":memory:")
        with TestClient(app, base_url="https://" + self.host) as client:
            self.assertEqual(client.get("/healthz").json(), {"status": "ok"})
            self.assertEqual(client.head("/healthz").status_code, 200)
            for path in ("/healthz", "/api/state"):
                self.assertEqual(client.get(path, headers={"Host": "localhost"}).status_code, 400)
            for path in ("/", "/assets/index.js", "/api/state", "/api/investigations"):
                response = client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertIn("Basic", response.headers["www-authenticate"])
            for path in ("/api/control", "/api/approve", "/api/investigate", "/healthz"):
                self.assertEqual(client.post(path, json={}, headers={"X-Transit": "console"}).status_code, 401)
            self.assertEqual(client.get("/api/state", auth=("demo", "bad")).status_code, 401)
            auth = ("demo", self.password)
            self.assertEqual(client.get("/api/state", auth=auth).status_code, 200)
            data = {"profile": "mixed", "speed": 0}
            self.assertEqual(client.post("/api/control", json=data, auth=auth).status_code, 403)
            self.assertEqual(client.post("/api/control", json=data, auth=auth,
                                         headers={"X-Transit": "console"}).status_code, 200)
