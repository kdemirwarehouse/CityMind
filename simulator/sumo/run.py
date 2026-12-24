"""SUMO trafik senaryosunu çalıştırır, KPI ve telemetri dosyalarını üretir."""

import argparse
import hashlib
import json
import random
import sys
import time
from contextlib import ExitStack, closing
from dataclasses import asdict
from pathlib import Path

import httpx

from simulator.config import SimulationConfig
from simulator.main import post_events

from .demand import generate_routes
from .driver import TraciAdapter
from .measurements import build_sensors, measurements
from .runtime import load_sumo
from .scenario import DEFAULT_SCENARIO, Scenario, load_scenario


def _json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n"


def _simulate(
    scenario: Scenario, output: Path, manifest: dict, endpoint: str | None, client: httpx.Client | None,
    pace: float,
) -> None:
    _, sumolib, _ = load_sumo()
    try:
        net = sumolib.net.readNet(str(scenario.network))
    except Exception as exc:
        raise ValueError(f"SUMO ağı okunamadı: {scenario.network} ({exc})") from exc
    routes = output / "routes.rou.xml"
    edge_ids = generate_routes(net, scenario, routes)
    config = SimulationConfig(seed=scenario.run.seed, endpoint=endpoint)
    jitter_rng = random.Random(config.seed)
    delivery_failed = False

    with ExitStack() as stack:
        adapter = stack.enter_context(closing(TraciAdapter(scenario.network, routes, edge_ids)))
        adapter.start(scenario.run)
        manifest["sumo_version"] = adapter.version
        # Aynı ağ başka bir dizine taşındığında olay kimlikleri değişmesin.
        identity = {**manifest["scenario"], "network": manifest["net_sha256"], "sumo_version": adapter.version}
        run_id = hashlib.sha256(_json(identity).encode("utf-8")).hexdigest()
        manifest["run_id"] = run_id
        (output / "manifest.json").write_text(_json(manifest), encoding="utf-8")
        sensors = build_sensors(net, edge_ids, scenario.zone_id, adapter.geo)
        (output / "sensors.json").write_text(
            _json({edge: asdict(sensor) for edge, sensor in sensors.items()}), encoding="utf-8"
        )
        kpi = stack.enter_context((output / "kpi.jsonl").open("x", encoding="utf-8"))
        telemetry = stack.enter_context((output / "telemetry.jsonl").open("x", encoding="utf-8"))
        if endpoint and client is None:
            client = stack.enter_context(httpx.Client(timeout=config.http_timeout))

        duration = scenario.run.duration_seconds
        for elapsed in range(scenario.run.step_seconds, duration + 1, scenario.run.step_seconds):
            samples = adapter.step()
            if elapsed % scenario.sample_seconds and elapsed != duration:
                continue
            row, events = measurements(scenario, run_id, elapsed, samples, adapter.vehicle_stats, sensors)
            kpi.write(_json(row))
            telemetry.writelines(_json(event) for event in events)
            kpi.flush()
            telemetry.flush()
            if endpoint and client is not None and events:
                delivered = post_events(client, endpoint, events, config, jitter_rng)
                delivery_failed = delivery_failed or not delivered
            if pace:
                time.sleep(pace)

    if delivery_failed:
        raise RuntimeError("Bazı olaylar gönderilemedi. Yerel ölçümler kaydedildi.")


def run(
    scenario: Scenario, output: Path, endpoint: str | None = None, client: httpx.Client | None = None,
    pace: float = 0.0,
) -> None:
    """Koşuyu yeni veya boş dizinde başlatır. Dışarıdan verilen istemciyi kapatmaz."""
    if endpoint is not None:
        endpoint = endpoint.strip()
        try:
            url = httpx.URL(endpoint)
        except httpx.InvalidURL as exc:
            raise ValueError("Geçersiz telemetri adresi.") from exc
        if url.scheme not in ("http", "https") or not url.host or url.userinfo or "?" in endpoint or "#" in endpoint:
            raise ValueError("Kullanıcı bilgisi, sorgu veya parça içermeyen bir HTTP(S) adresi gerekli.")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"Yeni veya boş bir çıktı dizini seçin: {output}")
    with scenario.network.open("rb") as network:
        digest = hashlib.file_digest(network, "sha256").hexdigest()
    manifest = {
        "scenario": {**asdict(scenario), "network": scenario.network.as_posix()},
        "net_sha256": digest,
        "status": "running",
    }
    output.mkdir(parents=True, exist_ok=True)
    path = output / "manifest.json"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(_json(manifest))
    try:
        _simulate(scenario, output, manifest, endpoint, client, pace)
    except BaseException:
        manifest["status"] = "failed"
        raise
    else:
        manifest["status"] = "completed"
    finally:
        path.write_text(_json(manifest), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO, help="Senaryo JSON dosyası.")
    parser.add_argument("--output", type=Path, required=True, help="Yeni veya boş çıktı dizini.")
    parser.add_argument("--endpoint", help="İsteğe bağlı telemetri alım adresi (tekil veya /batch).")
    parser.add_argument("--pace", type=float, default=0.0,
                        help="Her ölçüm örneğinden sonra gerçek saniye olarak bekleme. Sonuçları değiştirmez.")
    args = parser.parse_args(argv)
    if args.pace < 0:
        parser.error("--pace negatif olamaz.")
    try:
        run(load_scenario(args.scenario), args.output, args.endpoint, pace=args.pace)
    except KeyboardInterrupt:
        return 130
    except (ValueError, FileNotFoundError) as exc:
        print(f"[sumo] Geçersiz girdi: {exc}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, httpx.HTTPError) as exc:
        print(f"[sumo] Koşu başarısız: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
