"""SUMO ağının otomobil yollarını harita ekranı için GeoJSON'a dönüştürür.

Depo kökünden: python -m simulator.sumo.geojson
"""

import argparse
import json
from pathlib import Path

from .demand import VEHICLE_CLASS
from .measurements import sensor_id
from .prepare import ATTRIBUTION
from .runtime import load_sumo
from .scenario import DEFAULT_SCENARIO, load_scenario


def road_collection(network: Path, zone_id: str) -> dict:
    """Her yönlü parçayı, koşudaki sensörüyle aynı kimlikle verir."""
    traci, sumolib, binary = load_sumo()
    net = sumolib.net.readNet(str(network))
    traci.start([binary, "--net-file", str(network), "--no-step-log"], label="geojson")
    connection = traci.getConnection("geojson")
    try:
        features = []
        for edge in sorted(net.getEdges(withInternal=False), key=lambda e: e.getID()):
            if not edge.allows(VEHICLE_CLASS):
                continue
            points = [connection.simulation.convertGeo(x, y) for x, y in edge.getShape()]
            features.append({
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[round(lon, 6), round(lat, 6)] for lon, lat in points],
                },
                "properties": {
                    "sensor_id": sensor_id(zone_id, edge.getID()),
                    "edge_id": edge.getID(),
                    "length_m": edge.getLength(),
                },
            })
    finally:
        connection.close()
    return {"type": "FeatureCollection", "attribution": ATTRIBUTION, "features": features}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO, help="Ağ ve bölge bu dosyadan alınır.")
    parser.add_argument("--output", type=Path, help="Varsayılan: ağın yanındaki roads.geojson")
    args = parser.parse_args(argv)
    try:
        scenario = load_scenario(args.scenario)
        if not scenario.network.is_file():
            raise FileNotFoundError(f"SUMO ağı yok: {scenario.network}")
        output = args.output or scenario.network.with_name("roads.geojson")
        data = road_collection(scenario.network, scenario.zone_id)
        output.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"{output}: {len(data['features'])} yol parçası | {ATTRIBUTION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
