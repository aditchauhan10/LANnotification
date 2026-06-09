"""
Head Systems API routes (CRUD operations).
"""
import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from host.database import get_db
from host.models import HeadSystem
from host.schemas import HeadSystemCreate, HeadSystemUpdate, HeadSystemResponse
from host.auth import get_admin_session

logger = logging.getLogger("lan_notify.routes.heads")
router = APIRouter(prefix="/api/admin/heads", tags=["head-management"])


@router.get("", response_model=List[HeadSystemResponse])
def list_head_systems(
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """List all Head systems."""
    return db.query(HeadSystem).order_by(HeadSystem.hostname).all()


@router.post("", response_model=HeadSystemResponse, status_code=201)
def create_head_system(
    req: HeadSystemCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Register a new Head system."""
    # Validate hostname uniqueness
    if db.query(HeadSystem).filter(HeadSystem.hostname == req.hostname.strip()).first():
        raise HTTPException(status_code=400, detail="Hostname already exists")

    # Validate IP address uniqueness
    if db.query(HeadSystem).filter(HeadSystem.ip_address == req.ip_address.strip()).first():
        raise HTTPException(status_code=400, detail="IP address already exists")

    head = HeadSystem(
        hostname=req.hostname.strip(),
        ip_address=req.ip_address.strip(),
        designation=req.designation,
        remarks=req.remarks,
    )
    db.add(head)
    db.commit()
    db.refresh(head)
    logger.info(f"Head system registered: {head.hostname} ({head.ip_address})")
    return head


@router.get("/{head_id}", response_model=HeadSystemResponse)
def get_head_system(
    head_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Get single Head system details."""
    head = db.query(HeadSystem).filter(HeadSystem.id == head_id).first()
    if not head:
        raise HTTPException(status_code=404, detail="Head system not found")
    return head


@router.put("/{head_id}", response_model=HeadSystemResponse)
def update_head_system(
    head_id: int,
    req: HeadSystemUpdate,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Update Head system details."""
    head = db.query(HeadSystem).filter(HeadSystem.id == head_id).first()
    if not head:
        raise HTTPException(status_code=404, detail="Head system not found")

    if req.hostname is not None:
        hostname = req.hostname.strip()
        existing = db.query(HeadSystem).filter(HeadSystem.hostname == hostname).first()
        if existing and existing.id != head_id:
            raise HTTPException(status_code=400, detail="Hostname already exists")
        head.hostname = hostname

    if req.ip_address is not None:
        ip_address = req.ip_address.strip()
        existing = db.query(HeadSystem).filter(HeadSystem.ip_address == ip_address).first()
        if existing and existing.id != head_id:
            raise HTTPException(status_code=400, detail="IP address already exists")
        head.ip_address = ip_address

    if req.designation is not None:
        head.designation = req.designation

    if req.remarks is not None:
        head.remarks = req.remarks

    db.commit()
    db.refresh(head)
    logger.info(f"Head system updated: {head.hostname} ({head.ip_address})")
    return head


@router.delete("/{head_id}")
def delete_head_system(
    head_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Delete a Head system."""
    head = db.query(HeadSystem).filter(HeadSystem.id == head_id).first()
    if not head:
        raise HTTPException(status_code=404, detail="Head system not found")

    db.delete(head)
    db.commit()
    logger.info(f"Head system deleted: {head.hostname} ({head.ip_address})")
    return {"status": "ok", "message": "Head system deleted successfully"}
