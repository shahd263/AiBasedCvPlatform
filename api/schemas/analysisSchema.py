from datetime import datetime

from pydantic import BaseModel, ConfigDict
from typing import List, Optional


class OverallAnalysisSchema(BaseModel):
    ats_score: Optional[int] = None
    impact_score: Optional[int] = None
    tone: Optional[str] = None
    action_verb_density: Optional[str] = None


class QuantifiableImpactSchema(BaseModel):
    status: Optional[str] = None
    found_metrics: Optional[List[str]] = None
    missing_metrics: Optional[str] = None


class SkillsGapAnalysisSchema(BaseModel):
    identified_gaps: Optional[List[str]] = None


class ConsistencyCheckSchema(BaseModel):
    conflicts: Optional[List[str]] = None
    verifications: Optional[str] = None


class DetailedMetricsSchema(BaseModel):
    quantifiable_impact: Optional[QuantifiableImpactSchema] = None
    skills_gap_analysis: Optional[SkillsGapAnalysisSchema] = None
    consistency_check: Optional[ConsistencyCheckSchema] = None


class SectionScoresSchema(BaseModel):
    personal_info: Optional[str] = None
    education: Optional[str] = None
    work_experience: Optional[str] = None
    projects: Optional[str] = None
    skills: Optional[str] = None


class TailoredAdviceSchema(BaseModel):
    summary: Optional[str] = None
    experience: Optional[str] = None
    projects: Optional[str] = None
    education: Optional[str] = None
    skills: Optional[str] = None


class AnalysisSchema(BaseModel):
    overall_analysis: Optional[OverallAnalysisSchema] = None
    detailed_metrics: Optional[DetailedMetricsSchema] = None
    section_scores: Optional[SectionScoresSchema] = None
    red_flags: Optional[List[str]] = None
    tailored_advice: Optional[TailoredAdviceSchema] = None

class AnalyzeResponseSchema(BaseModel):
    analysis: Optional[AnalysisSchema] = None
    filename: Optional[str] = None
    user_id: Optional[int] = None


class AddAnalysisRequest(BaseModel):
    """Request body for POST /analyses."""

    analysis_json: Optional[dict] = None
    filename: Optional[str] = None
    score: Optional[int] = None


class AnalysisRecordResponse(BaseModel):
    """Stored analysis row returned by list/get endpoints."""

    id: int
    user_id: int
    filename: str
    score: int
    analysis_json: dict | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DeleteAnalysisResponse(BaseModel):
    """Response for DELETE /analyses/{analysis_id}."""

    message: str

