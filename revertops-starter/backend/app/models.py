from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Device(Base):
    __tablename__ = "devices"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    host = Column(String, nullable=False)
    port = Column(Integer, nullable=False)
    model = Column(String, nullable=False)
    reachable = Column(Boolean, nullable=True, default=None)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)

    snapshots = relationship("Snapshot", back_populates="device", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="device", cascade="all, delete-orphan")

class Snapshot(Base):
    __tablename__ = "snapshots"
    
    id = Column(String, primary_key=True, index=True)
    device_id = Column(String, ForeignKey("devices.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    checksum = Column(String, nullable=False)
    running_xml = Column(Text, nullable=False)
    managed_xml = Column(Text, nullable=False)

    device = relationship("Device", back_populates="snapshots")

#Continue later with Transaction model
class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String, primary_key=True, index=True)
    device_id = Column(String, ForeignKey("devices.id"), nullable=False, index=True)
    actor = Column(String, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String, nullable=False)
    snapshot_id = Column(String, ForeignKey("snapshots.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    operations_json = Column(Text, nullable=False)
    rollback_verified = Column(Boolean, nullable=True, default=None)
    error = Column(Text, nullable=True)
    notification_status = Column(String, nullable=False, default="DISABLED")

    device = relationship("Device", back_populates="transactions")
    audit_events = relationship("AuditEvent", back_populates="transaction", cascade="all, delete-orphan")
    notifications = relationship("NotificationLog", back_populates="transaction", cascade="all, delete-orphan")

class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(String, primary_key=True, index=True)
    transaction_id = Column(String, ForeignKey("transactions.id"), nullable=True, index=True)
    device_id = Column(String, ForeignKey("devices.id"), nullable=True, index=True)
    event = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    details = Column(Text, nullable=False)

    transaction = relationship("Transaction", back_populates="audit_events")


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id = Column(String, primary_key=True, index=True)
    transaction_id = Column(String, ForeignKey("transactions.id"), nullable=True, index=True)
    status = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    detail = Column(Text, nullable=True)

    transaction = relationship("Transaction", back_populates="notifications")

