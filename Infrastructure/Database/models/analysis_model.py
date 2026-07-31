"""SQLAlchemy ORM model for Analysis."""
from datetime import datetime

from sqlalchemy import Integer, String, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from Infrastructure.Database.base import Base


class AnalysisModel(Base):
    """SQLAlchemy model for analyses table."""

    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    analysis_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user = relationship("UserModel", back_populates="analyses")
