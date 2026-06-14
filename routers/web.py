import re
import secrets
from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from database import get_db
from models import User, Metric, AlertRule, AlertEvent
from auth import (
    get_current_user, require_user, require_admin,
    hash_password, verify_password, create_session_cookie,
    COOKIE_NAME,
)

router = APIRouter()
templates = Jinja2Templates(directory="templates")

_TEMPLATE_BLOCK_RE = re.compile(
    r"\{%-?\s*(?:for|if|block|macro|set|import|include|extends)\b"
)


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return RedirectResponse("/dashboard", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": "Invalid username or password"}
        )
    token = create_session_cookie(user.id)
    response = RedirectResponse("/dashboard", status_code=302)
    response.set_cookie(COOKIE_NAME, token, httponly=True, max_age=86400)
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse("/login", status_code=302)
    response.delete_cookie(COOKIE_NAME)
    return response


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return RedirectResponse("/dashboard", status_code=302)
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@router.post("/register", response_class=HTMLResponse)
async def register_submit(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(
        (User.username == username) | (User.email == email)
    ).first()
    if existing:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Username or email already taken"},
        )
    # First user becomes admin
    is_first = db.query(User).count() == 0
    new_user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role="admin" if is_first else "viewer",
        api_key=secrets.token_hex(32),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    token = create_session_cookie(new_user.id)
    response = RedirectResponse("/dashboard", status_code=302)
    response.set_cookie(COOKIE_NAME, token, httponly=True, max_age=86400)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    total_metrics = db.query(Metric).count()
    distinct_names = db.query(Metric.name).distinct().count()
    active_rules = db.query(AlertRule).filter(AlertRule.is_active == True).count()
    recent_events = (
        db.query(AlertEvent)
        .order_by(AlertEvent.triggered_at.desc())
        .limit(10)
        .all()
    )
    # Attach rule info
    events_with_rules = []
    for ev in recent_events:
        rule = db.query(AlertRule).filter(AlertRule.id == ev.rule_id).first()
        events_with_rules.append({"event": ev, "rule": rule})
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "total_metrics": total_metrics,
            "distinct_names": distinct_names,
            "active_rules": active_rules,
            "recent_events": events_with_rules,
        },
    )


@router.get("/metrics", response_class=HTMLResponse)
async def metrics_list(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    # Get distinct metric names with last value and source
    from sqlalchemy import func
    subq = (
        db.query(
            Metric.name,
            func.max(Metric.timestamp).label("last_ts"),
        )
        .group_by(Metric.name)
        .subquery()
    )
    rows = db.query(Metric).join(
        subq,
        (Metric.name == subq.c.name) & (Metric.timestamp == subq.c.last_ts),
    ).all()
    return templates.TemplateResponse(
        "metrics.html", {"request": request, "user": user, "metrics": rows}
    )


@router.get("/alerts", response_class=HTMLResponse)
async def alerts_list(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    rules = db.query(AlertRule).order_by(AlertRule.created_at.desc()).all()
    events = (
        db.query(AlertEvent)
        .order_by(AlertEvent.triggered_at.desc())
        .limit(20)
        .all()
    )
    events_with_rules = []
    for ev in events:
        rule = db.query(AlertRule).filter(AlertRule.id == ev.rule_id).first()
        events_with_rules.append({"event": ev, "rule": rule})
    return templates.TemplateResponse(
        "alerts.html",
        {"request": request, "user": user, "rules": rules, "events": events_with_rules},
    )


@router.post("/alerts/add")
async def alerts_add(
    request: Request,
    metric_name: str = Form(...),
    condition: str = Form(...),
    threshold: float = Form(...),
    window_seconds: int = Form(300),
    notify_url: str = Form(""),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    form_data = await request.form()
    webhook_template = form_data.get("webhook_template", "").strip() or None
    if webhook_template and _TEMPLATE_BLOCK_RE.search(webhook_template):
        rules = db.query(AlertRule).order_by(AlertRule.created_at.desc()).all()
        from models import AlertEvent
        events = (
            db.query(AlertEvent)
            .order_by(AlertEvent.triggered_at.desc())
            .limit(20)
            .all()
        )
        events_with_rules = []
        for ev in events:
            rule = db.query(AlertRule).filter(AlertRule.id == ev.rule_id).first()
            events_with_rules.append({"event": ev, "rule": rule})
        return templates.TemplateResponse(
            "alerts.html",
            {
                "request": request,
                "user": user,
                "rules": rules,
                "events": events_with_rules,
                "template_error": "Template may not contain block-level tags",
            },
            status_code=400,
        )
    rule = AlertRule(
        metric_name=metric_name,
        condition=condition,
        threshold=threshold,
        window_seconds=window_seconds,
        notify_url=notify_url,
        webhook_template=webhook_template,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    return RedirectResponse("/alerts", status_code=302)


@router.post("/alerts/{rule_id}/delete")
async def alerts_delete(
    rule_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    require_user(request, db)
    rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
    if rule:
        db.delete(rule)
        db.commit()
    return RedirectResponse("/alerts", status_code=302)


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    return templates.TemplateResponse(
        "settings.html", {"request": request, "user": user, "message": None, "error": None}
    )


@router.post("/settings/password")
async def settings_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = require_user(request, db)
    if not verify_password(current_password, user.password_hash):
        return templates.TemplateResponse(
            "settings.html",
            {"request": request, "user": user, "error": "Current password is incorrect", "message": None},
        )
    user.password_hash = hash_password(new_password)
    db.commit()
    return templates.TemplateResponse(
        "settings.html",
        {"request": request, "user": user, "message": "Password updated successfully", "error": None},
    )


@router.post("/settings/apikey")
async def settings_apikey(request: Request, db: Session = Depends(get_db)):
    user = require_user(request, db)
    user.api_key = secrets.token_hex(32)
    db.commit()
    db.refresh(user)
    return templates.TemplateResponse(
        "settings.html",
        {"request": request, "user": user, "message": "API key regenerated", "error": None},
    )


@router.get("/admin/users", response_class=HTMLResponse)
async def admin_users(request: Request, db: Session = Depends(get_db)):
    require_admin(request, db)
    user = get_current_user(request, db)
    users = db.query(User).order_by(User.created_at.desc()).all()
    return templates.TemplateResponse(
        "admin_users.html", {"request": request, "user": user, "users": users}
    )
