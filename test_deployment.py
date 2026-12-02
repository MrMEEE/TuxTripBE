import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from click.testing import CliRunner
from werkzeug.security import check_password_hash, generate_password_hash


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

    def test_create_trip_with_return_is_atomic(self):
        from sqlalchemy import event
        from sqlalchemy.exc import SQLAlchemyError

        module = self.module
        token = self.client.post("/api/login", json={
            "username": "admin", "password": "test-only-bootstrap-password",
        }).json["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        with module.app.app_context():
            admin = module.User.query.filter_by(username="admin").one()
            start = module.Location(user_id=admin.id, name="Test A", latitude=55.67, longitude=12.56)
            end = module.Location(user_id=admin.id, name="Test B", latitude=55.68, longitude=12.57)
            module.db.session.add_all([start, end])
            module.db.session.commit()
            payload = {
                "date": "2026-12-02", "start_location_id": start.id,
                "end_location_id": end.id, "purpose": "Return test",
                "distance_km": 19.0, "is_return_trip": True,
            }
            before = module.Trip.query.count()
            response = self.client.post("/api/trips", json=payload, headers=headers)
            self.assertEqual(response.status_code, 201)
            outbound = module.db.session.get(module.Trip, response.json["trip_id"])
            inbound = module.db.session.get(module.Trip, response.json["return_trip_id"])
            self.assertEqual(module.Trip.query.count(), before + 2)
            self.assertEqual((inbound.start_location_id, inbound.end_location_id), (end.id, start.id))
            self.assertEqual(inbound.date, outbound.date)
            self.assertEqual(outbound.distance_km, 19.0)
            self.assertEqual(inbound.purpose, "Return (Return test)")
            self.assertGreater(inbound.distance_km, 0)

            def reject_return(mapper, connection, target):
                if target.purpose.startswith("Return ("):
                    raise SQLAlchemyError("Simulated return insertion failure")

            event.listen(module.Trip, "before_insert", reject_return)
            try:
                with self.assertLogs(module.app.logger, level="ERROR"):
                    response = self.client.post("/api/trips", json=payload, headers=headers)
                self.assertEqual(response.status_code, 500)
            finally:
                module.db.session.rollback()
                event.remove(module.Trip, "before_insert", reject_return)
            self.assertEqual(module.Trip.query.count(), before + 2)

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


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = os.path.join(self.directory.name, "users.db")
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                'CREATE TABLE "user" (id INTEGER PRIMARY KEY, username TEXT UNIQUE, '
                'password_hash TEXT NOT NULL, is_admin BOOLEAN NOT NULL)'
            )
            connection.executemany(
                'INSERT INTO "user" (username, password_hash, is_admin) VALUES (?, ?, ?)',
                [("admin", generate_password_hash("old-admin"), True),
                 ("operator", generate_password_hash("old-operator"), False)],
            )
        self.environment = patch.dict(os.environ, {
            "DATABASE_URL": f"sqlite:///{self.path}",
            "ADMIN_USERNAME": "admin",
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def password_hash(self, username):
        with sqlite3.connect(self.path) as connection:
            return connection.execute(
                'SELECT password_hash FROM "user" WHERE username = ?', (username,)
            ).fetchone()[0]

    def test_password_reset_default_and_named_user(self):
        from tuxtrip_cli import cli

        runner = CliRunner()
        result = runner.invoke(cli, ["user", "set-password"], input="new-admin\nnew-admin\n")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn("new-admin", result.output)
        self.assertTrue(check_password_hash(self.password_hash("admin"), "new-admin"))
        result = runner.invoke(
            cli, ["user", "set-password", "operator"], input="new-operator\nnew-operator\n"
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertTrue(check_password_hash(self.password_hash("operator"), "new-operator"))

    def test_missing_user_and_password_mismatch_do_not_change_database(self):
        from tuxtrip_cli import cli

        runner = CliRunner()
        original = self.password_hash("admin")
        result = runner.invoke(cli, ["user", "set-password", "missing"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("does not exist", result.output)
        result = runner.invoke(cli, ["user", "set-password"], input="one\ntwo\n")
        self.assertNotEqual(result.exit_code, 0)
        self.assertEqual(self.password_hash("admin"), original)


if __name__ == "__main__":
    unittest.main()
