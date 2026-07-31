"""Application domain entity."""
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Application:
    id: int
    user_id: int
    resume_id: int
    job_url: str
    status: str          # "filled" | "partial" | "failed"
    fields_succeeded: int
    fields_failed: int
    fields_skipped: int
    pages_filled: int
    applied_at: datetime
