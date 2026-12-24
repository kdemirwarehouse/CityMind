"""Ring özetinin ve tablosunun sonuçlardan doğru türetilmesi."""

import pytest

pytest.importorskip("matplotlib")

from scripts import ring_report


def run(seed, wait, needed):
    return {"headway_min": 10, "method": "sabit", "seed": seed, "mean_wait_s": wait, "mean_ride_s": 600,
            "mean_tour_s": 1800, "buses_needed": needed, "car_mean_waiting_s": 12,
            "completed": 5, "passengers": 6}


def test_summary_averages_seeds_and_keeps_worst_fleet_size():
    summary = ring_report.summarize([run(1, 240, 3), run(2, 360, 4)])
    entry = summary[10]["sabit"]
    assert entry["mean_wait_s"] == 300 and entry["buses_needed"] == 4 and entry["seeds"] == 2
    assert "| 10 dk'da bir | Sabit süreli | 5.0 | 10.0 | 30.0 | 4 |" in ring_report.table(summary)


def test_overlapping_stop_numbers_share_one_label():
    labels = ring_report.merge_labels([(0, 0), (500, 0), (10, 0)])
    assert [label for _, label in labels] == ["1·3", "2"]
