"""CityMind testlerinin paylaştığı kaynaklar."""

from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def sumo_dir() -> Iterator[Path]:
    """Windows'ta erişimi kısıtlı pytest-of-* dizininden bağımsız çalışır."""
    with TemporaryDirectory(prefix="citymind-sumo-") as directory:
        yield Path(directory)
