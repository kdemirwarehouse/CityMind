from scripts.anomaly_quality import measure


def test_counts_are_consistent_and_repeatable():
    counts = measure(0.2, seeds=(1,), ticks=20)
    assert counts["events"] == 240
    assert 0 < counts["detected_injected"] <= counts["injected"]
    assert counts["false_alarms"] <= counts["events"] - counts["injected"]
    assert counts == measure(0.2, seeds=(1,), ticks=20)
    assert measure(0.0, seeds=(1,), ticks=20)["injected"] == 0
