import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class DeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.environment = patch.dict(os.environ, {
            "JWT_SECRET_KEY": "test-signing-key-with-at-least-32-bytes",
            "ADMIN_PASSWORD": "test-only-bootstrap-password",
            "DATABASE_URL": f"sqlite:///{cls.directory.name}/test.db",
            "NOMINATIM_URL": "http://nominatim:8080/search",
            "OSRM_BASE_URL": "http://osrm:5000/",
        })
        cls.environment.start()
        import app
        cls.module = app
        cls.client = app.app.test_client()

    @classmethod
    def tearDownClass(cls):
        with cls.module.app.app_context():
            cls.module.db.session.remove()
            cls.module.db.engine.dispose()
        cls.environment.stop()
        cls.directory.cleanup()

    def test_bootstrap_and_authenticated_api(self):
        response = self.client.post("/api/login", json={
            "username": "admin", "password": "test-only-bootstrap-password",
        })
        self.assertEqual(response.status_code, 200)
        token = response.json["access_token"]
        response = self.client.get("/api/admin/users", headers={
            "Authorization": f"Bearer {token}",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json[0]["is_admin"])
        self.assertEqual(self.client.post("/api/login", json={
            "username": "admin", "password": "adminpass",
        }).status_code, 401)

    def test_health(self):
        for path in ("/api/health/live", "/api/health/ready"):
            self.assertEqual(self.client.get(path).json, {"status": "ok"})

    def test_internal_map_endpoints_and_timeouts(self):
        with patch.object(self.module.requests, "get") as get:
            get.return_value.json.return_value = [{
                "place_id": 1, "display_name": "Copenhagen", "lat": "55.67", "lon": "12.56",
            }]
            self.assertEqual(
                self.module.lookup_address_nominatim("Copenhagen")[0]["latitude"], 55.67
            )
            get.assert_called_once_with(
                "http://nominatim:8080/search",
                params={"q": "Copenhagen", "format": "json", "limit": 5},
                timeout=15,
            )
            get.reset_mock()
            get.return_value.json.return_value = {
                "code": "Ok", "routes": [{"distance": 1000, "geometry": "encoded"}],
            }
            self.assertEqual(
                self.module.get_route_distance_osrm(55, 12, 56, 13)["distance_meters"], 1000
            )
            get.assert_called_once_with(
                "http://osrm:5000/route/v1/driving/12,55;13,56?overview=full", timeout=15
            )

    def test_restart_preserves_admin_password(self):
        environment = dict(os.environ, ADMIN_PASSWORD="different-bootstrap-password")
        subprocess.run(
            [sys.executable, "-c", "import app"],
            env=environment, check=True, capture_output=True,
        )
        self.assertEqual(self.client.post("/api/login", json={
            "username": "admin", "password": "test-only-bootstrap-password",
        }).status_code, 200)

    def test_missing_signing_secret_fails_startup(self):
        environment = dict(os.environ)
        del environment["JWT_SECRET_KEY"]
        result = subprocess.run(
            [sys.executable, "-c", "import app"],
            env=environment, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("JWT_SECRET_KEY", result.stderr)


if __name__ == "__main__":
    unittest.main()
