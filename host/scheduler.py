"""
Background scheduler for the host server.
- Activates scheduled notifications when their time arrives.
- Marks expired notifications as expired.
- Updates client online/offline status based on heartbeat threshold.
"""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from host.database import SessionLocal
from host.models import Notification, Client, DeliveryLog, NotificationTarget
from shared.constants import ONLINE_THRESHOLD

logger = logging.getLogger("lan_notify.scheduler")

SCHEDULER_INTERVAL = 10  # seconds


async def scheduler_loop():
    """Main scheduler loop that runs in the background."""
    logger.info("Scheduler started")
    while True:
        try:
            db = SessionLocal()
            try:
                _activate_scheduled_notifications(db)
                _expire_old_notifications(db)
                _expire_completed_reminder_notifications(db)
                _update_client_online_status(db)
                db.commit()
            except Exception as e:
                logger.error(f"Scheduler error: {e}")
                db.rollback()
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Scheduler outer error: {e}")

        await asyncio.sleep(SCHEDULER_INTERVAL)


def _activate_scheduled_notifications(db: Session):
    """Activate notifications whose scheduled_time has passed."""
    now = datetime.utcnow()
    pending = db.query(Notification).filter(
        Notification.status == "draft",
        Notification.scheduled_time != None,
        Notification.scheduled_time <= now,
    ).all()

    for notif in pending:
        notif.status = "active"
        _resolve_and_create_delivery_logs(db, notif)
        logger.info(f"Activated scheduled notification #{notif.id}: {notif.title}")


def _expire_old_notifications(db: Session):
    """Mark active notifications past their expiry_time as expired."""
    now = datetime.utcnow()
    expired = db.query(Notification).filter(
        Notification.status == "active",
        Notification.expiry_time != None,
        Notification.expiry_time <= now,
    ).all()

    for notif in expired:
        notif.status = "expired"
        logger.info(f"Expired notification #{notif.id}: {notif.title}")


def _expire_completed_reminder_notifications(db: Session):
    """Expire notifications after every target has acknowledged or reached max displays."""
    active_notifications = (
        db.query(Notification)
        .filter(Notification.status == "active")
        .all()
    )

    for notif in active_notifications:
        logs = notif.delivery_logs
        if not logs:
            continue
        all_done = all(
            log.acknowledged_at or (log.display_count or 0) >= notif.max_display_count
            for log in logs
        )
        if all_done:
            notif.status = "expired"
            if not notif.expiry_time:
                notif.expiry_time = datetime.utcnow()
            logger.info(f"Expired notification #{notif.id} after reminder limit: {notif.title}")


def _update_client_online_status(db: Session):
    """Update is_online flag based on last_seen threshold."""
    threshold = datetime.utcnow() - timedelta(seconds=ONLINE_THRESHOLD)
    db.query(Client).filter(
        Client.last_seen < threshold,
        Client.is_online == True,
    ).update({"is_online": False}, synchronize_session="fetch")

    db.query(Client).filter(
        Client.last_seen >= threshold,
        Client.is_online == False,
    ).update({"is_online": True}, synchronize_session="fetch")


def _resolve_and_create_delivery_logs(db: Session, notification: Notification):
    """
    Resolve notification targets and create delivery_log entries for each matched client.
    Called when a notification is activated.
    """
    import ipaddress
    from host.models import AdsSystem, HeadSystem

    target_client_ids = set()

    # Determine escalation group
    escalation = notification.escalation_group
    if not escalation:
        for target in notification.targets:
            if target.target_type == "escalation":
                escalation = target.target_value
                break

    if escalation == "ADS":
        ads_systems = db.query(AdsSystem).all()
        all_clients = db.query(Client).all()
        for c in all_clients:
            matched = False
            for ads in ads_systems:
                if (c.hostname and ads.hostname and c.hostname.lower().strip() == ads.hostname.lower().strip()) or \
                   (c.ip_address and ads.ip_address and c.ip_address.strip() == ads.ip_address.strip()):
                    matched = True
                    break
            if matched:
                target_client_ids.add(c.id)

    elif escalation == "HEADS":
        head_systems = db.query(HeadSystem).all()
        all_clients = db.query(Client).all()
        for c in all_clients:
            matched = False
            for head in head_systems:
                if (c.hostname and head.hostname and c.hostname.lower().strip() == head.hostname.lower().strip()) or \
                   (c.ip_address and head.ip_address and c.ip_address.strip() == head.ip_address.strip()):
                    matched = True
                    break
            if matched:
                target_client_ids.add(c.id)

    elif escalation == "ALL":
        all_clients = db.query(Client).all()
        target_client_ids.update(c.id for c in all_clients)

    else:
        # Fallback to existing target resolution
        for target in notification.targets:
            if target.target_type == "all":
                all_clients = db.query(Client).all()
                target_client_ids.update(c.id for c in all_clients)

            elif target.target_type == "client":
                try:
                    client_id = int(target.target_value)
                    target_client_ids.add(client_id)
                except (ValueError, TypeError):
                    logger.warning(f"Invalid client target value: {target.target_value}")

            elif target.target_type == "group":
                clients = db.query(Client).filter(Client.group_name == target.target_value).all()
                target_client_ids.update(c.id for c in clients)

            elif target.target_type == "ip_range":
                try:
                    network = ipaddress.ip_network(target.target_value, strict=False)
                    all_clients = db.query(Client).all()
                    for c in all_clients:
                        try:
                            if ipaddress.ip_address(c.ip_address) in network:
                                target_client_ids.add(c.id)
                        except ValueError:
                            pass
                except ValueError:
                    logger.warning(f"Invalid IP range: {target.target_value}")

    # Create delivery logs for each target client (skip duplicates)
    for client_id in target_client_ids:
        existing = db.query(DeliveryLog).filter(
            DeliveryLog.notification_id == notification.id,
            DeliveryLog.client_id == client_id,
        ).first()
        if not existing:
            log = DeliveryLog(
                notification_id=notification.id,
                client_id=client_id,
                sent_at=datetime.utcnow(),
            )
            db.add(log)

    logger.info(f"Created delivery logs for notification #{notification.id} → {len(target_client_ids)} clients")


def resolve_and_create_delivery_logs(db: Session, notification: Notification):
    """Public wrapper for use by route handlers."""
    _resolve_and_create_delivery_logs(db, notification)

