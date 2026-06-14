import time
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
from models import Metric, AlertRule, AlertEvent
from auth import get_user_by_api_key

router = APIRouter(prefix="/api/v1")


def get_api_user(x_api_key: Optional[str] = Header(None), db: Session = Depends(get_db)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="X-API-Key header required")
    user = get_user_by_api_key(x_api_key, db)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return user


class MetricIn(BaseModel):
    name: str
    value: float
    source: str
    tags: dict = {}
    timestamp: Optional[float] = None


class MetricOut(BaseModel):
    id: int
    name: str
    source: str
    value: float
    tags: str
    timestamp: float

    class Config:
        from_attributes = True


@router.post("/metrics", status_code=201)
async def ingest_metric(
    payload: MetricIn,
    db: Session = Depends(get_db),
    user=Depends(get_api_user),
):
    import json
    metric = Metric(
        name=payload.name,
        source=payload.source,
        value=payload.value,
        tags=json.dumps(payload.tags),
        timestamp=payload.timestamp or time.time(),
    )
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return {"id": metric.id, "status": "ok"}


@router.post("/metrics/batch", status_code=201)
async def ingest_batch(
    payload: List[MetricIn],
    db: Session = Depends(get_db),
    user=Depends(get_api_user),
):
    import json
    now = time.time()
    metrics = [
        Metric(
            name=m.name,
            source=m.source,
            value=m.value,
            tags=json.dumps(m.tags),
            timestamp=m.timestamp or now,
        )
        for m in payload
    ]
    db.bulk_save_objects(metrics)
    db.commit()
    return {"inserted": len(metrics), "status": "ok"}


@router.get("/metrics/{name}")
async def query_metric(
    name: str,
    from_ts: Optional[float] = None,
    to_ts: Optional[float] = None,
    source: Optional[str] = None,
    limit: int = 1000,
    db: Session = Depends(get_db),
    user=Depends(get_api_user),
):
    q = db.query(Metric).filter(Metric.name == name)
    if from_ts is not None:
        q = q.filter(Metric.timestamp >= from_ts)
    if to_ts is not None:
        q = q.filter(Metric.timestamp <= to_ts)
    if source:
        q = q.filter(Metric.source == source)
    rows = q.order_by(Metric.timestamp.desc()).limit(limit).all()
    return [
        {"id": r.id, "name": r.name, "source": r.source, "value": r.value,
         "tags": r.tags, "timestamp": r.timestamp}
        for r in rows
    ]


@router.get("/metrics/{name}/stats")
async def metric_stats(
    name: str,
    window: int = 3600,
    db: Session = Depends(get_db),
    user=Depends(get_api_user),
):
    cutoff = time.time() - window
    result = db.query(
        func.min(Metric.value).label("min"),
        func.max(Metric.value).label("max"),
        func.avg(Metric.value).label("avg"),
        func.count(Metric.value).label("count"),
    ).filter(Metric.name == name, Metric.timestamp >= cutoff).first()
    return {
        "name": name,
        "window_seconds": window,
        "min": result.min,
        "max": result.max,
        "avg": result.avg,
        "count": result.count,
    }


@router.get("/alerts")
async def list_alert_rules(
    db: Session = Depends(get_db),
    user=Depends(get_api_user),
):
    rules = db.query(AlertRule).all()
    return [
        {
            "id": r.id,
            "metric_name": r.metric_name,
            "condition": r.condition,
            "threshold": r.threshold,
            "window_seconds": r.window_seconds,
            "notify_url": r.notify_url,
            "is_active": r.is_active,
        }
        for r in rules
    ]


@router.get("/status")
async def service_status(
    db: Session = Depends(get_db),
    user=Depends(get_api_user),
):
    metrics_count = db.query(Metric).count()
    rules_count = db.query(AlertRule).filter(AlertRule.is_active == True).count()
    return {"status": "ok", "metrics_count": metrics_count, "rules_count": rules_count}
