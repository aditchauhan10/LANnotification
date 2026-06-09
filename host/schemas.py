"""
Pydantic schemas for request/response validation.
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


# ─── Client Schemas ─────────────────────────────────────────────────

class ClientRegisterRequest(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=255)
    ip_address: str = Field(..., min_length=7, max_length=45)

class ClientRegisterResponse(BaseModel):
    client_id: int
    token: str
    message: str = "Registration successful"

class HeartbeatRequest(BaseModel):
    client_id: int
    ip_address: Optional[str] = None  # Allow IP update on heartbeat

class HeartbeatResponse(BaseModel):
    status: str = "ok"

class ClientInfo(BaseModel):
    id: int
    hostname: str
    ip_address: str
    group_name: Optional[str]
    last_seen: Optional[datetime]
    is_online: bool

    class Config:
        from_attributes = True


# ─── Notification Schemas ───────────────────────────────────────────

class NotificationTargetSchema(BaseModel):
    target_type: str = Field(..., pattern="^(client|group|ip_range|all|escalation)$")
    target_value: Optional[str] = None

class NotificationCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    message: str = Field(..., min_length=1)
    priority: str = Field(default="LOW", pattern="^(LOW|MEDIUM|CRITICAL)$")
    escalation_group: str = Field(default="ALL", pattern="^(ALL|ADS|HEADS)$")
    targets: Optional[List[NotificationTargetSchema]] = None  # Kept for backward compat
    scheduled_time: Optional[datetime] = None
    expiry_time: Optional[datetime] = None
    media_filename: Optional[str] = Field(default=None, max_length=255)
    media_original_name: Optional[str] = Field(default=None, max_length=255)
    media_content_type: Optional[str] = Field(default=None, max_length=100)
    media_size_bytes: Optional[int] = Field(default=None, ge=0)
    reminder_interval_seconds: int = Field(default=300, ge=60)
    max_display_count: int = Field(default=3, ge=1, le=10)

class NotificationResponse(BaseModel):
    id: int
    title: str
    message: str
    priority: str
    created_by: str
    created_at: datetime
    scheduled_time: Optional[datetime]
    expiry_time: Optional[datetime]
    status: str
    escalation_group: Optional[str] = None
    media_filename: Optional[str] = None
    media_original_name: Optional[str] = None
    media_content_type: Optional[str] = None
    media_size_bytes: Optional[int] = None
    media_url: Optional[str] = None
    reminder_interval_seconds: int = 300
    max_display_count: int = 3
    total_display_count: int = 0

    class Config:
        from_attributes = True

class ClientNotification(BaseModel):
    """Notification payload sent to the client during polling."""
    notification_id: int
    delivery_log_id: int
    title: str
    message: str
    priority: str
    created_at: datetime
    scheduled_time: Optional[datetime]
    expiry_time: Optional[datetime]
    media_url: Optional[str] = None
    media_original_name: Optional[str] = None
    media_content_type: Optional[str] = None
    media_size_bytes: Optional[int] = None
    display_count: int = 0
    max_display_count: int = 3
    next_display_at: Optional[datetime] = None


# ─── Acknowledgment Schemas ─────────────────────────────────────────

class AcknowledgeRequest(BaseModel):
    delivery_log_id: int
    client_id: int
    comment: Optional[str] = None

class AcknowledgeResponse(BaseModel):
    status: str = "acknowledged"

class DeliveryUpdateRequest(BaseModel):
    delivery_log_id: int
    client_id: int
    status: str = Field(..., pattern="^(delivered|displayed)$")


# ─── Delivery Status Schemas ────────────────────────────────────────

class DeliveryLogInfo(BaseModel):
    id: int
    notification_id: int
    client_id: int
    client_hostname: Optional[str] = None
    client_ip: Optional[str] = None
    sent_at: Optional[datetime]
    delivered_at: Optional[datetime]
    displayed_at: Optional[datetime]
    acknowledged_at: Optional[datetime]
    comment: Optional[str]
    status: str


# ─── Group Schemas ──────────────────────────────────────────────────

class GroupCreateRequest(BaseModel):
    group_name: str = Field(..., min_length=1, max_length=100)
    ip_range: str = Field(..., min_length=1)  # CIDR notation e.g. 192.168.1.0/24
    description: Optional[str] = None

class GroupInfo(BaseModel):
    group_name: str
    ip_range: str
    client_count: int = 0


# ─── Admin Auth ─────────────────────────────────────────────────────

class AdminLoginRequest(BaseModel):
    username: str
    password: str

class AdminLoginResponse(BaseModel):
    status: str = "ok"
    message: str = "Login successful"


# ─── AD System Schemas ──────────────────────────────────────────────

class AdsSystemCreate(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=255)
    ip_address: str = Field(..., min_length=7, max_length=45)
    designation: Optional[str] = Field(default=None, max_length=100)
    remarks: Optional[str] = None

class AdsSystemUpdate(BaseModel):
    hostname: Optional[str] = Field(default=None, min_length=1, max_length=255)
    ip_address: Optional[str] = Field(default=None, min_length=7, max_length=45)
    designation: Optional[str] = Field(default=None, max_length=100)
    remarks: Optional[str] = None

class AdsSystemResponse(BaseModel):
    id: int
    hostname: str
    ip_address: str
    designation: Optional[str]
    remarks: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ─── Head System Schemas ────────────────────────────────────────────

class HeadSystemCreate(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=255)
    ip_address: str = Field(..., min_length=7, max_length=45)
    designation: Optional[str] = Field(default=None, max_length=100)
    remarks: Optional[str] = None

class HeadSystemUpdate(BaseModel):
    hostname: Optional[str] = Field(default=None, min_length=1, max_length=255)
    ip_address: Optional[str] = Field(default=None, min_length=7, max_length=45)
    designation: Optional[str] = Field(default=None, max_length=100)
    remarks: Optional[str] = None

class HeadSystemResponse(BaseModel):
    id: int
    hostname: str
    ip_address: str
    designation: Optional[str]
    remarks: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
