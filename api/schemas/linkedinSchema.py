"""Pydantic models for LinkedIn search API (query, cards, response)."""

from typing import Optional

from pydantic import BaseModel, Field

from Core.Enums.linkedin_filters import JobType, DatePosted, WorkplaceType, ExperienceLevel


class LinkedInSearchQuery(BaseModel):
    """GET /linkedin query string (bound via FastAPI Query model)."""

    
    cv_id: int = Field(..., description="ID of the CV to search for.")
    date_posted: Optional[DatePosted] = Field(
        None,
        description="Recency filter: 1 = 24h, 2 = week, 3 = month (maps to f_TPR).",
    )
    experience_levels: Optional[list[ExperienceLevel]] = Field(
        None, description="Experience level codes (f_E), repeated in query."
    )
    workplace_types: Optional[list[WorkplaceType]] = Field(
        None, description="Workplace type codes (f_WT), repeated in query."
    )
    job_types: Optional[list[JobType]] = Field(
        None, description="Job type filters (f_JT), repeated in query."
    )
    location: Optional[str] = Field(None, description="Location string for LinkedIn search.")



class LinkedInJobCard(BaseModel):
    """Structured fields extracted from one LinkedIn job card in search HTML."""

    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    posted_time: Optional[str] = None
    link: Optional[str] = None


class LinkedInSearchResponse(BaseModel):
    """Envelope returned by GET /linkedin."""

    platform: str = Field(default="linkedin", description="Source platform identifier.")
    count: int = Field(..., description="Number of job cards in results.")
    results: list[LinkedInJobCard] = Field(default_factory=list)

class AutofillRequest(BaseModel):
    """Request body for autofill endpoint."""

    url: str = Field(..., description="URL of the LinkedIn job post to autofill.")
    resume_id: int = Field(..., description="ID of the resume to autofill.")
    overrides: list[dict] | None = Field(
        default=None,
        description="Pre-computed field actions from preview. If provided, skips AI generation.",
    )
