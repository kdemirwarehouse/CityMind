"""CityMind ML ve Analitik Modülü (`ml/`).

Gerçek zamanlı ve yığın şehir telemetrisi için kontrat uyumlu anomali tespiti
yapılandırmasını, sonuç şemasını ve akış dedektörünü dışa aktarır.
"""

from ml.detector import StreamingAnomalyDetector
from ml.schemas import AnomalyResult, DetectorConfig

__all__ = [
    "DetectorConfig",
    "AnomalyResult",
    "StreamingAnomalyDetector",
]
