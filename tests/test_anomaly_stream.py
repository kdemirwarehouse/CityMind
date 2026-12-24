"""Alım akışında anomali tespiti (ADR-0005)."""

from ml import DetectorConfig, StreamingAnomalyDetector


def reading(sensor_id, value):
    return {
        "sensor_id": sensor_id, "zone_id": "z", "sensor_type": "energy",
        "metrics": {"load_kw": value},
    }


def test_detector_drops_least_recently_updated_series():
    detector = StreamingAnomalyDetector(DetectorConfig(max_series=2))
    for sensor in ("a", "b", "a", "c"):
        detector.evaluate_event(reading(sensor, 1.0))
    assert detector.get_window_values("a", "load_kw") == [1.0, 1.0]
    assert detector.get_window_values("b", "load_kw") == []
    assert detector.get_window_values("c", "load_kw") == [1.0]
