"""SQLAlchemy ORM model for Application."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from Infrastructure.Database.base import Base


class ApplicationModel(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    resume_id: Mapped[int] = mapped_column(Integer, ForeignKey("resumes.id"), nullable=False)
    job_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="filled")
    fields_succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fields_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fields_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pages_filled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user = relationship("UserModel", back_populates="applications")
