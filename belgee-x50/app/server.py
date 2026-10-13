#!/usr/bin/env python3
"""Home Assistant Ingress application with a local ownership journal."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType, web

from model import project_states
from trajectory_store import TrajectoryStore
from fuel_store import FuelStore, summarize
from mileage import summarize_history

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
HA_API = os.environ.get("X50_HA_API", "http://supervisor/core/api").rstrip("/")
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
REFRESH_SECONDS = max(1, min(30, int(os.environ.get("X50_REFRESH_SECONDS", "2"))))
LOG = logging.getLogger("belgee_x50.control_center")


class StateSource:
    """Fetch and cache Home Assistant state through the Supervisor API."""

    def __init__(self, trajectories: TrajectoryStore) -> None:
        self.session: ClientSession | None = None
        self.state: dict[str, Any] = project_states([])
        self.error: str | None = "waiting for Home Assistant"
        self.trajectories = trajectories
        self.registry: list[dict[str, Any]] = []
        self.registry_checked = 0.0
        self.update_lock = asyncio.Lock()
        self.history_lock = asyncio.Lock()
        self.history_cache: dict = {}

    async def refresh_registry(self) -> None:
        if time.monotonic() - self.registry_checked < 60:
            return
        self.registry_checked = time.monotonic()
        assert self.session
        url = HA_API.replace("http://", "ws://", 1).replace("https://", "wss://", 1) + "/websocket"
        try:
            async with self.session.ws_connect(url) as socket:
                await socket.receive_json(timeout=8)
                await socket.send_json({"type": "auth", "access_token": SUPERVISOR_TOKEN})
                if (await socket.receive_json(timeout=8)).get("type") != "auth_ok":
                    return
                await socket.send_json({"id": 1, "type": "config/entity_registry/list"})
                result = await socket.receive_json(timeout=8)
                if result.get("success") and isinstance(result.get("result"), list):
                    self.registry = result["result"]
        except (ClientError, asyncio.TimeoutError, ValueError, RuntimeError):
            pass  # Legacy IDs still work if registry access is unavailable.

    async def start(self) -> None:
        self.session = ClientSession(timeout=ClientTimeout(total=8))

    async def close(self) -> None:
        if self.session:
            await self.session.close()

    async def update(self) -> dict[str, Any]:
        async with self.update_lock:
            return await self._update()

    async def _update(self) -> dict[str, Any]:
        assert self.session
        headers = {"Authorization": f"Bearer {SUPERVISOR_TOKEN}"}
        try:
            async with self.session.get(f"{HA_API}/states", headers=headers) as response:
                if response.status != 200:
                    raise RuntimeError(f"Home Assistant returned HTTP {response.status}")
                payload = await response.json()
                if not isinstance(payload, list):
                    raise RuntimeError("Home Assistant state response is not a list")
            await self.refresh_registry()
            self.state = project_states(payload, self.registry)
            self.error = None
        except (ClientError, asyncio.TimeoutError, RuntimeError, ValueError) as error:
            self.error = str(error)
            self.state = {**self.state, "available": False}
        return {**self.state, "error": self.error, "trajectories": self.trajectories.list()}


async def index(_: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC / "index.html")


async def asset(request: web.Request) -> web.FileResponse:
    filename = request.match_info["filename"]
    if filename not in {"app.js", "styles.css"}:
        raise web.HTTPNotFound()
    return web.FileResponse(STATIC / filename)


async def health(request: web.Request) -> web.Response:
    source: StateSource = request.app["source"]
    return web.json_response(
        {
            "status": "ok",
            "service": "belgee-x50-control-center",
            "version": "0.3.0",
            "ha_connected": source.error is None,
            "mode": "vehicle-read-only, local-journal",
        }
    )


async def state(request: web.Request) -> web.Response:
    source: StateSource = request.app["source"]
    return web.json_response(await source.update())


async def mileage(request: web.Request) -> web.Response:
    source: StateSource = request.app["source"]
    try:
        days = int(request.query.get("days", "30"))
        if days not in (7, 30, 90):
            raise ValueError
    except ValueError:
        return web.json_response({"error": "Выберите 7, 30 или 90 дней"}, status=400)
    async with source.history_lock:
        await source.update()
        entity_id = source.state["vehicle"].get("odometer_entity_id")
        if not entity_id:
            return web.json_response({"error": "Датчик одометра не найден в HA", "days": []})
        cached = source.history_cache.get((days, entity_id))
        if cached and time.monotonic() - cached[0] < 60:
            return web.json_response(cached[1])
        assert source.session
        headers = {"Authorization": f"Bearer {SUPERVISOR_TOKEN}"}
        try:
            async with source.session.get(f"{HA_API}/config", headers=headers) as response:
                response.raise_for_status()
                config = await response.json()
            zone = ZoneInfo(config.get("time_zone", "UTC"))
            end = datetime.now(zone)
            start = (end - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
            params = {"filter_entity_id": entity_id, "end_time": end.astimezone(timezone.utc).isoformat(),
                      "minimal_response": "", "no_attributes": ""}
            async with source.session.get(
                f"{HA_API}/history/period/{start.astimezone(timezone.utc).isoformat()}",
                headers=headers, params=params,
            ) as response:
                response.raise_for_status()
                payload = await response.json()
            if not isinstance(payload, list) or any(not isinstance(group, list) for group in payload):
                raise ValueError("Invalid history response")
            rows = [row for group in payload for row in group if isinstance(row, dict)]
            result = {**summarize_history(rows, start, end), "timezone": str(zone),
                      "from": start.isoformat(), "to": end.isoformat(), "error": None}
            source.history_cache[(days, entity_id)] = (time.monotonic(), result)
            return web.json_response(result)
        except (ClientError, asyncio.TimeoutError, ValueError, KeyError):
            return web.json_response({"error": "История HA недоступна. Проверьте Recorder и журнал дополнения", "days": []}, status=502)


async def fuel(request: web.Request) -> web.Response:
    store: FuelStore = request.app["fuel"]
    if request.method == "GET":
        records = store.list()
        return web.json_response({"records": records, "summary": summarize(records)})
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        raise web.HTTPForbidden()
    record_id = request.match_info.get("record_id")
    try:
        if request.method == "DELETE":
            if not store.delete(record_id):
                raise KeyError(record_id)
            return web.json_response({"deleted": True})
        if request.content_type != "application/json":
            return web.json_response({"error": "Ожидается JSON"}, status=415)
        record = store.save(await request.json(), record_id)
        return web.json_response(record, status=201 if request.method == "POST" else 200)
    except ValueError as error:
        return web.json_response({"error": str(error)}, status=400)
    except KeyError:
        return web.json_response({"error": "Заправка не найдена"}, status=404)

async def trajectories_endpoint(request: web.Request) -> web.Response:
    return web.json_response({"trajectories": request.app["trajectories"].list()})

async def trajectory(request: web.Request) -> web.Response:
    payload = request.app["trajectories"].get(request.match_info["trajectory_id"])
    if payload is None: raise web.HTTPNotFound()
    return web.json_response(payload)


async def websocket(request: web.Request) -> web.WebSocketResponse:
    source: StateSource = request.app["source"]
    socket = web.WebSocketResponse(heartbeat=20)
    await socket.prepare(request)
    previous = ""
    try:
        while not socket.closed:
            payload = await source.update()
            encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            digest = hashlib.sha256(encoded.encode()).hexdigest()
            if digest != previous:
                await socket.send_str(encoded)
                previous = digest
            try:
                message = await asyncio.wait_for(socket.receive(), REFRESH_SECONDS)
                if message.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR):
                    break
            except asyncio.TimeoutError:
                pass
    finally:
        await socket.close()
    return socket


async def create_app() -> web.Application:
    app = web.Application()
    trajectories = TrajectoryStore(HA_API, SUPERVISOR_TOKEN)
    await trajectories.start()
    source = StateSource(trajectories)
    await source.start()
    app["source"] = source
    app["trajectories"] = trajectories
    store = FuelStore(Path(os.environ.get("X50_DATA_DIR", "/data")) / "ownership.sqlite3")
    app["fuel"] = store
    async def close_store(_: web.Application) -> None:
        store.close()
    app.on_cleanup.append(close_store)
    app.on_cleanup.append(lambda _: source.close())
    app.on_cleanup.append(lambda _: trajectories.close())
    app.router.add_get("/", index)
    app.router.add_get("/index.html", index)
    app.router.add_get("/assets/{filename}", asset)
    app.router.add_get("/api/health", health)
    app.router.add_get("/api/state", state)
    app.router.add_get("/api/mileage", mileage)
    app.router.add_get("/api/fuel", fuel)
    app.router.add_post("/api/fuel", fuel)
    app.router.add_put("/api/fuel/{record_id}", fuel)
    app.router.add_delete("/api/fuel/{record_id}", fuel)
    app.router.add_get("/api/trajectories", trajectories_endpoint)
    app.router.add_get("/api/trajectories/{trajectory_id}", trajectory)
    app.router.add_get("/api/ws", websocket)
    return app


def main() -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    web.run_app(create_app(), host="0.0.0.0", port=8099, print=None)


if __name__ == "__main__":
    main()
