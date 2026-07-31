from ast import List
from pydantic import BaseModel, Field
import datetime
from typing import Optional


class CoverLetterRequest(BaseModel):
    cvId: int
    job_description: str

class CoverLetter(BaseModel):
    candidate_name: Optional[str] = None
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    location: Optional[str] = None
    hiring_manager_name: Optional[str] = None
    date: str = Field(default_factory=lambda: datetime.date.today().strftime("%B %d, %Y"))
    problem: Optional[str] = None
    solution: Optional[str] = None
    evidence: Optional[str] = None
    call_to_action: Optional[str] = None


class CoverLetterResponse(BaseModel):
    letter: CoverLetter
    filename: str