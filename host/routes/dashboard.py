"""
Dashboard page routes (server-rendered HTML with Jinja2).
"""
import logging
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func

from host.database import get_db
from host.models import Client, Notification, DeliveryLog, AdsSystem, HeadSystem
from host.auth import (
    verify_admin_credentials, create_admin_session,
    require_admin_session, ADMIN_SESSION_COOKIE,
)
from shared.constants import ClientGroup, DESIGNATIONS


logger = logging.getLogger("lan_notify.routes.dashboard")
router = APIRouter(tags=["dashboard"])

templates = Jinja2Templates(directory="host/templates")


@router.get("/", response_class=HTMLResponse)
async def dashboard_root(request: Request):
    """Redirect to dashboard or login."""
    session = require_admin_session(request)
    if session:
        return RedirectResponse(url="/dashboard", status_code=302)
    return RedirectResponse(url="/login", status_code=302)


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render login page."""
    session = require_admin_session(request)
    if session:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse(request, "login.html", context={"error": None})


@router.post("/login")
async def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    """Process login form."""
    if verify_admin_credentials(username, password):
        response = RedirectResponse(url="/dashboard", status_code=302)
        token = create_admin_session()
        response.set_cookie(
            key=ADMIN_SESSION_COOKIE,
            value=token,
            httponly=True,
            max_age=86400,
            samesite="lax",
        )
        logger.info(f"Admin logged in: {username}")
        return response

    return templates.TemplateResponse(request, "login.html", context={
        "error": "Invalid username or password",
    })


@router.get("/logout")
async def logout(request: Request):
    """Clear session and redirect to login."""
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie(ADMIN_SESSION_COOKIE)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request, db: Session = Depends(get_db)):
    """Main dashboard page with overview stats."""
    session = require_admin_session(request)
    if not session:
        return RedirectResponse(url="/login", status_code=302)

    # Stats
    total_clients = db.query(func.count(Client.id)).scalar()
    online_clients = db.query(func.count(Client.id)).filter(Client.is_online == True).scalar()
    total_notifications = db.query(func.count(Notification.id)).scalar()
    active_notifications = db.query(func.count(Notification.id)).filter(
        Notification.status == "active"
    ).scalar()
    pending_deliveries = db.query(func.count(DeliveryLog.id)).filter(
        DeliveryLog.acknowledged_at == None
    ).scalar()
    acknowledged_deliveries = db.query(func.count(DeliveryLog.id)).filter(
        DeliveryLog.acknowledged_at != None
    ).scalar()
    popup_display_count = db.query(func.coalesce(func.sum(DeliveryLog.display_count), 0)).scalar()
    total_ads_systems = db.query(func.count(AdsSystem.id)).scalar()
    total_head_systems = db.query(func.count(HeadSystem.id)).scalar()

    # Recent notifications
    recent_notifications = (
        db.query(Notification)
        .order_by(Notification.created_at.desc())
        .limit(10)
        .all()
    )

    # Client list
    clients = db.query(Client).order_by(Client.hostname).all()

    return templates.TemplateResponse(request, "dashboard.html", context={
        "stats": {
            "total_clients": total_clients,
            "online_clients": online_clients,
            "offline_clients": total_clients - online_clients,
            "total_notifications": total_notifications,
            "active_notifications": active_notifications,
            "pending_deliveries": pending_deliveries,
            "acknowledged_deliveries": acknowledged_deliveries,
            "popup_display_count": popup_display_count,
            "total_ads_systems": total_ads_systems,
            "total_head_systems": total_head_systems,
        },
        "recent_notifications": recent_notifications,
        "clients": clients,
        "group_options": ClientGroup.ALL,
    })



@router.get("/create-notification", response_class=HTMLResponse)
async def create_notification_page(request: Request, db: Session = Depends(get_db)):
    """Render notification creation form."""
    session = require_admin_session(request)
    if not session:
        return RedirectResponse(url="/login", status_code=302)

    clients = db.query(Client).order_by(Client.hostname).all()

    return templates.TemplateResponse(request, "create_notification.html", context={
        "clients": clients,
        "groups": ClientGroup.ALL,
    })


@router.get("/delivery-status/{notification_id}", response_class=HTMLResponse)
async def delivery_status_page(
    notification_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Render delivery status view for a specific notification."""
    session = require_admin_session(request)
    if not session:
        return RedirectResponse(url="/login", status_code=302)

    notification = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notification:
        return RedirectResponse(url="/dashboard", status_code=302)

    logs = (
        db.query(DeliveryLog)
        .filter(DeliveryLog.notification_id == notification_id)
        .all()
    )

    # Enrich with client info
    enriched_logs = []
    for log in logs:
        client = db.query(Client).filter(Client.id == log.client_id).first()
        enriched_logs.append({
            "id": log.id,
            "client_hostname": client.hostname if client else "Unknown",
            "client_ip": client.ip_address if client else "Unknown",
            "sent_at": log.sent_at,
            "delivered_at": log.delivered_at,
            "displayed_at": log.displayed_at,
            "acknowledged_at": log.acknowledged_at,
            "comment": log.comment,
            "status": log.status,
            "display_count": log.display_count or 0,
            "max_display_count": notification.max_display_count,
            "next_display_at": log.next_display_at,
        })

    return templates.TemplateResponse(request, "delivery_status.html", context={
        "notification": notification,
        "logs": enriched_logs,
    })


@router.get("/ads", response_class=HTMLResponse)
async def ads_page(request: Request, db: Session = Depends(get_db)):
    """Render AD Systems management page."""
    session = require_admin_session(request)
    if not session:
        return RedirectResponse(url="/login", status_code=302)

    systems = db.query(AdsSystem).order_by(AdsSystem.hostname).all()
    return templates.TemplateResponse(request, "ads_management.html", context={
        "systems": systems,
        "designations": DESIGNATIONS,
    })


@router.get("/heads", response_class=HTMLResponse)
async def heads_page(request: Request, db: Session = Depends(get_db)):
    """Render Head Systems management page."""
    session = require_admin_session(request)
    if not session:
        return RedirectResponse(url="/login", status_code=302)

    systems = db.query(HeadSystem).order_by(HeadSystem.hostname).all()
    return templates.TemplateResponse(request, "heads_management.html", context={
        "systems": systems,
        "designations": DESIGNATIONS,
    })

