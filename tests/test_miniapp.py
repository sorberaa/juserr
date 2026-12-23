import hashlib
import hmac
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import database
from config import BOT_TOKEN
from miniapp_server import create_web_app, verify_init_data


class MiniAppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        database.DB_PATH = Path(self.tempdir.name) / "miniapp.db"
        database.init_db()
        self.client = TestClient(TestServer(create_web_app("test_bot")))
        await self.client.start_server()
        self.user_id = int(time.time_ns() % 1_000_000_000) + 10_000_000_000
        self.init_data = self.signed_init_data(self.user_id)
        self.auth = {"Authorization": f"tma {self.init_data}"}

    async def asyncTearDown(self):
        await self.client.close()
        self.tempdir.cleanup()

    @staticmethod
    def signed_init_data(user_id):
        values = {
            "auth_date": str(int(time.time())),
            "user": json.dumps(
                {"id": user_id, "first_name": "Test", "username": "test_user"},
                separators=(",", ":"),
            ),
        }
        data_check_string = "\n".join(
            f"{key}={value}" for key, value in sorted(values.items())
        )
        secret_key = hmac.new(
            b"WebAppData",
            BOT_TOKEN.encode(),
            hashlib.sha256,
        ).digest()
        values["hash"] = hmac.new(
            secret_key,
            data_check_string.encode(),
            hashlib.sha256,
        ).hexdigest()
        return urlencode(values)

    async def test_bootstrap_requires_valid_telegram_init_data(self):
        response = await self.client.get("/api/bootstrap")
        self.assertEqual(response.status, 401)

        response = await self.client.get("/api/bootstrap", headers=self.auth)
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["user"]["id"], self.user_id)
        self.assertEqual(payload["bot_username"], "test_bot")

    async def test_static_miniapp_assets_are_served(self):
        response = await self.client.get("/")
        self.assertEqual(response.status, 200)
        self.assertIn("JUSERR", await response.text())

        response = await self.client.get("/assets/styles.css")
        self.assertEqual(response.status, 200)
        self.assertIn("--green", await response.text())

        response = await self.client.get("/assets/app.js")
        self.assertEqual(response.status, 200)
        self.assertIn("function renderClicker", await response.text())

    async def test_admin_api_is_restricted_to_configured_admins(self):
        response = await self.client.get("/api/admin", headers=self.auth)
        self.assertEqual(response.status, 403)

        admin_id = self.user_id + 1
        admin_auth = {
            "Authorization": f"tma {self.signed_init_data(admin_id)}"
        }
        with patch("database.ADMIN_IDS", {admin_id}):
            response = await self.client.get("/api/admin", headers=admin_auth)
        self.assertEqual(response.status, 200)

    async def test_root_admin_can_add_admin_but_admin_cannot_promote(self):
        root_id = self.user_id + 1
        new_admin_id = self.user_id + 2
        root_auth = {
            "Authorization": f"tma {self.signed_init_data(root_id)}"
        }
        new_admin_auth = {
            "Authorization": f"tma {self.signed_init_data(new_admin_id)}"
        }

        with patch("database.ADMIN_IDS", {root_id}):
            response = await self.client.post(
                "/api/admin/admins",
                headers=self.auth,
                json={"user_id": new_admin_id},
            )
            self.assertEqual(response.status, 403)

            response = await self.client.post(
                "/api/admin/admins",
                headers=root_auth,
                json={"user_id": new_admin_id},
            )
            self.assertEqual(response.status, 201)
            self.assertTrue(database.is_admin(new_admin_id))

            response = await self.client.get("/api/admin", headers=root_auth)
            self.assertEqual(response.status, 200)
            payload = await response.json()
            self.assertEqual(payload["admins"], sorted([root_id, new_admin_id]))
            self.assertTrue(payload["can_manage_admins"])

            response = await self.client.get("/api/admin", headers=new_admin_auth)
            self.assertEqual(response.status, 200)
            payload = await response.json()
            self.assertFalse(payload["can_manage_admins"])

            response = await self.client.get("/api/bootstrap", headers=new_admin_auth)
            self.assertEqual(response.status, 200)
            payload = await response.json()
            self.assertTrue(payload["is_admin"])

            response = await self.client.post(
                "/api/admin/admins",
                headers=new_admin_auth,
                json={"user_id": self.user_id + 3},
            )
            self.assertEqual(response.status, 403)

            response = await self.client.post(
                "/api/admin/admins",
                headers=root_auth,
                json={"user_id": new_admin_id},
            )
            self.assertEqual(response.status, 409)

    async def test_tap_endpoint_limits_each_user_to_12_per_second(self):
        statuses = []
        for _ in range(13):
            response = await self.client.post("/api/tap", headers=self.auth)
            statuses.append(response.status)
            await response.read()

        self.assertEqual(statuses[:12], [200] * 12)
        self.assertEqual(statuses[12], 429)

    def test_tampered_init_data_is_rejected(self):
        tampered = self.init_data.replace("Test", "Evil")
        with self.assertRaises(web.HTTPUnauthorized):
            verify_init_data(tampered)


if __name__ == "__main__":
    unittest.main()
