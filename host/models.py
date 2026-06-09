"""
SQLAlchemy ORM models for the LAN Notification System.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import relationship
from host.database import Base
from shared.constants import MAX_DISPLAY_COUNT, REMINDER_INTERVAL_SECONDS


class Client(Base):
    """Registered client PC."""
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    hostname = Column(String(255), unique=True, nullable=False, index=True)
    ip_address = Column(String(45), nullable=False)
    group_name = Column(String(100), nullable=True)
    token = Column(String(64), unique=True, nullable=False, index=True)
    last_seen = Column(DateTime, default=datetime.utcnow)
    is_online = Column(Boolean, default=True)

    delivery_logs = relationship("DeliveryLog", back_populates="client", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Client(id={self.id}, hostname={self.hostname}, ip={self.ip_address})>"


class Notification(Base):
    """A notification created by the admin."""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False, default="LOW")
    created_by = Column(String(100), nullable=False, default="admin")
    created_at = Column(DateTime, default=datetime.utcnow)
    scheduled_time = Column(DateTime, nullable=True)
    expiry_time = Column(DateTime, nullable=True)
    status = Column(String(20), nullable=False, default="active")
    escalation_group = Column(String(20), nullable=True)  # ALL, ADS, HEADS
    media_filename = Column(String(255), nullable=True)
    media_original_name = Column(String(255), nullable=True)
    media_content_type = Column(String(100), nullable=True)
    media_size_bytes = Column(Integer, nullable=True)
    reminder_interval_seconds = Column(Integer, nullable=False, default=REMINDER_INTERVAL_SECONDS)
    max_display_count = Column(Integer, nullable=False, default=MAX_DISPLAY_COUNT)

    targets = relationship("NotificationTarget", back_populates="notification", cascade="all, delete-orphan")
    delivery_logs = relationship("DeliveryLog", back_populates="notification", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Notification(id={self.id}, title={self.title}, priority={self.priority})>"


class NotificationTarget(Base):
    """Defines who a notification is targeted to."""
    __tablename__ = "notification_targets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    notification_id = Column(Integer, ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False)
    target_type = Column(String(20), nullable=False)  # client, group, ip_range, all, escalation
    target_value = Column(String(255), nullable=True)  # client_id, group_name, CIDR, null for all, or ALL/ADS/HEADS

    notification = relationship("Notification", back_populates="targets")

    def __repr__(self):
        return f"<NotificationTarget(type={self.target_type}, value={self.target_value})>"


class DeliveryLog(Base):
    """Tracks delivery state for each notification-client pair."""
    __tablename__ = "delivery_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    notification_id = Column(Integer, ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(Integer, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    sent_at = Column(DateTime, default=datetime.utcnow)
    delivered_at = Column(DateTime, nullable=True)
    displayed_at = Column(DateTime, nullable=True)
    display_count = Column(Integer, nullable=False, default=0)
    last_displayed_at = Column(DateTime, nullable=True)
    next_display_at = Column(DateTime, nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    comment = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("notification_id", "client_id", name="uq_notification_client"),
    )

    notification = relationship("Notification", back_populates="delivery_logs")
    client = relationship("Client", back_populates="delivery_logs")

    @property
    def status(self):
        """Compute delivery status from timestamps."""
        if self.acknowledged_at:
            return "acknowledged"
        max_display_count = self.notification.max_display_count if self.notification else MAX_DISPLAY_COUNT
        if self.display_count >= max_display_count:
            return "expired"
        if self.displayed_at:
            return "displayed"
        if self.delivered_at:
            return "delivered"
        return "pending"

    def __repr__(self):
        return f"<DeliveryLog(notification={self.notification_id}, client={self.client_id}, status={self.status})>"


class AdsSystem(Base):
    """AD (Assistant Director) system entry for escalation targeting."""
    __tablename__ = "ads_systems"

    id = Column(Integer, primary_key=True, autoincrement=True)
    hostname = Column(String(255), unique=True, nullable=False, index=True)
    ip_address = Column(String(45), unique=True, nullable=False, index=True)
    designation = Column(String(100), nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AdsSystem(id={self.id}, hostname={self.hostname}, ip={self.ip_address})>"


class HeadSystem(Base):
    """Head system entry for escalation targeting."""
    __tablename__ = "head_systems"

    id = Column(Integer, primary_key=True, autoincrement=True)
    hostname = Column(String(255), unique=True, nullable=False, index=True)
    ip_address = Column(String(45), unique=True, nullable=False, index=True)
    designation = Column(String(100), nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<HeadSystem(id={self.id}, hostname={self.hostname}, ip={self.ip_address})>"
