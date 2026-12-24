"""CityMind FastAPI Backend ve Gerçek Zamanlı Telemetri REST API servisi."""

from __future__ import annotations

import hmac
import logging
import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import __version__
from backend.schemas import (
    IDENTIFIER_PATTERN,
    AnomalyListResponse,
    AnomalyQueryFilters,
    AnomalyRecord,
    DashboardSummaryResponse,
    ErrorDetail,
    ErrorResponse,
    HealthResponse,
    IngestResponse,
    MapAlertsResponse,
    MapTrafficResponse,
    SensorType,
    Severity,
    TelemetryBatchRequest,
    TelemetryEvent,
    TelemetryListResponse,
    TelemetryQueryFilters,
    utc_now_iso,
)
from backend.store import TelemetryStore

_ROOT = Path(__file__).resolve().parents[1]

logger = logging.getLogger("citymind.backend")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
logger.setLevel(os.getenv("CITYMIND_LOG_LEVEL", "INFO").upper())


def _parse_int_env(var_name: str, default: int) -> int:
    """Ortam değişkeninden pozitif tam sayı okur; geçersizse varsayılanı döndürür."""
    raw = os.getenv(var_name)
    if not raw:
        return default
    try:
        parsed = int(raw)
        return parsed if parsed >= 1 else default
    except ValueError:
        logger.warning(
            "Geçersiz tam sayı ortam değişkeni (%s=%r); varsayılan %d kullanılıyor.",
            var_name,
            raw,
            default,
        )
        return default


def _parse_cors_origins() -> list[str]:
    """`CITYMIND_CORS_ORIGINS` ortam değişkeninden izin verilen origin listesini çözümler."""
    raw = os.getenv("CITYMIND_CORS_ORIGINS", "")
    return [item.strip() for item in raw.split(",") if item.strip()]


# CITYMIND_CORS_ORIGINS verilmezse yalnızca bu bilgisayardaki adresler (her port) izinlidir.
LOCAL_ORIGIN_REGEX = r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"


def _require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """`CITYMIND_API_KEY` tanımlıysa yazma isteklerinde `X-API-Key` başlığını zorunlu kılar."""
    expected = os.getenv("CITYMIND_API_KEY")
    if expected and not hmac.compare_digest((x_api_key or "").encode(), expected.encode()):
        raise StarletteHTTPException(status.HTTP_401_UNAUTHORIZED, "Geçerli bir X-API-Key başlığı gerekli.")


def _sanitize_validation_errors(errors: list[Any]) -> list[dict[str, Any]]:
    """Pydantic doğrulama hatalarını JSON serileştirilebilir ve güvenli biçime dönüştürür."""
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        if isinstance(err, dict):
            loc = [str(part) for part in err.get("loc", ())]
            sanitized.append(
                {
                    "loc": loc,
                    "msg": str(err.get("msg", "Doğrulama hatası")),
                    "type": str(err.get("type", "value_error")),
                }
            )
        else:
            sanitized.append(
                {"loc": [], "msg": str(err), "type": "validation_error"}
            )
    return sanitized


def _http_status_to_error_code(status_code: int) -> str:
    """HTTP durum kodunu standart kontrat hata koduna eşler."""
    mapping = {
        status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
        status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
        status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
        status.HTTP_413_CONTENT_TOO_LARGE: "PAYLOAD_TOO_LARGE",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "VALIDATION_ERROR",
        status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMIT_EXCEEDED",
        status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
    }
    return mapping.get(status_code, f"HTTP_{status_code}")


def _build_error_json_response(
    status_code: int,
    code: str,
    message: str,
    request: Request,
    details: list[Any] | dict[str, Any] | None = None,
) -> JSONResponse:
    """Kontrat uyumlu `ErrorResponse` zarfı üreten yardımcı fonksiyon."""
    envelope = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            details=details,
            timestamp=utc_now_iso(),
            request_id=request.headers.get("X-Request-ID"),
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(),
    )


# Varsayılan uygulama içi veri deposu
store = TelemetryStore(
    max_telemetry=_parse_int_env("CITYMIND_MAX_TELEMETRY_BUFFER", 10_000),
    max_anomalies=_parse_int_env("CITYMIND_MAX_ANOMALY_BUFFER", 5_000),
    db_path=os.getenv("CITYMIND_DB_PATH") or None,
)


def create_app(
    custom_store: TelemetryStore | None = None,
    cors_origins: list[str] | None = None,
    roads_path: Path | None = None,
) -> FastAPI:
    """Yapılandırılmış CityMind FastAPI uygulama örneği oluşturur."""
    active_store = custom_store if custom_store is not None else store
    allowed_origins = cors_origins if cors_origins is not None else _parse_cors_origins()

    application = FastAPI(
        title="CityMind Backend API",
        description=(
            "CityMind akıllı şehir platformu için gerçek zamanlı telemetri veri alımı, "
            "anomali depolama ve dashboard özet REST API servisi."
        ),
        version=__version__,
    )
    application.state.store = active_store
    roads = roads_path or Path(
        os.getenv("CITYMIND_ROADS_GEOJSON") or _ROOT / "build" / "firat-v2" / "roads.geojson"
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_origin_regex=None if allowed_origins else LOCAL_ORIGIN_REGEX,
        allow_credentials=bool(allowed_origins) and "*" not in allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        raw_errors = list(exc.errors())
        is_batch_too_large = any(
            isinstance(err, dict)
            and err.get("type") == "too_long"
            and "events" in err.get("loc", ())
            for err in raw_errors
        )
        sanitized = _sanitize_validation_errors(raw_errors)

        if is_batch_too_large:
            logger.warning(
                "Toplu telemetri boyut sınırı aşıldı: path=%s", request.url.path
            )
            return _build_error_json_response(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                code="PAYLOAD_TOO_LARGE",
                message="Toplu telemetri isteği en fazla 500 olay içerebilir.",
                request=request,
                details=sanitized,
            )

        logger.info(
            "İstek doğrulama hatası: path=%s hata_sayisi=%d",
            request.url.path,
            len(sanitized),
        )
        return _build_error_json_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="VALIDATION_ERROR",
            message="İstek yükü veya sorgu parametreleri kontrat şemasına uymuyor.",
            request=request,
            details=sanitized,
        )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return _build_error_json_response(
            status_code=exc.status_code,
            code=_http_status_to_error_code(exc.status_code),
            message=str(exc.detail) if exc.detail else "HTTP isteği işlenemedi.",
            request=request,
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        # İç hata detayı yalnızca sunucu loguna yazılır; istemciye stack trace sızdırılmaz
        logger.exception(
            "Beklenmeyen sunucu hatası: method=%s path=%s err_type=%s",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        return _build_error_json_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="Sunucu tarafında beklenmeyen bir hata oluştu.",
            request=request,
        )

    @application.get(
        "/health",
        response_model=HealthResponse,
        status_code=status.HTTP_200_OK,
        tags=["system"],
        summary="Servis sağlık ve hazırlık kontrolü",
    )
    def health_check() -> HealthResponse:
        telemetry_count, anomaly_count = active_store.get_counts()
        return HealthResponse(
            status="ok",
            service="citymind-backend",
            version=__version__,
            timestamp=utc_now_iso(),
            telemetry_count=telemetry_count,
            anomaly_count=anomaly_count,
        )

    @application.post(
        "/api/v1/telemetry",
        response_model=IngestResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["telemetry"],
        dependencies=[Depends(_require_api_key)],
        summary="Tekil telemetri olayını doğrular ve saklar",
    )
    def ingest_telemetry(event: TelemetryEvent) -> IngestResponse:
        result = active_store.add_telemetry(event)
        logger.debug(
            "Tekil telemetri işlendi: event_id=%s zone=%s type=%s accepted=%d",
            event.event_id,
            event.zone_id,
            event.sensor_type,
            result.accepted,
        )
        return result

    @application.post(
        "/api/v1/telemetry/batch",
        response_model=IngestResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["telemetry"],
        dependencies=[Depends(_require_api_key)],
        summary="Toplu telemetri olaylarını (1..500) doğrular ve saklar",
    )
    def ingest_telemetry_batch(batch: TelemetryBatchRequest) -> IngestResponse:
        result = active_store.add_telemetry_batch(batch.events)
        logger.info(
            "Toplu telemetri işlendi: alinan=%d kabul_edilen=%d toplam_depo=%d",
            len(batch.events),
            result.accepted,
            result.total_stored,
        )
        return result

    @application.get(
        "/api/v1/telemetry/latest",
        response_model=TelemetryListResponse,
        status_code=status.HTTP_200_OK,
        tags=["telemetry"],
        summary="En son telemetri olaylarını filtrelenmiş olarak listeler",
    )
    def get_latest_telemetry(
        zone_id: Annotated[
            str | None,
            Query(
                min_length=1,
                max_length=64,
                pattern=IDENTIFIER_PATTERN,
                description="Şehir bölgesi kimliği filtresi",
            ),
        ] = None,
        sensor_type: Annotated[
            SensorType | None,
            Query(description="Sensör alan türü filtresi"),
        ] = None,
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=1000,
                description="Döndürülecek maksimum kayıt sayısı (1..1000)",
            ),
        ] = 100,
    ) -> TelemetryListResponse:
        items = active_store.get_latest_telemetry(
            zone_id=zone_id,
            sensor_type=sensor_type,
            limit=limit,
        )
        return TelemetryListResponse(
            items=items,
            count=len(items),
            limit=limit,
            filters=TelemetryQueryFilters(
                zone_id=zone_id,
                sensor_type=sensor_type,
            ),
        )

    @application.get(
        "/api/v1/dashboard/summary",
        response_model=DashboardSummaryResponse,
        status_code=status.HTTP_200_OK,
        tags=["dashboard"],
        summary="Harita ve KPI kartları için genel şehir durumu özetini döndürür",
    )
    def get_dashboard_summary() -> DashboardSummaryResponse:
        return active_store.get_dashboard_summary()

    @application.get(
        "/api/v1/anomalies",
        response_model=AnomalyListResponse,
        status_code=status.HTTP_200_OK,
        tags=["anomalies"],
        summary="Tespit edilmiş anomali kayıtlarını filtrelenmiş olarak listeler",
    )
    def list_anomalies(
        zone_id: Annotated[
            str | None,
            Query(
                min_length=1,
                max_length=64,
                pattern=IDENTIFIER_PATTERN,
                description="Şehir bölgesi kimliği filtresi",
            ),
        ] = None,
        sensor_type: Annotated[
            SensorType | None,
            Query(description="Sensör alan türü filtresi"),
        ] = None,
        severity: Annotated[
            Severity | None,
            Query(description="Anomali önem derecesi filtresi"),
        ] = None,
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=1000,
                description="Döndürülecek maksimum kayıt sayısı (1..1000)",
            ),
        ] = 100,
    ) -> AnomalyListResponse:
        items = active_store.get_anomalies(
            zone_id=zone_id,
            sensor_type=sensor_type,
            severity=severity,
            limit=limit,
        )
        return AnomalyListResponse(
            items=items,
            count=len(items),
            limit=limit,
            filters=AnomalyQueryFilters(
                zone_id=zone_id,
                sensor_type=sensor_type,
                severity=severity,
            ),
        )

    @application.post(
        "/api/v1/anomalies",
        response_model=AnomalyRecord,
        status_code=status.HTTP_201_CREATED,
        tags=["anomalies"],
        dependencies=[Depends(_require_api_key)],
        summary="ML modülü tarafından üretilen anomali sonucunu kaydeder",
    )
    def ingest_anomaly(record: AnomalyRecord) -> AnomalyRecord:
        stored = active_store.add_anomaly(record)
        logger.info(
            "Anomali kaydı işlendi: event_id=%s metric=%s severity=%s is_anomaly=%s",
            stored.event_id,
            stored.metric_name,
            stored.severity,
            stored.is_anomaly,
        )
        return stored

    @application.get("/api/v1/map/roads", tags=["map"], summary="Yol parçaları (GeoJSON)")
    def get_map_roads() -> FileResponse:
        if not roads.is_file():
            raise StarletteHTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Yol dosyası hazır değil. python -m simulator.sumo.geojson komutunu çalıştırın.",
            )
        return FileResponse(roads, media_type="application/geo+json")

    @application.get("/api/v1/map/traffic", response_model=MapTrafficResponse, tags=["map"],
                     summary="Sensör başına son trafik ölçümü ve göstergeler")
    def get_map_traffic(
        zone_id: Annotated[
            str | None, Query(min_length=1, max_length=64, pattern=IDENTIFIER_PATTERN)
        ] = None,
        max_age_seconds: Annotated[int, Query(ge=0, le=3600)] = 0,
    ) -> MapTrafficResponse:
        return active_store.get_map_traffic(zone_id, max_age_seconds)

    @application.get("/api/v1/map/alerts", response_model=MapAlertsResponse, tags=["map"],
                     summary="Konumu eklenmiş anomaliler")
    def get_map_alerts(limit: Annotated[int, Query(ge=1, le=1000)] = 100) -> MapAlertsResponse:
        return active_store.get_map_alerts(limit)

    application.mount(
        "/dashboard", StaticFiles(directory=_ROOT / "dashboard", html=True, check_dir=False), name="dashboard"
    )

    return application


app = create_app()
