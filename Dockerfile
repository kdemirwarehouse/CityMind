FROM python:3.12-slim AS base
WORKDIR /app
COPY requirements*.txt ./

# Yol ağını hazırlayan tek seferlik aşama (SUMO içerir).
FROM base AS prepare
RUN pip install --no-cache-dir -r requirements-sumo.txt
COPY simulator ./simulator
COPY contracts ./contracts

# Backend ve harita ekranı.
FROM base AS backend
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home citymind && mkdir /data && chown citymind /data
COPY backend ./backend
COPY ml ./ml
COPY dashboard ./dashboard
USER citymind
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
