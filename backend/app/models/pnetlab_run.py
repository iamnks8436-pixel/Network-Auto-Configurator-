"""SQLAlchemy model for persisting PNETLab autonomous deployment runs."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, String, Text
from app.db.base import Base


class PNETLabRunRecord(Base):
    """Durable database record for PNETLabAutonomousRun state, validation matrix & history."""
    __tablename__ = "pnetlab_autonomous_runs"

    run_id = Column(String(64), primary_key=True, index=True)
    lab_name = Column(String(255), nullable=False)
    stage = Column(String(64), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    run_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
