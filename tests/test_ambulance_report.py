"""Ambulans özeti: varamayan tohum iki durumdan da çıkar ve tabloda yazılır (ADR-0012)."""

import pytest

pytest.importorskip("matplotlib")

from scripts import ambulance_report  # noqa: E402


def test_report_drops_a_stuck_seed_from_both_states_and_says_so():
    def row(method, seed, time):
        return {"profile": "low", "method": method, "seed": seed, "ambulance_s": time,
                "ambulance_waiting_s": None if time is None else 1.0, "others_waiting_s": 2.0,
                "others_arrived": 3, "mean_queue": 1.0}

    summary = ambulance_report.summarize(
        [row("kapali", 1, 100), row("acik", 1, 80), row("kapali", 2, None), row("acik", 2, 10)])
    low = summary["profiles"]["low"]
    assert low["kapali"]["ambulance_s"] == 100 and low["acik"]["ambulance_s"] == 80
    assert low["ambulance_s_seeds"] == {"better": 1, "same": 0, "worse": 0, "worst": -20}
    assert low["not_arrived"] == {"kapali": [2], "acik": []}
    assert "tohum 2 ambulans 900 s içinde varamadı" in ambulance_report.table(summary)
