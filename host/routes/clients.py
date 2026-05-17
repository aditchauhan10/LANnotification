"""
Client-facing API routes: registration, heartbeat, and status updates.
"""
import uuid
import logging
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from host.database import get_db
from host.models import Client
from host.schemas import (
    ClientRegisterRequest, ClientRegisterResponse,
    HeartbeatRequest, HeartbeatResponse,
)
from host.auth import get_client_from_token

logger = logging.getLogger("lan_notify.routes.clients")
router = APIRouter(prefix="/api", tags=["clients"])


@router.post("/register", response_model=ClientRegisterResponse)
def register_client(req: ClientRegisterRequest, db: Session = Depends(get_db)):
    """
    Register a new client PC or return existing registration.
    If hostname already exists, returns the existing token.
    """
    existing = db.query(Client).filter(Client.hostname == req.hostname).first()
    if existing:
        # Update IP if changed
        existing.ip_address = req.ip_address
        existing.last_seen = datetime.utcnow()
        existing.is_online = True
        db.commit()
        logger.info(f"Client re-registered: {req.hostname} ({req.ip_address})")
        return ClientRegisterResponse(client_id=existing.id, token=existing.token)

    token = uuid.uuid4().hex
    client = Client(
        hostname=req.hostname,
        ip_address=req.ip_address,
        token=token,
        last_seen=datetime.utcnow(),
        is_online=True,
    )
    db.add(client)
    db.commit()
    db.refresh(client)

    logger.info(f"New client registered: {req.hostname} ({req.ip_address}) → ID {client.id}")
    return ClientRegisterResponse(client_id=client.id, token=token)


@router.post("/heartbeat", response_model=HeartbeatResponse)
def heartbeat(
    req: HeartbeatRequest,
    client: Client = Depends(get_client_from_token),
    db: Session = Depends(get_db),
):
    """Update client's last_seen timestamp and optionally update IP."""
    if req.client_id != client.id:
        raise HTTPException(status_code=403, detail="Token does not match client_id")

    client.last_seen = datetime.utcnow()
    client.is_online = True
    if req.ip_address:
        client.ip_address = req.ip_address
    db.commit()

    return HeartbeatResponse()
