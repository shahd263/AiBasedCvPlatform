"""Pydantic schema for the structured CV JSON produced by the AI parser."""
from pydantic import BaseModel, field_validator


class ExperienceItem(BaseModel):
    company: str | None = None
    title: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    description: str | None = None


class EducationItem(BaseModel):
    institution: str = ""
    degree: str | None = None
    field: str | None = None
    graduation_year: str | None = None


class CvJsonDTO(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    summary: str | None = None
    experience: list[ExperienceItem] = []
    education: list[EducationItem] = []
    skills: list[str] = []
    languages: list[str] = []

    @field_validator("skills", "languages", mode="before")
    @classmethod
    def ensure_list_of_str(cls, v: object) -> list[str]:
        if isinstance(v, list):
            return [str(i) for i in v]
        return []

    @field_validator("experience", mode="before")
    @classmethod
    def ensure_experience(cls, v: object) -> list:
        if isinstance(v, list):
            return v
        return []

    @field_validator("education", mode="before")
    @classmethod
    def ensure_education(cls, v: object) -> list:
        if isinstance(v, list):
            return v
        return []
