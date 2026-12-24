"""Yazma uçlarında API anahtarı ve CORS varsayılanı."""

import random

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.store import TelemetryStore
from simulator.config import SimulationConfig
from simulator.main import post_events

WRITE_PATHS = ["/api/v1/telemetry", "/api/v1/telemetry/batch", "/api/v1/anomalies"]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("CITYMIND_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("CITYMIND_API_KEY", raising=False)
    return TestClient(create_app(TelemetryStore()))


@pytest.mark.parametrize("path", WRITE_PATHS)
def test_key_required_only_when_configured(client, monkeypatch, path):
    assert client.post(path, json={}).status_code == 422
    monkeypatch.setenv("CITYMIND_API_KEY", "test-degeri")
    for headers in ({}, {"X-API-Key": "yanlis"}):
        response = client.post(path, json={}, headers=headers)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert client.post(path, json={}, headers={"X-API-Key": "test-degeri"}).status_code == 422
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize(("origin", "allowed"), [
    ("http://localhost:5173", True), ("http://127.0.0.1:8000", True),
    ("https://example.com", False), ("http://localhost.example.com", False),
])
def test_cors_default_is_local_only(client, origin, allowed):
    response = client.get("/health", headers={"Origin": origin})
    assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)


def test_simulator_sends_configured_key(client, monkeypatch):
    monkeypatch.setenv("CITYMIND_API_KEY", "test-degeri")
    event = {
        "schema_version": "1.0.0", "event_id": "00000000-0000-4000-8000-000000000001",
        "sensor_id": "traffic-1", "zone_id": "zone-a", "sensor_type": "traffic",
        "timestamp": "2026-12-25T00:00:00Z", "location": {"lat": 38.67, "lon": 39.19},
        "metrics": {"congestion_index": 1.0, "avg_speed_kmh": 1.0, "vehicle_count": 1},
    }
    assert post_events(client, "http://testserver/api/v1/telemetry", [event], SimulationConfig(), random.Random(0))
