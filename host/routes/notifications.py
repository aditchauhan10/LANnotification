"""
Notification API routes: polling, acknowledgment, creation, and delivery tracking.
"""
import logging
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional

from host.database import get_db
from host.models import Notification, NotificationTarget, DeliveryLog, Client
from host.schemas import (
    ClientNotification, AcknowledgeRequest, AcknowledgeResponse,
    DeliveryUpdateRequest, NotificationCreateRequest, NotificationResponse,
    DeliveryLogInfo, NotificationTargetSchema,
)
from host.auth import get_client_from_token, get_admin_session
from host.scheduler import resolve_and_create_delivery_logs
from shared.constants import ClientGroup, MAX_DISPLAY_COUNT, REMINDER_INTERVAL_SECONDS

logger = logging.getLogger("lan_notify.routes.notifications")
router = APIRouter(prefix="/api", tags=["notifications"])

HOST_DIR = Path(__file__).resolve().parents[1]
UPLOAD_DIR = HOST_DIR / "static" / "uploads"
MAX_MEDIA_BYTES = 100 * 1024 * 1024
ALLOWED_MEDIA_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp",
    ".mp4", ".mov", ".avi", ".mkv", ".webm",
    ".mp3", ".wav", ".ogg",
    ".pdf",
}


def _media_url_for(request: Request, filename: Optional[str]) -> Optional[str]:
    if not filename:
        return None
    return str(request.url_for("static", path=f"uploads/{filename}"))


def _validate_uploaded_media(filename: Optional[str]) -> Optional[str]:
    if not filename:
        return None
    if Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="Invalid media filename")
    media_path = UPLOAD_DIR / filename
    if not media_path.is_file():
        raise HTTPException(status_code=400, detail="Uploaded media file was not found")
    return filename


def _notification_response(notif: Notification, request: Request) -> dict:
    return {
        "id": notif.id,
        "title": notif.title,
        "message": notif.message,
        "priority": notif.priority,
        "created_by": notif.created_by,
        "created_at": notif.created_at,
        "scheduled_time": notif.scheduled_time,
        "expiry_time": notif.expiry_time,
        "status": notif.status,
        "escalation_group": notif.escalation_group,
        "media_filename": notif.media_filename,
        "media_original_name": notif.media_original_name,
        "media_content_type": notif.media_content_type,
        "media_size_bytes": notif.media_size_bytes,
        "media_url": _media_url_for(request, notif.media_filename),
        "reminder_interval_seconds": notif.reminder_interval_seconds,
        "max_display_count": notif.max_display_count,
        "total_display_count": sum((log.display_count or 0) for log in notif.delivery_logs),
    }


# ─── Client-facing Endpoints ────────────────────────────────────────

@router.get("/notifications/{client_id}", response_model=List[ClientNotification])
def get_client_notifications(
    request: Request,
    client_id: int,
    client: Client = Depends(get_client_from_token),
    db: Session = Depends(get_db),
):
    """
    Get all pending (unacknowledged) notifications for a specific client.
    Returns only active, non-expired notifications.
    """
    if client_id != client.id:
        raise HTTPException(status_code=403, detail="Token does not match client_id")

    now = datetime.utcnow()
    logs = (
        db.query(DeliveryLog)
        .join(Notification)
        .filter(
            DeliveryLog.client_id == client_id,
            DeliveryLog.acknowledged_at == None,
            Notification.status == "active",
        )
        .options(joinedload(DeliveryLog.notification))
        .all()
    )

    results = []
    for log in logs:
        notif = log.notification
        # Skip expired notifications
        if notif.expiry_time and notif.expiry_time <= now:
            continue
        if (log.display_count or 0) >= notif.max_display_count:
            continue
        if log.next_display_at and log.next_display_at > now:
            continue

        results.append(ClientNotification(
            notification_id=notif.id,
            delivery_log_id=log.id,
            title=notif.title,
            message=notif.message,
            priority=notif.priority,
            created_at=notif.created_at,
            scheduled_time=notif.scheduled_time,
            expiry_time=notif.expiry_time,
            media_url=_media_url_for(request, notif.media_filename),
            media_original_name=notif.media_original_name,
            media_content_type=notif.media_content_type,
            media_size_bytes=notif.media_size_bytes,
            display_count=log.display_count or 0,
            max_display_count=notif.max_display_count,
            next_display_at=log.next_display_at,
        ))

    return results


@router.post("/acknowledge", response_model=AcknowledgeResponse)
def acknowledge_notification(
    req: AcknowledgeRequest,
    client: Client = Depends(get_client_from_token),
    db: Session = Depends(get_db),
):
    """Mark a notification as acknowledged by the client, with optional comment."""
    if req.client_id != client.id:
        raise HTTPException(status_code=403, detail="Token does not match client_id")

    log = (
        db.query(DeliveryLog)
        .filter(
            DeliveryLog.id == req.delivery_log_id,
            DeliveryLog.client_id == client.id,
        )
        .options(joinedload(DeliveryLog.notification))
        .first()
    )

    if not log:
        raise HTTPException(status_code=404, detail="Delivery log not found")

    if log.acknowledged_at:
        return AcknowledgeResponse(status="already_acknowledged")

    log.acknowledged_at = datetime.utcnow()
    if req.comment:
        log.comment = req.comment.strip()
    db.commit()

    logger.info(f"Notification #{log.notification_id} acknowledged by client #{client.id}")
    return AcknowledgeResponse()


@router.post("/delivered")
def update_delivery_status(
    req: DeliveryUpdateRequest,
    client: Client = Depends(get_client_from_token),
    db: Session = Depends(get_db),
):
    """Update delivery status to 'delivered' or 'displayed'."""
    if req.client_id != client.id:
        raise HTTPException(status_code=403, detail="Token does not match client_id")

    log = db.query(DeliveryLog).filter(
        DeliveryLog.id == req.delivery_log_id,
        DeliveryLog.client_id == client.id,
    ).first()

    if not log:
        raise HTTPException(status_code=404, detail="Delivery log not found")

    now = datetime.utcnow()
    if req.status == "delivered" and not log.delivered_at:
        log.delivered_at = now
    elif req.status == "displayed" and not log.displayed_at:
        if not log.delivered_at:
            log.delivered_at = now
        log.displayed_at = now
        log.last_displayed_at = now
        log.display_count = (log.display_count or 0) + 1
        max_display_count = log.notification.max_display_count if log.notification else MAX_DISPLAY_COUNT
        reminder_interval = log.notification.reminder_interval_seconds if log.notification else REMINDER_INTERVAL_SECONDS
        if log.display_count >= max_display_count:
            log.next_display_at = None
        else:
            log.next_display_at = now + timedelta(seconds=reminder_interval)
    elif req.status == "displayed":
        log.last_displayed_at = now
        log.display_count = (log.display_count or 0) + 1
        max_display_count = log.notification.max_display_count if log.notification else MAX_DISPLAY_COUNT
        reminder_interval = log.notification.reminder_interval_seconds if log.notification else REMINDER_INTERVAL_SECONDS
        if log.display_count >= max_display_count:
            log.next_display_at = None
        else:
            log.next_display_at = now + timedelta(seconds=reminder_interval)

    db.commit()
    return {"status": "ok"}


# ─── Admin-facing Endpoints ─────────────────────────────────────────

@router.post("/admin/media")
async def upload_notification_media(
    request: Request,
    media: UploadFile = File(...),
    session: dict = Depends(get_admin_session),
):
    """Upload a media file that can be attached to a notification."""
    original_name = (media.filename or "media").replace("\\", "/").split("/")[-1].strip() or "media"
    extension = Path(original_name).suffix.lower()
    if extension not in ALLOWED_MEDIA_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_MEDIA_EXTENSIONS))
        raise HTTPException(status_code=400, detail=f"Unsupported media type. Allowed extensions: {allowed}")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{extension}"
    destination = UPLOAD_DIR / stored_name
    size = 0

    try:
        with destination.open("wb") as buffer:
            while True:
                chunk = await media.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_MEDIA_BYTES:
                    destination.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail="Media file is too large. Maximum size is 100 MB")
                buffer.write(chunk)
    finally:
        await media.close()

    logger.info(f"Notification media uploaded: {original_name} -> {stored_name} ({size} bytes)")
    return {
        "media_filename": stored_name,
        "media_original_name": original_name,
        "media_content_type": media.content_type or "application/octet-stream",
        "media_size_bytes": size,
        "media_url": _media_url_for(request, stored_name),
    }


@router.post("/admin/notifications", response_model=NotificationResponse)
def create_notification(
    request: Request,
    req: NotificationCreateRequest,
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
):
    """Create a new notification and resolve targets."""
    media_filename = _validate_uploaded_media(req.media_filename)
    if req.targets:
        for target in req.targets:
            if target.target_type == "group" and target.target_value not in ClientGroup.ALL:
                raise HTTPException(status_code=400, detail="Group must be ADs or Heads")

    # Determine initial status
    if req.scheduled_time and req.scheduled_time > datetime.utcnow():
        status = "draft"  # Will be activated by scheduler
    else:
        status = "active"

    notif = Notification(
        title=req.title,
        message=req.message,
        priority=req.priority,
        created_by=session.get("user", "admin"),
        scheduled_time=req.scheduled_time,
        expiry_time=req.expiry_time,
        status=status,
        escalation_group=req.escalation_group,
        media_filename=media_filename,
        media_original_name=req.media_original_name if media_filename else None,
        media_content_type=req.media_content_type if media_filename else None,
        media_size_bytes=req.media_size_bytes if media_filename else None,
        reminder_interval_seconds=req.reminder_interval_seconds,
        max_display_count=req.max_display_count,
    )
    db.add(notif)
    db.flush()  # Get the ID

    # Add targets
    if req.targets:
        for t in req.targets:
            target = NotificationTarget(
                notification_id=notif.id,
                target_type=t.target_type,
                target_value=t.target_value,
            )
            db.add(target)
    else:
        # Create escalation target
        target = NotificationTarget(
            notification_id=notif.id,
            target_type="escalation",
            target_value=req.escalation_group,
        )
        db.add(target)

    db.flush()

    # If immediate, resolve targets and create delivery logs now
    if status == "active":
        resolve_and_create_delivery_logs(db, notif)

    db.commit()
    db.refresh(notif)

    logger.info(f"Notification created: #{notif.id} '{notif.title}' [{notif.priority}] status={status} escalation={req.escalation_group}")
    return _notification_response(notif, request)


@router.get("/admin/notifications", response_model=List[NotificationResponse])
def list_notifications(
    request: Request,
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
    status: str = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    """List notifications with optional status filter."""
    query = db.query(Notification).order_by(Notification.created_at.desc())
    if status:
        query = query.filter(Notification.status == status)
    return [_notification_response(notif, request) for notif in query.limit(limit).all()]


@router.get("/admin/clients")
def list_clients(
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
):
    """List all registered clients with online status."""
    clients = db.query(Client).order_by(Client.hostname).all()
    return [
        {
            "id": c.id,
            "hostname": c.hostname,
            "ip_address": c.ip_address,
            "group_name": c.group_name,
            "last_seen": c.last_seen.isoformat() if c.last_seen else None,
            "is_online": c.is_online,
        }
        for c in clients
    ]


@router.get("/admin/delivery-status/{notification_id}")
def get_delivery_status(
    request: Request,
    notification_id: int,
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
):
    """Get delivery status for all clients targeted by a notification."""
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")

    logs = (
        db.query(DeliveryLog)
        .filter(DeliveryLog.notification_id == notification_id)
        .options(joinedload(DeliveryLog.client))
        .all()
    )

    return {
        "notification": {
            "id": notif.id,
            "title": notif.title,
            "priority": notif.priority,
            "status": notif.status,
            "created_at": notif.created_at.isoformat(),
            "media_url": _media_url_for(request, notif.media_filename),
            "media_original_name": notif.media_original_name,
            "media_content_type": notif.media_content_type,
            "media_size_bytes": notif.media_size_bytes,
        },
        "delivery_logs": [
            {
                "id": log.id,
                "client_id": log.client_id,
                "client_hostname": log.client.hostname if log.client else "Unknown",
                "client_ip": log.client.ip_address if log.client else "Unknown",
                "sent_at": log.sent_at.isoformat() if log.sent_at else None,
                "delivered_at": log.delivered_at.isoformat() if log.delivered_at else None,
                "displayed_at": log.displayed_at.isoformat() if log.displayed_at else None,
                "acknowledged_at": log.acknowledged_at.isoformat() if log.acknowledged_at else None,
                "comment": log.comment,
                "status": log.status,
                "display_count": log.display_count or 0,
                "max_display_count": notif.max_display_count,
                "next_display_at": log.next_display_at.isoformat() if log.next_display_at else None,
            }
            for log in logs
        ],
    }


@router.patch("/admin/clients/{client_id}/group")
def update_client_group(
    client_id: int,
    group_name: Optional[str] = Query(None),
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
):
    """Assign an existing client PC to ADs, Heads, or no group."""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    normalized_group = group_name.strip() if group_name else None
    if normalized_group in ("", "none", "None", "null"):
        normalized_group = None
    if normalized_group and normalized_group not in ClientGroup.ALL:
        raise HTTPException(status_code=400, detail="Group must be ADs or Heads")

    client.group_name = normalized_group
    db.commit()
    logger.info(f"Client #{client.id} group updated to {client.group_name or 'None'}")
    return {
        "id": client.id,
        "hostname": client.hostname,
        "group_name": client.group_name,
    }


@router.post("/admin/groups")
def create_or_update_group(
    group_name: str = Query(...),
    ip_range: str = Query(...),
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
):
    """
    Assign clients within an IP range to a group.
    Updates group_name on matching clients.
    """
    if group_name not in ClientGroup.ALL:
        raise HTTPException(status_code=400, detail="Group must be ADs or Heads")

    import ipaddress
    try:
        network = ipaddress.ip_network(ip_range, strict=False)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid IP range: {ip_range}")

    clients = db.query(Client).all()
    updated = 0
    for client in clients:
        try:
            if ipaddress.ip_address(client.ip_address) in network:
                client.group_name = group_name
                updated += 1
        except ValueError:
            continue

    db.commit()
    logger.info(f"Group '{group_name}' updated: {updated} clients in range {ip_range}")
    return {"group_name": group_name, "ip_range": ip_range, "clients_updated": updated}


@router.get("/admin/groups")
def list_groups(
    session: dict = Depends(get_admin_session),
    db: Session = Depends(get_db),
):
    """List fixed admin groups with client counts."""
    from sqlalchemy import func
    counts = dict(
        db.query(Client.group_name, func.count(Client.id))
        .filter(Client.group_name.in_(ClientGroup.ALL))
        .group_by(Client.group_name)
        .all()
    )
    return [
        {"group_name": name, "client_count": counts.get(name, 0)}
        for name in ClientGroup.ALL
    ]
