import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fuel_store import FuelStore
from server import fuel


class JournalApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory()
        self.store = FuelStore(Path(self.directory.name) / "journal.sqlite3")
        app = web.Application()
        app["fuel"] = self.store
        app.router.add_get("/api/fuel", fuel)
        app.router.add_post("/api/fuel", fuel)
        app.router.add_put("/api/fuel/{record_id}", fuel)
        app.router.add_delete("/api/fuel/{record_id}", fuel)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.store.close()
        self.directory.cleanup()

    async def test_create_edit_read_delete(self):
        payload = {"date": "2026-10-01", "odometer_km": 1000, "liters": 40, "full_tank": True}
        response = await self.client.post("/api/fuel", json=payload)
        self.assertEqual(201, response.status)
        saved = await response.json()
        response = await self.client.put(f"/api/fuel/{saved['id']}", json={**payload, "liters": 35})
        self.assertEqual(200, response.status)
        response = await self.client.get("/api/fuel")
        self.assertEqual(35, (await response.json())["summary"]["liters"])
        response = await self.client.delete(f"/api/fuel/{saved['id']}")
        self.assertEqual(200, response.status)
        response = await self.client.get("/api/fuel")
        self.assertEqual([], (await response.json())["records"])

    async def test_invalid_and_cross_site_writes_do_not_change_store(self):
        response = await self.client.post("/api/fuel", json={"liters": 10})
        self.assertEqual(400, response.status)
        response = await self.client.post("/api/fuel", json={}, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(403, response.status)
        response = await self.client.post("/api/fuel", data="{}")
        self.assertEqual(415, response.status)
        response = await self.client.delete("/api/fuel/absent")
        self.assertEqual(404, response.status)
        self.assertEqual([], self.store.list())
