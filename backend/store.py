"""CityMind Backend için thread-safe, sınırlı kapasiteli bellek içi veri deposu.

`collections.deque(maxlen=...)` tabanlı halka tamponlar ve `threading.Lock`
kullanarak eşzamanlı okuma/yazma güvenliği, O(1) idempotency kontrolü ve
sınırlı bellek tüketimi sağlar.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

from backend.persistence import SqliteLog
from backend.schemas import (
    AirQualityMetrics,
    AirQualityTypeStats,
    AnomaliesBySeverity,
    AnomalyRecord,
    DashboardSummaryResponse,
    EnergyMetrics,
    EnergyTypeStats,
    IngestResponse,
    MapAlert,
    MapAlertsResponse,
    MapTrafficReading,
    MapTrafficResponse,
    SensorType,
    SensorTypeStats,
    Severity,
    TelemetryEvent,
    TrafficMetrics,
    TrafficTypeStats,
    ZoneSummary,
    parse_utc_timestamp,
    utc_now_iso,
)
from ml import StreamingAnomalyDetector

logger = logging.getLogger("citymind.backend")

SEVERITY_RANK: dict[Severity, int] = {
    "none": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


class TelemetryStore:
    """Telemetri olayları ve anomali kayıtları için thread-safe halka tampon deposu."""

    def __init__(
        self,
        max_telemetry: int = 10_000,
        max_anomalies: int = 5_000,
        detector: StreamingAnomalyDetector | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        if max_telemetry < 1:
            raise ValueError("max_telemetry en az 1 olmalıdır.")
        if max_anomalies < 1:
            raise ValueError("max_anomalies en az 1 olmalıdır.")

        self._max_telemetry = max_telemetry
        self._max_anomalies = max_anomalies
        self._lock = threading.Lock()
        # Alımı sıraya sokar: dedektör olayları geliş sırasıyla görür (ADR-0005).
        # Okumalar bu kilidi beklemez.
        self._ingest_lock = threading.Lock()
        self._detector = detector if detector is not None else StreamingAnomalyDetector()

        self._telemetry_buffer: deque[TelemetryEvent] = deque(maxlen=max_telemetry)
        self._telemetry_by_id: dict[str, TelemetryEvent] = {}

        self._anomaly_buffer: deque[AnomalyRecord] = deque(maxlen=max_anomalies)
        self._anomalies_by_key: dict[tuple[str, str], AnomalyRecord] = {}

        self._db = SqliteLog(db_path) if db_path else None
        if self._db:
            self._restore()

    def _restore(self) -> None:
        """Dosyadaki son kayıtları belleğe alır ve dedektör pencerelerini kurar (ADR-0011)."""
        for event in self._db.latest_events(self._max_telemetry):
            self._insert_telemetry_unlocked(event)
            try:
                self._detector.evaluate_event(event.model_dump())  # sonuçlar zaten kayıtlı
            except Exception:
                logger.exception("Dedektör ısıtma başarısız: event_id=%s", event.event_id)
        for record in self._db.latest_anomalies(self._max_anomalies):
            self._anomaly_buffer.append(record)
            self._anomalies_by_key[(record.event_id, record.metric_name)] = record

    def close(self) -> None:
        if self._db:
            self._db.close()

    @property
    def max_telemetry(self) -> int:
        """Telemetri halka tamponunun maksimum kapasitesi."""
        return self._max_telemetry

    @property
    def max_anomalies(self) -> int:
        """Anomali halka tamponunun maksimum kapasitesi."""
        return self._max_anomalies

    def get_counts(self) -> tuple[int, int]:
        """Depodaki aktif (telemetri_sayısı, pozitif_anomali_sayısı) çiftini döndürür."""
        with self._lock:
            telemetry_count = len(self._telemetry_buffer)
            anomaly_count = sum(1 for rec in self._anomaly_buffer if rec.is_anomaly)
            return telemetry_count, anomaly_count

    def _insert_telemetry_unlocked(self, event: TelemetryEvent) -> bool:
        """Kilit altında çağrılır; olay yeni ise halka tampona ekler ve True döndürür."""
        if event.event_id in self._telemetry_by_id:
            return False

        if len(self._telemetry_buffer) == self._max_telemetry:
            evicted = self._telemetry_buffer.popleft()
            self._telemetry_by_id.pop(evicted.event_id, None)

        self._telemetry_buffer.append(event)
        self._telemetry_by_id[event.event_id] = event
        return True

    def add_telemetry(self, event: TelemetryEvent) -> IngestResponse:
        """Tekil telemetri olayını idempotent biçimde saklar ve yeniyse değerlendirir."""
        return self.add_telemetry_batch((event,))

    def add_telemetry_batch(self, events: Sequence[TelemetryEvent]) -> IngestResponse:
        """Olayları atomik ve idempotent saklar, yalnızca yeni olanları değerlendirir."""
        with self._ingest_lock:
            with self._lock:
                if self._db:  # önce dosya: yazılamazsa bellek değişmez
                    events = self._db.add_events(events)
                accepted = [event for event in events if self._insert_telemetry_unlocked(event)]
                response = IngestResponse(
                    accepted=len(accepted),
                    event_ids=[event.event_id for event in accepted],
                    total_stored=len(self._telemetry_buffer),
                )
            for event in accepted:
                self._detect_anomalies(event)
        return response

    def _detect_anomalies(self, event: TelemetryEvent) -> None:
        """Anomali sonuçlarını saklar. Dedektör hatası alımı bozmaz."""
        try:
            for result in self._detector.evaluate_event(event.model_dump()):
                if result.is_anomaly:
                    self.add_anomaly(AnomalyRecord(**result.model_dump()))
        except Exception:
            logger.exception("Anomali değerlendirmesi başarısız: event_id=%s", event.event_id)

    def get_latest_telemetry(
        self,
        zone_id: str | None = None,
        sensor_type: SensorType | None = None,
        limit: int = 100,
    ) -> list[TelemetryEvent]:
        """Filtrelenmiş en son telemetri olaylarını `timestamp` azalan sırada döndürür."""
        if limit < 1:
            raise ValueError("limit en az 1 olmalıdır.")

        with self._lock:
            filtered = [
                ev
                for ev in self._telemetry_buffer
                if (zone_id is None or ev.zone_id == zone_id)
                and (sensor_type is None or ev.sensor_type == sensor_type)
            ]

        # Eşit zaman damgalarında son eklenen kaydın önce gelmesi için indeksle sırala
        indexed = list(enumerate(filtered))
        indexed.sort(
            key=lambda pair: (parse_utc_timestamp(pair[1].timestamp), pair[0]),
            reverse=True,
        )
        return [pair[1] for pair in indexed[:limit]]

    def add_anomaly(self, record: AnomalyRecord) -> AnomalyRecord:
        """Anomali kaydını `(event_id, metric_name)` anahtarıyla idempotent biçimde saklar."""
        key = (record.event_id, record.metric_name)
        with self._lock:
            existing = self._anomalies_by_key.get(key)
            if existing is not None:
                return existing

            if self._db:
                stored = self._db.add_anomaly(record)
                if stored is not record:
                    return stored

            if len(self._anomaly_buffer) == self._max_anomalies:
                evicted = self._anomaly_buffer.popleft()
                self._anomalies_by_key.pop(
                    (evicted.event_id, evicted.metric_name), None
                )

            self._anomaly_buffer.append(record)
            self._anomalies_by_key[key] = record
            return record

    def get_anomalies(
        self,
        zone_id: str | None = None,
        sensor_type: SensorType | None = None,
        severity: Severity | None = None,
        limit: int = 100,
    ) -> list[AnomalyRecord]:
        """Filtrelenmiş anomali kayıtlarını `detected_at` azalan sırada döndürür."""
        if limit < 1:
            raise ValueError("limit en az 1 olmalıdır.")

        with self._lock:
            filtered = [
                rec
                for rec in self._anomaly_buffer
                if (zone_id is None or rec.zone_id == zone_id)
                and (sensor_type is None or rec.sensor_type == sensor_type)
                and (severity is None or rec.severity == severity)
            ]

        indexed = list(enumerate(filtered))
        indexed.sort(
            key=lambda pair: (parse_utc_timestamp(pair[1].detected_at), pair[0]),
            reverse=True,
        )
        return [pair[1] for pair in indexed[:limit]]

    def get_map_traffic(self, zone_id: str | None = None, max_age_seconds: int = 0) -> MapTrafficResponse:
        """Sensör başına son trafik ölçümü. Yaş, aynı bölgenin en yeni olayına göredir (ADR-0007)."""
        with self._lock:
            traffic = [
                (parse_utc_timestamp(event.timestamp), event)
                for event in self._telemetry_buffer
                if event.sensor_type == "traffic" and (zone_id is None or event.zone_id == zone_id)
            ]
        latest = {}
        for moment, event in sorted(traffic, key=lambda pair: pair[0]):
            latest[event.sensor_id] = (moment, event)
        newest = max(latest.values(), key=lambda pair: pair[0], default=None)
        # Kaynakların saati farklıdır; bir bölgenin yeni verisi ötekini gizlememeli.
        newest_in_zone = {}
        for moment, event in latest.values():
            newest_in_zone[event.zone_id] = max(moment, newest_in_zone.get(event.zone_id, moment))
        window = timedelta(seconds=max_age_seconds)
        current = sorted(
            (event for moment, event in latest.values() if moment >= newest_in_zone[event.zone_id] - window),
            key=lambda event: event.sensor_id,
        )
        vehicles = sum(event.metrics.vehicle_count for event in current)
        return MapTrafficResponse(
            latest_timestamp=newest[1].timestamp if newest else None,
            sensor_count=len(current),
            vehicle_count=vehicles,
            avg_speed_kmh=(
                round(sum(e.metrics.avg_speed_kmh * e.metrics.vehicle_count for e in current) / vehicles, 2)
                if vehicles else None
            ),
            avg_congestion_index=(
                round(sum(e.metrics.congestion_index for e in current) / len(current), 2)
                if current else None
            ),
            items=[
                MapTrafficReading(
                    sensor_id=e.sensor_id, zone_id=e.zone_id, timestamp=e.timestamp,
                    location=e.location, metrics=e.metrics,
                )
                for e in current
            ],
        )

    def get_map_alerts(self, limit: int = 100) -> MapAlertsResponse:
        """Olayı hâlâ bellekte olan anomalileri konumlarıyla döndürür."""
        records = self.get_anomalies(limit=self._max_anomalies)
        with self._lock:
            events = {r.event_id: self._telemetry_by_id.get(r.event_id) for r in records}
        items = [
            MapAlert(anomaly=r, location=events[r.event_id].location)
            for r in records if r.is_anomaly and events[r.event_id] is not None
        ][:limit]
        return MapAlertsResponse(items=items, count=len(items))

    def get_zone_metric_averages(self) -> dict[str, dict[str, float | None]]:
        """Her bölge için sensörlerin en güncel ölçümlerine dayalı metrik ortalamalarını hesaplar."""
        with self._lock:
            telemetry_snapshot = list(self._telemetry_buffer)

        # Her (zone_id, sensor_id) çifti için kronolojik olarak en son olayı seç
        latest_by_sensor: dict[tuple[str, str], TelemetryEvent] = {}
        for ev in telemetry_snapshot:
            key = (ev.zone_id, ev.sensor_id)
            prev = latest_by_sensor.get(key)
            if prev is None or parse_utc_timestamp(ev.timestamp) >= parse_utc_timestamp(
                prev.timestamp
            ):
                latest_by_sensor[key] = ev

        events_by_zone: dict[str, list[TelemetryEvent]] = {}
        for (z_id, _), ev in latest_by_sensor.items():
            events_by_zone.setdefault(z_id, []).append(ev)

        result: dict[str, dict[str, float | None]] = {}
        for z_id in sorted(events_by_zone.keys()):
            z_events = events_by_zone[z_id]
            traffic_m = [
                e.metrics for e in z_events if isinstance(e.metrics, TrafficMetrics)
            ]
            air_m = [
                e.metrics for e in z_events if isinstance(e.metrics, AirQualityMetrics)
            ]
            energy_m = [
                e.metrics for e in z_events if isinstance(e.metrics, EnergyMetrics)
            ]

            result[z_id] = {
                "avg_congestion_index": (
                    round(
                        sum(m.congestion_index for m in traffic_m) / len(traffic_m), 2
                    )
                    if traffic_m
                    else None
                ),
                "avg_speed_kmh": (
                    round(sum(m.avg_speed_kmh for m in traffic_m) / len(traffic_m), 2)
                    if traffic_m
                    else None
                ),
                "avg_pm25_ug_m3": (
                    round(sum(m.pm25_ug_m3 for m in air_m) / len(air_m), 2)
                    if air_m
                    else None
                ),
                "avg_aqi": (
                    round(sum(m.aqi for m in air_m) / len(air_m), 2)
                    if air_m
                    else None
                ),
                "avg_load_kw": (
                    round(sum(m.load_kw for m in energy_m) / len(energy_m), 2)
                    if energy_m
                    else None
                ),
                "avg_renewable_ratio": (
                    round(
                        sum(m.renewable_ratio for m in energy_m) / len(energy_m), 4
                    )
                    if energy_m
                    else None
                ),
            }

        return result

    def get_dashboard_summary(
        self, recent_anomaly_limit: int = 10
    ) -> DashboardSummaryResponse:
        """Harita ve KPI kartları için kontrat uyumlu genel dashboard özetini hesaplar."""
        with self._lock:
            telemetry_snapshot = list(self._telemetry_buffer)
            anomaly_snapshot = list(self._anomaly_buffer)

        total_events = len(telemetry_snapshot)
        active_sensors = len({ev.sensor_id for ev in telemetry_snapshot})

        severity_counts: dict[Severity, int] = {
            "none": 0,
            "low": 0,
            "medium": 0,
            "high": 0,
            "critical": 0,
        }
        positive_anomalies: list[AnomalyRecord] = []
        for rec in anomaly_snapshot:
            severity_counts[rec.severity] += 1
            if rec.is_anomaly:
                positive_anomalies.append(rec)

        total_anomalies = len(positive_anomalies)

        # Sensör tipi bazlı toplulaştırılmış istatistikler
        traffic_events = [
            ev for ev in telemetry_snapshot if isinstance(ev.metrics, TrafficMetrics)
        ]
        air_events = [
            ev for ev in telemetry_snapshot if isinstance(ev.metrics, AirQualityMetrics)
        ]
        energy_events = [
            ev for ev in telemetry_snapshot if isinstance(ev.metrics, EnergyMetrics)
        ]

        traffic_stats = TrafficTypeStats(
            event_count=len(traffic_events),
            sensor_count=len({ev.sensor_id for ev in traffic_events}),
            avg_congestion_index=(
                round(
                    sum(
                        ev.metrics.congestion_index
                        for ev in traffic_events
                        if isinstance(ev.metrics, TrafficMetrics)
                    )
                    / len(traffic_events),
                    2,
                )
                if traffic_events
                else None
            ),
            avg_speed_kmh=(
                round(
                    sum(
                        ev.metrics.avg_speed_kmh
                        for ev in traffic_events
                        if isinstance(ev.metrics, TrafficMetrics)
                    )
                    / len(traffic_events),
                    2,
                )
                if traffic_events
                else None
            ),
        )

        air_stats = AirQualityTypeStats(
            event_count=len(air_events),
            sensor_count=len({ev.sensor_id for ev in air_events}),
            avg_pm25_ug_m3=(
                round(
                    sum(
                        ev.metrics.pm25_ug_m3
                        for ev in air_events
                        if isinstance(ev.metrics, AirQualityMetrics)
                    )
                    / len(air_events),
                    2,
                )
                if air_events
                else None
            ),
            avg_aqi=(
                round(
                    sum(
                        ev.metrics.aqi
                        for ev in air_events
                        if isinstance(ev.metrics, AirQualityMetrics)
                    )
                    / len(air_events),
                    2,
                )
                if air_events
                else None
            ),
        )

        energy_stats = EnergyTypeStats(
            event_count=len(energy_events),
            sensor_count=len({ev.sensor_id for ev in energy_events}),
            avg_load_kw=(
                round(
                    sum(
                        ev.metrics.load_kw
                        for ev in energy_events
                        if isinstance(ev.metrics, EnergyMetrics)
                    )
                    / len(energy_events),
                    2,
                )
                if energy_events
                else None
            ),
            avg_renewable_ratio=(
                round(
                    sum(
                        ev.metrics.renewable_ratio
                        for ev in energy_events
                        if isinstance(ev.metrics, EnergyMetrics)
                    )
                    / len(energy_events),
                    4,
                )
                if energy_events
                else None
            ),
        )

        # Bölge bazlı özet hesaplamaları
        all_zone_ids = sorted(
            {ev.zone_id for ev in telemetry_snapshot}
            | {rec.zone_id for rec in anomaly_snapshot}
        )

        zone_events_map: dict[str, list[TelemetryEvent]] = {
            z_id: [] for z_id in all_zone_ids
        }
        for ev in telemetry_snapshot:
            zone_events_map[ev.zone_id].append(ev)

        zone_anomalies_map: dict[str, list[AnomalyRecord]] = {
            z_id: [] for z_id in all_zone_ids
        }
        for rec in anomaly_snapshot:
            zone_anomalies_map[rec.zone_id].append(rec)

        zone_summaries: list[ZoneSummary] = []
        for z_id in all_zone_ids:
            z_events = zone_events_map[z_id]
            z_anoms = zone_anomalies_map[z_id]
            z_positive_anoms = [rec for rec in z_anoms if rec.is_anomaly]

            z_sensors = {ev.sensor_id for ev in z_events} | {
                rec.sensor_id for rec in z_anoms
            }

            max_sev: Severity = "none"
            for rec in z_positive_anoms:
                if SEVERITY_RANK[rec.severity] > SEVERITY_RANK[max_sev]:
                    max_sev = rec.severity

            latest_ts: str | None = None
            if z_events:
                latest_event = max(
                    z_events, key=lambda e: parse_utc_timestamp(e.timestamp)
                )
                latest_ts = latest_event.timestamp
            elif z_anoms:
                latest_anom = max(
                    z_anoms, key=lambda r: parse_utc_timestamp(r.detected_at)
                )
                latest_ts = latest_anom.detected_at

            zone_summaries.append(
                ZoneSummary(
                    zone_id=z_id,
                    sensor_count=len(z_sensors),
                    event_count=len(z_events),
                    anomaly_count=len(z_positive_anoms),
                    max_severity=max_sev,
                    latest_timestamp=latest_ts,
                )
            )

        indexed_positive = list(enumerate(positive_anomalies))
        indexed_positive.sort(
            key=lambda pair: (parse_utc_timestamp(pair[1].detected_at), pair[0]),
            reverse=True,
        )
        recent_anomalies = [
            pair[1] for pair in indexed_positive[: max(0, recent_anomaly_limit)]
        ]

        return DashboardSummaryResponse(
            generated_at=utc_now_iso(),
            total_events=total_events,
            active_sensors=active_sensors,
            total_anomalies=total_anomalies,
            anomalies_by_severity=AnomaliesBySeverity(**severity_counts),
            sensor_type_stats=SensorTypeStats(
                traffic=traffic_stats,
                air_quality=air_stats,
                energy=energy_stats,
            ),
            zones=zone_summaries,
            recent_anomalies=recent_anomalies,
        )

    def clear(self) -> None:
        """Test izolasyonu için kayıtları ve dedektör pencerelerini sıfırlar."""
        with self._ingest_lock, self._lock:
            self._detector.reset()
            self._telemetry_buffer.clear()
            self._telemetry_by_id.clear()
            self._anomaly_buffer.clear()
            self._anomalies_by_key.clear()
            if self._db:
                self._db.clear()


InMemoryStore = TelemetryStore
