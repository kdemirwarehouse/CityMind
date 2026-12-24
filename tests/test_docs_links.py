"""Markdown bağlantılarının depo içinde göreli ve geçerli olduğunu denetler."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(<?([^)<>\s]+)>?\)")


def documents():
    yield from ROOT.glob("*.md")
    for folder in ("backend", "contracts", "docs", "ml", "simulator"):
        yield from (ROOT / folder).rglob("*.md")


def test_no_local_file_links():
    broken = [str(p.relative_to(ROOT)) for p in documents() if "file:/" in p.read_text(encoding="utf-8-sig")]
    assert broken == []


def test_relative_links_exist():
    missing = []
    for path in documents():
        for target in LINK.findall(path.read_text(encoding="utf-8-sig")):
            if target.startswith(("http:", "https:", "mailto:", "#")):
                continue
            if not (path.parent / target.split("#")[0]).exists():
                missing.append(f"{path.relative_to(ROOT)} -> {target}")
    assert missing == []
