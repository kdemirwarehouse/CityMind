"""İsteğe bağlı SUMO araçlarını aynı eclipse-sumo kurulumundan yükler."""

import sys
from pathlib import Path
from types import ModuleType


def load_sumo() -> tuple[ModuleType, ModuleType, str]:
    try:
        from sumo import SUMO_HOME

        home = Path(SUMO_HOME)
        sys.path.insert(0, str(home / "tools"))
        try:
            import sumolib
            import traci
        finally:
            sys.path.pop(0)
    except ImportError as exc:
        raise RuntimeError(
            "SUMO araçları yüklenemedi. eclipse-sumo==1.29.0 ve sumo-data==1.29.0 kurun."
        ) from exc

    binary = home / "bin" / ("sumo.exe" if sys.platform == "win32" else "sumo")
    if not binary.is_file():
        raise RuntimeError(f"SUMO çalıştırılabilir dosyası bulunamadı: {binary}")
    return traci, sumolib, str(binary)
