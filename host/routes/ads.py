"""
AD Systems API routes (CRUD operations).
"""
import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from host.database import get_db
from host.models import AdsSystem
from host.schemas import AdsSystemCreate, AdsSystemUpdate, AdsSystemResponse
from host.auth import get_admin_session

logger = logging.getLogger("lan_notify.routes.ads")
router = APIRouter(prefix="/api/admin/ads", tags=["ad-management"])


@router.get("", response_model=List[AdsSystemResponse])
def list_ads_systems(
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """List all AD systems."""
    return db.query(AdsSystem).order_by(AdsSystem.hostname).all()


@router.post("", response_model=AdsSystemResponse, status_code=201)
def create_ads_system(
    req: AdsSystemCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Register a new AD system."""
    # Validate hostname uniqueness
    if db.query(AdsSystem).filter(AdsSystem.hostname == req.hostname.strip()).first():
        raise HTTPException(status_code=400, detail="Hostname already exists")

    # Validate IP address uniqueness
    if db.query(AdsSystem).filter(AdsSystem.ip_address == req.ip_address.strip()).first():
        raise HTTPException(status_code=400, detail="IP address already exists")

    ads = AdsSystem(
        hostname=req.hostname.strip(),
        ip_address=req.ip_address.strip(),
        designation=req.designation,
        remarks=req.remarks,
    )
    db.add(ads)
    db.commit()
    db.refresh(ads)
    logger.info(f"AD system registered: {ads.hostname} ({ads.ip_address})")
    return ads


@router.get("/{ads_id}", response_model=AdsSystemResponse)
def get_ads_system(
    ads_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Get single AD system details."""
    ads = db.query(AdsSystem).filter(AdsSystem.id == ads_id).first()
    if not ads:
        raise HTTPException(status_code=404, detail="AD system not found")
    return ads


@router.put("/{ads_id}", response_model=AdsSystemResponse)
def update_ads_system(
    ads_id: int,
    req: AdsSystemUpdate,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Update AD system details."""
    ads = db.query(AdsSystem).filter(AdsSystem.id == ads_id).first()
    if not ads:
        raise HTTPException(status_code=404, detail="AD system not found")

    if req.hostname is not None:
        hostname = req.hostname.strip()
        existing = db.query(AdsSystem).filter(AdsSystem.hostname == hostname).first()
        if existing and existing.id != ads_id:
            raise HTTPException(status_code=400, detail="Hostname already exists")
        ads.hostname = hostname

    if req.ip_address is not None:
        ip_address = req.ip_address.strip()
        existing = db.query(AdsSystem).filter(AdsSystem.ip_address == ip_address).first()
        if existing and existing.id != ads_id:
            raise HTTPException(status_code=400, detail="IP address already exists")
        ads.ip_address = ip_address

    if req.designation is not None:
        ads.designation = req.designation

    if req.remarks is not None:
        ads.remarks = req.remarks

    db.commit()
    db.refresh(ads)
    logger.info(f"AD system updated: {ads.hostname} ({ads.ip_address})")
    return ads


@router.delete("/{ads_id}")
def delete_ads_system(
    ads_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_admin_session),
):
    """Delete an AD system."""
    ads = db.query(AdsSystem).filter(AdsSystem.id == ads_id).first()
    if not ads:
        raise HTTPException(status_code=404, detail="AD system not found")

    db.delete(ads)
    db.commit()
    logger.info(f"AD system deleted: {ads.hostname} ({ads.ip_address})")
    return {"status": "ok", "message": "AD system deleted successfully"}
