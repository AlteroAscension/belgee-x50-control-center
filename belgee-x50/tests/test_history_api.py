from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from server import StateSource, mileage


class EmptyTrajectories:
    def list(self):
        return []


class HistoryApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        async def states(request):
            return web.json_response([{"entity_id": "sensor.renamed", "state": "25030",
                                       "attributes": {}, "last_updated": datetime.now().astimezone().isoformat()}])
        async def config(request):
            return web.json_response({"time_zone": "Europe/Moscow"})
        async def registry(request):
            socket = web.WebSocketResponse()
            await socket.prepare(request)
            await socket.send_json({"type": "auth_required"})
            await socket.receive_json()
            await socket.send_json({"type": "auth_ok"})
            command = await socket.receive_json()
            self.assertEqual("config/entity_registry/list", command["type"])
            await socket.send_json({"id": 1, "type": "result", "success": True, "result": [
                {"platform": "belgee_x50", "entity_id": "sensor.renamed", "unique_id": "car_vehicle_odometer_km"}]})
            await socket.close()
            return socket
        async def history(request):
            self.calls.append(dict(request.query))
            now = datetime.now().astimezone() - timedelta(seconds=1)
            return web.json_response([[{"state": "25000", "last_changed": (now - timedelta(hours=2)).isoformat()},
                                       {"state": "25030", "last_changed": now.isoformat()}]])
        ha = web.Application()
        ha.router.add_get("/api/states", states)
        ha.router.add_get("/api/config", config)
        ha.router.add_get("/api/websocket", registry)
        ha.router.add_get("/api/history/period/{timestamp}", history)
        self.ha = TestServer(ha)
        await self.ha.start_server()
        self.settings = patch("server.HA_API", str(self.ha.make_url("/api")))
        self.settings.start()
        self.source = StateSource(EmptyTrajectories())
        await self.source.start()
        app = web.Application()
        app["source"] = self.source
        app.router.add_get("/api/mileage", mileage)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        await self.source.close()
        self.settings.stop()
        await self.ha.close()

    async def test_real_state_registry_history_flow_and_cache(self):
        response = await self.client.get("/api/mileage?days=30")
        self.assertEqual(200, response.status)
        data = await response.json()
        self.assertEqual("Europe/Moscow", data["timezone"])
        self.assertEqual(30, data["distance_km"])
        self.assertEqual(30, len(data["days"]))
        self.assertEqual("sensor.renamed", self.calls[0]["filter_entity_id"])
        await self.client.get("/api/mileage?days=30")
        self.assertEqual(1, len(self.calls))
        response = await self.client.get("/api/mileage?days=9999")
        self.assertEqual(400, response.status)
