# Metricsink

A lightweight time-series metrics collection and alerting service built with FastAPI, SQLAlchemy, and SQLite.

## Features

- Ingest metrics via REST API using API key authentication
- Batch ingestion endpoint
- Per-metric query with time range and source filters
- Statistics endpoint (min/max/avg/count) per metric over a rolling window
- Alert rules with configurable conditions and thresholds
- Web UI with dashboard, metrics browser, alert management, and user settings
- Admin panel for user management
- Signed session cookies (24-hour TTL)

## Quickstart

```bash
pip install -r requirements.txt
mkdir data
uvicorn main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000/register to create the first account (auto-assigned admin role).

## Ingest a metric

```bash
curl -X POST http://localhost:8000/api/v1/metrics \
  -H "X-API-Key: <key>" \
  -H "Content-Type: application/json" \
  -d '{"name":"cpu","value":42.5,"source":"host1","tags":{}}'
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/metrics` | Ingest a single metric |
| POST | `/api/v1/metrics/batch` | Ingest an array of metrics |
| GET | `/api/v1/metrics/{name}` | Query metric data (`?from=&to=&source=&limit=`) |
| GET | `/api/v1/metrics/{name}/stats` | Stats over `?window=` seconds |
| GET | `/api/v1/alerts` | List alert rules |
| GET | `/api/v1/status` | Service health |

All API endpoints require the `X-API-Key` header.

## Batch ingest

```bash
curl -X POST http://localhost:8000/api/v1/metrics/batch \
  -H "X-API-Key: <key>" \
  -H "Content-Type: application/json" \
  -d '[{"name":"cpu","value":55.1,"source":"host1","tags":{}},{"name":"mem","value":78.2,"source":"host1","tags":{}}]'
```

## Configuration

Set the `SECRET_KEY` environment variable in production:

```bash
export SECRET_KEY="your-random-secret-here"
uvicorn main:app --host 0.0.0.0 --port 8000
```
