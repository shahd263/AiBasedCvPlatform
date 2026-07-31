"""Domain entity: Analysis (pure, no framework dependencies)."""
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Analysis:
    """Domain analysis entity."""

    id: int
    user_id: int
    filename: str
    score: int
    analysis_json: dict | None
    created_at: datetime
