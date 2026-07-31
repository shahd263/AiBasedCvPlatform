"""Pydantic schemas for CV upload and Resume API."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ResumeResponse(BaseModel):
    """Response schema for resume endpoints."""

    id: int
    user_id: int
    file_name: str
    file_path: str
    keyword: str | None
    location: str | None
    created_at: datetime
    updated_at: datetime
    extracted_text: str | None
    CvJson: dict | None

    model_config = ConfigDict(from_attributes=True)


class ResumeListResponse(BaseModel):
    """Lightweight response schema for listing user resumes."""

    id: int
    user_id: int
    file_name: str
    file_path: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AddCvRequest(BaseModel):
    """Request body for POST /resumes (AddCv)."""

    file_path: str
    file_name: str | None = None
    extracted_text: str | None = None
    keyword: str | None = None
    CvJson: dict | None = None
    location: str | None = None
    experience_levels: list[int] | None = None


class UpdateFileNameRequest(BaseModel):
    """Request body for PATCH /resumes/{resume_id}/file-name."""

    new_file_name: str


class DeleteResumeResponse(BaseModel):
    """Response for DELETE /resumes/{resume_id}."""

    message: str
