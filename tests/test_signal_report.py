"""Karşılaştırma özetinin ve README tablosunun sonuçlardan doğru türetilmesi."""

import pytest

pytest.importorskip("matplotlib")

from scripts import signal_report


def run(method, seed, waiting, arrived):
    return {"profile": "low", "method": method, "seed": seed, "mean_waiting_s": waiting,
            "mean_queue": 1.0, "arrived": arrived, "unfinished": 10 - arrived}


RUNS = [run("sabit", 1, 10, 8), run("kuyruk", 1, 5, 9), run("sabit", 2, 20, 8), run("kuyruk", 2, 25, 7)]


def test_summary_compares_seed_by_seed():
    summary = signal_report.summarize(RUNS)
    low = summary["profiles"]["low"]
    assert summary["seeds"] == 2 and low["sabit"]["mean_waiting_s"] == 15
    assert low["kuyruk"]["better_seeds"] == {"mean_waiting_s": 1, "mean_queue": 0, "arrived": 1, "unfinished": 1}
    assert "| `low` | Kuyruğa göre | 15.0 (+0%) |" in signal_report.table(summary)


def test_readme_block_is_replaced_in_place(sumo_dir):
    readme = sumo_dir / "README.md"
    readme.write_bytes(f"baş\r\n{signal_report.START}\r\neski\r\n{signal_report.END}\r\nson\r\n".encode())
    signal_report.update_readme(readme, "a\nb")
    assert readme.read_bytes() == (
        f"baş\r\n{signal_report.START}\r\na\r\nb\r\n{signal_report.END}\r\nson\r\n".encode()
    )
    readme.write_text("işaret yok", encoding="utf-8")
    with pytest.raises(ValueError):
        signal_report.update_readme(readme, "x")
