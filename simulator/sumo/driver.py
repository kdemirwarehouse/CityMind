"""SUMO adaptörü v1 için koşuya özel TraCI bağlantısı ve araç ölçümleri."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from math import fsum
from pathlib import Path
import subprocess

from .adapter import SumoRunConfig, TrafficSample
from .runtime import load_sumo

QUEUE_SPEED_MPS = 0.1


class TraciAdapter:
    def __init__(self, network: Path, routes: Path, edge_ids: Iterable[str]):
        self._network = network
        self._routes = routes
        self._edges = sorted(set(edge_ids))
        self._process = None
        self._connection = None
        self.elapsed_seconds = 0
        self.version = ""

    @contextmanager
    def _operation(self, error: str) -> Iterator[None]:
        """Motor hatasından sonra koşuya devam etme, asıl hatayı koru."""
        try:
            yield
        except Exception as exc:
            with suppress(RuntimeError):
                self.close()
            raise RuntimeError(f"{error}: {exc}") from exc

    def start(self, config: SumoRunConfig) -> None:
        if self._process is not None:
            raise RuntimeError("SUMO koşusu zaten açık.")
        if not isinstance(config, SumoRunConfig):
            raise ValueError("SumoRunConfig bekleniyor.")
        for path in (self._network, self._routes):
            if not path.is_file():
                raise ValueError(f"SUMO girdi dosyası bulunamadı: {path}")

        traci, sumolib, binary = load_sumo()
        port = sumolib.miscutils.getFreeSocketPort()
        if port is None:
            raise RuntimeError("TraCI için boş bağlantı noktası bulunamadı.")
        command = [
            binary, "--net-file", str(self._network), "--route-files", str(self._routes),
            "--remote-port", str(port), "--seed", str(config.seed),
            "--step-length", str(config.step_seconds), "--time-to-teleport", "-1",
            "--collision.action", "warn", "--no-step-log", "--xml-validation", "local",
        ]
        self._config = config
        self._tc = tc = traci.constants
        self.elapsed_seconds = 0
        self._departures: dict[str, int] = {}
        self._arrived = self._travel_seconds = 0
        with self._operation("SUMO başlatılamadı"):
            self._process = subprocess.Popen(command)
            self._connection = conn = traci.connect(
                port, host="127.0.0.1", proc=self._process, numRetries=30, waitBetweenRetries=0.1
            )
            _, self.version = conn.getVersion()
            conn.simulation.subscribe((tc.VAR_DEPARTED_VEHICLES_IDS, tc.VAR_ARRIVED_VEHICLES_IDS))
            for edge in self._edges:
                conn.edge.subscribe(edge, (tc.LAST_STEP_VEHICLE_NUMBER, tc.LAST_STEP_MEAN_SPEED))

    def geo(self, x: float, y: float) -> tuple[float, float]:
        if self._connection is None:
            raise RuntimeError("SUMO koşusu açık değil.")
        with self._operation("SUMO koordinat dönüşümü başarısız"):
            return self._connection.simulation.convertGeo(x, y)

    def step(self) -> tuple[TrafficSample, ...]:
        conn = self._connection
        if conn is None:
            raise RuntimeError("SUMO koşusu açık değil.")
        if self.elapsed_seconds >= self._config.duration_seconds:
            raise StopIteration
        with self._operation("SUMO adımı başarısız"):
            conn.simulationStep()
            self._track_trips()
            tc = self._tc
            results = conn.edge.getAllSubscriptionResults()
            samples = []
            for edge in self._edges:
                values = results[edge]
                count = values[tc.LAST_STEP_VEHICLE_NUMBER]
                speed = values[tc.LAST_STEP_MEAN_SPEED] if count else None
                samples.append(TrafficSample(edge, count, speed))
            self.elapsed_seconds += self._config.step_seconds
            return tuple(samples)

    def _track_trips(self) -> None:
        """Zamanlar adımın başlangıcına aittir. Planlanan kalkış gecikmesi sayılmaz."""
        conn, tc = self._connection, self._tc
        events = conn.simulation.getSubscriptionResults()
        departed = events[tc.VAR_DEPARTED_VEHICLES_IDS]
        for vehicle in departed:
            self._departures[vehicle] = self.elapsed_seconds
        for vehicle in events[tc.VAR_ARRIVED_VEHICLES_IDS]:
            self._travel_seconds += self.elapsed_seconds - self._departures.pop(vehicle)
            self._arrived += 1
        for vehicle in departed:
            if vehicle in self._departures:
                conn.vehicle.subscribe(vehicle, (tc.VAR_SPEED, tc.VAR_WAITING_TIME))

    @property
    def vehicle_stats(self) -> dict[str, int | float | None]:
        """Kavşak içindekiler dahil aktif araçlar ve tamamlanan yolculuklar."""
        if self._connection is None or not self.elapsed_seconds:
            raise RuntimeError("Ölçüm için SUMO adımı gerekli.")
        tc = self._tc
        active = self._connection.vehicle.getAllSubscriptionResults().values()
        count = len(active)
        return {
            "active_vehicles": count,
            "avg_speed_mps": fsum(v[tc.VAR_SPEED] for v in active) / count if count else None,
            "queue_vehicles": sum(v[tc.VAR_SPEED] < QUEUE_SPEED_MPS for v in active),
            "avg_waiting_seconds": (
                fsum(v[tc.VAR_WAITING_TIME] for v in active) / count if count else None
            ),
            "arrived_vehicles": self._arrived,
            "total_travel_seconds": self._travel_seconds,
        }

    def close(self) -> None:
        conn, process = self._connection, self._process
        self._connection = self._process = None
        if process is None:
            return
        try:
            if conn is not None:
                conn.close(wait=False)
                process.wait(timeout=5)
        except Exception as exc:
            raise RuntimeError(f"SUMO kapatılamadı: {exc}") from exc
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
