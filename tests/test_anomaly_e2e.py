"""Simülatör CLI -> gerçek HTTP sunucusu -> anomali listesi."""

import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from backend.main import create_app
from backend.store import TelemetryStore
from simulator.main import run_cli


@pytest.fixture
def server():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{listener.getsockname()[1]}"
    instance = uvicorn.Server(uvicorn.Config(create_app(TelemetryStore()), log_level="warning"))
    thread = threading.Thread(target=instance.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not instance.started:
        assert thread.is_alive() and time.monotonic() < deadline, "Sunucu başlamadı."
        time.sleep(0.02)
    yield url
    instance.should_exit = True
    thread.join(timeout=10)
    listener.close()


@pytest.mark.parametrize("path", ["/api/v1/telemetry", "/api/v1/telemetry/batch"])
def test_simulator_anomalies_reach_the_list_once(server, capsys, path):
    command = [
        "--ticks", "40", "--interval", "0", "--seed", "42",
        "--start-timestamp", "2026-12-20T09:00:00Z", "--endpoint", server + path,
    ]
    assert run_cli(command) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    sent = {event["event_id"] for event in events}
    injected = {event["event_id"] for event in events if event["is_injected_anomaly"]}

    listing = httpx.get(server + "/api/v1/anomalies", params={"limit": 1000}).json()
    detected = {record["event_id"] for record in listing["items"]}
    assert injected and detected <= sent
    assert detected & injected
    assert all(record["is_anomaly"] for record in listing["items"])

    # Aynı komut aynı olay kimliklerini yeniden gönderir.
    assert run_cli(command) == 0
    again = httpx.get(server + "/api/v1/anomalies", params={"limit": 1000}).json()
    assert again == listing
