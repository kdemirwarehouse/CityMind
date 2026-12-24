"""Telemetri ve anomalilerin SQLite kaydı (ADR-0011). Kilitleme çağıranındır."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path

from backend.schemas import AnomalyRecord, TelemetryEvent


class SqliteLog:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # İstekler farklı iş parçacıklarından gelir; erişimi deponun kilidi sıraya sokar.
        self._db = sqlite3.connect(path, check_same_thread=False)
        with self._db:
            self._db.execute("CREATE TABLE IF NOT EXISTS telemetry (event_id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS anomalies (event_id TEXT NOT NULL, metric_name TEXT NOT NULL,"
                " body TEXT NOT NULL, PRIMARY KEY (event_id, metric_name))"
            )

    def add_events(self, events: Sequence[TelemetryEvent]) -> list[TelemetryEvent]:
        """Tek işlemde yazar; yalnızca ilk kez görülen olayları döndürür."""
        with self._db:
            return [
                event for event in events
                if self._db.execute(
                    "INSERT OR IGNORE INTO telemetry VALUES (?, ?)", (event.event_id, event.model_dump_json())
                ).rowcount
            ]

    def add_anomaly(self, record: AnomalyRecord) -> AnomalyRecord:
        """Kaydı yazar; aynı anahtar varsa ilk kaydı döndürür."""
        key = (record.event_id, record.metric_name)
        with self._db:
            if self._db.execute(
                "INSERT OR IGNORE INTO anomalies VALUES (?, ?, ?)", (*key, record.model_dump_json())
            ).rowcount:
                return record
        row = self._db.execute("SELECT body FROM anomalies WHERE event_id = ? AND metric_name = ?", key).fetchone()
        return AnomalyRecord.model_validate_json(row[0])

    def latest_events(self, limit: int) -> list[TelemetryEvent]:
        """Son `limit` olay, eklenme sırasıyla."""
        rows = self._db.execute("SELECT body FROM telemetry ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        return [TelemetryEvent.model_validate_json(body) for (body,) in reversed(rows)]

    def latest_anomalies(self, limit: int) -> list[AnomalyRecord]:
        rows = self._db.execute("SELECT body FROM anomalies ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        return [AnomalyRecord.model_validate_json(body) for (body,) in reversed(rows)]

    def clear(self) -> None:
        with self._db:
            self._db.execute("DELETE FROM telemetry")
            self._db.execute("DELETE FROM anomalies")

    def close(self) -> None:
        self._db.close()
