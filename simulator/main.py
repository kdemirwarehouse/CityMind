"""CityMind sanal şehir sensör simülatörü komut satırı arayüzü (CLI).

Örnek kullanım:
    python -m simulator.main --ticks 3 --interval 0 --seed 42
    python -m simulator.main --ticks 10 --interval 1 --seed 42 --anomaly-rate 0.15 --endpoint http://localhost:8000/api/v1/telemetry
"""

from __future__ import annotations

import argparse
import json
import os
import random
import signal
import sys
import time
from types import FrameType
from typing import Any, Sequence

import httpx

from simulator.config import SimulationConfig
from simulator.generators import TelemetrySimulator


def build_parser() -> argparse.ArgumentParser:
    """Simülatör CLI argüman ayrıştırıcısını oluşturur."""
    parser = argparse.ArgumentParser(
        prog="python -m simulator.main",
        description="CityMind deterministik sanal şehir sensör telemetri simülatörü.",
    )
    parser.add_argument(
        "--ticks",
        type=int,
        default=1,
        help="Üretilecek simülasyon adımı sayısı (0 veya negatif: durdurulana kadar sürekli akış).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Simülasyon adımları (tick) arasındaki bekleme süresi, saniye (varsayılan: 1.0).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministik PRNG tohum değeri (varsayılan: 42).",
    )
    parser.add_argument(
        "--anomaly-rate",
        type=float,
        default=0.05,
        help="Olay başına sentetik anomali enjeksiyon olasılığı [0.0..1.0] (varsayılan: 0.05).",
    )
    parser.add_argument(
        "--anomaly-multiplier",
        type=float,
        default=2.5,
        help="Anomali sıçrama/düşüş şiddet çarpanı (varsayılan: 2.5).",
    )
    parser.add_argument(
        "--no-anomalies",
        action="store_true",
        help="Anomali enjeksiyonunu tamamen devre dışı bırakır.",
    )
    parser.add_argument(
        "--endpoint",
        type=str,
        default=None,
        help="Olayların HTTP POST ile gönderileceği alım URL'si (örn. http://localhost:8000/api/v1/telemetry).",
    )
    parser.add_argument(
        "--start-timestamp",
        type=str,
        default=None,
        help="İsteğe bağlı sabit başlangıç zaman damgası (ISO-8601 UTC, örn. 2026-12-20T09:00:00Z).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="HTTP POST istek zaman aşımı süresi, saniye (varsayılan: 5.0).",
    )
    return parser


def _post_with_retry(
    client: httpx.Client,
    url: str,
    payload: dict[str, Any],
    config: SimulationConfig,
    jitter_rng: random.Random,
) -> bool:
    """Kontrat geri basınç kurallarına uygun üstel geri çekilmeli (exponential backoff) HTTP POST."""
    attempt = 0
    while True:
        try:
            key = os.getenv("CITYMIND_API_KEY")
            response = client.post(url, json=payload, headers={"X-API-Key": key} if key else None)
            if response.status_code in (200, 201, 202):
                return True

            # 422 şema doğrulama hataları kontrat gereği yeniden denenmez
            if response.status_code == 422:
                print(
                    f"[simulator] HTTP 422 doğrulama hatası ({url}): {response.text}",
                    file=sys.stderr,
                )
                return False

            # 429 (geri basınç) ve 503/5xx geçici hatalarda yeniden dene
            if response.status_code in (429, 500, 502, 503, 504) and attempt < config.max_retries:
                retry_after_header = response.headers.get("Retry-After")
                if retry_after_header is not None:
                    try:
                        delay = max(0.0, float(retry_after_header))
                    except ValueError:
                        delay = config.retry_backoff_base * (2**attempt)
                else:
                    delay = config.retry_backoff_base * (2**attempt)
                delay += jitter_rng.uniform(0.0, config.retry_backoff_base * 0.5)
                time.sleep(delay)
                attempt += 1
                continue

            print(
                f"[simulator] HTTP {response.status_code} hatası ({url}): {response.text}",
                file=sys.stderr,
            )
            return False

        except httpx.RequestError as exc:
            if attempt < config.max_retries:
                delay = config.retry_backoff_base * (2**attempt) + jitter_rng.uniform(
                    0.0, config.retry_backoff_base * 0.5
                )
                time.sleep(delay)
                attempt += 1
                continue
            print(
                f"[simulator] Ağ bağlantı hatası ({url}): {exc}",
                file=sys.stderr,
            )
            return False


def post_events(
    client: httpx.Client,
    endpoint: str,
    events: Sequence[dict[str, Any]],
    config: SimulationConfig,
    jitter_rng: random.Random,
) -> bool:
    """Olayları hedef uç yapısına göre tekil veya yığın (batch <= 500) olarak POST eder."""
    clean_url = endpoint.strip()
    is_batch_endpoint = clean_url.rstrip("/").endswith("/batch")
    all_ok = True

    if is_batch_endpoint:
        step = config.batch_max_size
        for idx in range(0, len(events), step):
            chunk = list(events[idx : idx + step])
            ok = _post_with_retry(
                client=client,
                url=clean_url,
                payload={"events": chunk},
                config=config,
                jitter_rng=jitter_rng,
            )
            all_ok = all_ok and ok
    else:
        for event in events:
            ok = _post_with_retry(
                client=client,
                url=clean_url,
                payload=event,
                config=config,
                jitter_rng=jitter_rng,
            )
            all_ok = all_ok and ok

    return all_ok


def run_cli(argv: Sequence[str] | None = None) -> int:
    """CLI argümanlarını işler, JSONL olaylarını stdout'a yazar ve gerekirse HTTP POST yapar."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = SimulationConfig(
            interval=args.interval,
            seed=args.seed,
            anomaly_rate=args.anomaly_rate,
            anomaly_multiplier=args.anomaly_multiplier,
            endpoint=args.endpoint,
            enable_anomalies=not args.no_anomalies,
            start_timestamp=args.start_timestamp,
            http_timeout=args.timeout,
        )
    except ValueError as exc:
        print(f"[simulator] Yapılandırma hatası: {exc}", file=sys.stderr)
        return 2

    stop_requested = False

    def _handle_shutdown(signum: int, _frame: FrameType | None) -> None:
        nonlocal stop_requested
        stop_requested = True

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    simulator = TelemetrySimulator(config)
    jitter_rng = random.Random(config.seed if config.seed is not None else 0)
    delivery_failed = False

    client: httpx.Client | None = (
        httpx.Client(timeout=config.http_timeout) if config.endpoint else None
    )

    try:
        for tick_events in simulator.iter_ticks(ticks=args.ticks, sleep=True):
            if stop_requested:
                break

            for event in tick_events:
                sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
            sys.stdout.flush()

            if client is not None and config.endpoint:
                ok = post_events(
                    client=client,
                    endpoint=config.endpoint,
                    events=tick_events,
                    config=config,
                    jitter_rng=jitter_rng,
                )
                if not ok:
                    delivery_failed = True

            if stop_requested:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if client is not None:
            client.close()
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)

    return 1 if delivery_failed else 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
