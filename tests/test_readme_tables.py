"""Belgelerdeki tablolar, depodaki özet dosyalarıyla aynı olmalı (elle düzenlenip eskimesin)."""

import json
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")

from scripts import anomaly_report, signal_report

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("document", ["README.md", "docs/sonuclar.md"])
@pytest.mark.parametrize(
    "report, summary",
    [(signal_report, "sinyal-karsilastirma.json"), (anomaly_report, "anomali-ozeti.json")],
)
def test_table_matches_summary(document, report, summary):
    data = json.loads((ROOT / "docs" / "images" / summary).read_text(encoding="utf-8"))
    text = (ROOT / document).read_text(encoding="utf-8")
    block = text.partition(report.START)[2].partition(report.END)[0]
    assert block.strip() == report.table(data)


def test_anomaly_summary_matches_detector():
    data = json.loads((ROOT / "docs" / "images" / "anomali-ozeti.json").read_text(encoding="utf-8"))
    assert anomaly_report.summarize() == data
