"""Ekran dosyaları backend üzerinden sunulmalı ve gerekli atıfları taşımalı."""

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.store import TelemetryStore


def test_dashboard_is_served_with_attribution_and_demand_notice():
    with TestClient(create_app(TelemetryStore())) as client:
        page = client.get("/dashboard/")
        assert page.status_code == 200
        assert "Trafik talebi sentetiktir" in page.text
        for name in ("app.js", "logic.js", "style.css"):
            assert client.get(f"/dashboard/{name}").status_code == 200
        assert "OpenStreetMap contributors" in client.get("/dashboard/app.js").text
