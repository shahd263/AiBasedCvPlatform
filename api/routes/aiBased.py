from io import BytesIO
from typing import Annotated, Optional
import httpx
from fastapi import APIRouter , Depends, File , HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from starlette.responses import StreamingResponse
from Application.Services.AiService import AiService  
from Application.Services.FileParserService import CVTextExtractionError
from Application.Services.ResumeService import ResumeNotFoundError
from Application.Usecases.cvTextParserUsecase import CvTextParserUsecase
from Core.dependencies import get_ai_service, get_cv_text_parser_usecase, get_preview_usecase, get_llama_client
from Infrastructure.Ai.LlamaClient import LlamaClient
from api.schemas.analysisSchema import AnalysisSchema
from Utils.pdf_convertor import generate_pdf_from_html
from api.schemas.generateCvRrequestSchema import  CandidateDataSchema, CvGenerateRequest 
from api.schemas.coverLetterSchema import CoverLetterRequest
from Application.Usecases.preview_Usecase import GeneratePreviewUsecase
from api.schemas.templateSchema import PreviewResponse

router = APIRouter(prefix="/aiBased", tags=["aiBased"])

AiServiceDep = Annotated[AiService, Depends(get_ai_service)]
PreviewUsecaseDep = Annotated[GeneratePreviewUsecase, Depends(get_preview_usecase)]
CvTextParserUsecaseDep = Annotated[CvTextParserUsecase, Depends(get_cv_text_parser_usecase)]
LlamaClientDep = Annotated[LlamaClient, Depends(get_llama_client)]


@router.post("/generate-cv", response_model=PreviewResponse)
async def generate_cv(
    request: CvGenerateRequest,
    usecase: PreviewUsecaseDep,
) -> PreviewResponse:
    """Accept candidate data as JSON and return an ATS-optimized CV in JSON."""
    try:
        cv_data = await usecase.cv_preview(request.template_id, request.candidate_data.model_dump())
        return PreviewResponse(html=cv_data["html"], filename=cv_data["filename"])
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"GenAI request failed ({type(e).__name__}): {e}",
        ) from e


@router.post("/generate-cover-letter", response_model=PreviewResponse)
async def generate_letter(request: CoverLetterRequest , usecase: PreviewUsecaseDep):
    try:    
        letter = await usecase.cover_letter_preview(request.cvId, request.job_description)
        return PreviewResponse(html=letter["html"], filename=letter["filename"])
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"GenAI request failed ({type(e).__name__}): {e}",
        ) from e

@router.post("/import-parse-cv" , response_model=CandidateDataSchema)
async def import_parse_cv(usecase: CvTextParserUsecaseDep, file: UploadFile = File(..., description="CV file (PDF or DOCX, max 5MB)"))->CandidateDataSchema: 
    try:
        content = await file.read()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read file: {e!s}",
        ) from e
    try:
        parsed_cv = await usecase.parse_imported_cv(content, file.filename)
        return CandidateDataSchema(**parsed_cv)
    except CVTextExtractionError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e
    

@router.post("/parse-selected-cv/{cvId}" , response_model=CandidateDataSchema)
async def parse_selected_cv(usecase: CvTextParserUsecaseDep, cvId: int)->CandidateDataSchema:
    try:
        parsed_cv = await usecase.parse_existing_cv(cvId)
        return CandidateDataSchema(**parsed_cv)
    except ResumeNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e




@router.post("/confirm-cl-generation")
async def save_as_pdf(body: PreviewResponse):

    try:
        pdf_bytes = generate_pdf_from_html(body.html)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={body.filename}.pdf"
        }
    )


def _build_cv_data(candidate_data: CandidateDataSchema) -> dict:
    """Convert CandidateDataSchema to the exact schema the Llama model was trained on."""
    contact = candidate_data.contactInfo
    return {
        "personal_information": {
            "full_name": candidate_data.fullName,
            "email": contact.email if contact else None,
            "phone": contact.phone if contact else None,
            "linkedin": next((u for u in (contact.urls or []) if "linkedin" in u.lower()), None) if contact else None,
            "github": next((u for u in (contact.urls or []) if "github" in u.lower()), None) if contact else None,
            "address": contact.location if contact else None,
            "summary": candidate_data.summary,
        },
        "education": [
            {
                "institution": e.university,
                "degree": e.degree,
                "field_of_study": e.major,
                "gpa": e.gpa,
                "graduation_year": e.graduationYear,
            }
            for e in (candidate_data.education or [])
        ] or None,
        "work_experience": [
            {
                "job_title": e.jobTitle,
                "company": e.company,
                "employment_type": None,
                "date_range": f"{e.startDate or ''} - {e.endDate or 'Present'}".strip(" -"),
                "description": " ".join(e.responsibilities) if e.responsibilities else None,
            }
            for e in (candidate_data.experience or [])
        ] or None,
        "skills": {
            "technical": candidate_data.technicalSkills or [],
            "soft": candidate_data.softSkills or [],
            "ai_automation": [],
        },
        "projects": [
            {
                "name": p.name,
                "description": p.description,
                "technologies": p.technologies,
                "date_range": f"{p.startDate or ''} - {p.endDate or ''}".strip(" -") or None,
                "url": p.url,
            }
            for p in (candidate_data.projects or [])
        ] or [],
        "certifications": [
            {
                "name": c.name,
                "issuer": c.issuer,
                "year": c.year,
            }
            for c in (candidate_data.certifications or [])
        ] or [],
    }


class AnalyzeCvRequest(BaseModel):
    """Accepts either flat CandidateDataSchema fields OR a nested cv_data wrapper."""
    cv_data: Optional[CandidateDataSchema] = None
    # flat fields (same as CandidateDataSchema) — populated when cv_data wrapper is NOT used
    fullName: Optional[str] = None
    jobTitle: Optional[str] = None
    contactInfo: Optional[object] = None
    summary: Optional[str] = None
    experience: Optional[list] = None
    education: Optional[list] = None
    technicalSkills: Optional[list] = None
    softSkills: Optional[list] = None
    projects: Optional[list] = None
    certifications: Optional[list] = None
    languages: Optional[list] = None

    def resolve(self) -> CandidateDataSchema:
        """Return the CandidateDataSchema regardless of which format was sent."""
        if self.cv_data is not None:
            return self.cv_data
        return CandidateDataSchema(**{
            k: v for k, v in self.model_dump().items()
            if k != "cv_data" and v is not None
        })


@router.post("/analyze-cv", response_model=AnalysisSchema)
async def analyze_cv_data(
    request: AnalyzeCvRequest,
    llama: LlamaClientDep,
) -> AnalysisSchema:
    """Analyze parsed CV data using the local Llama model. Returns ATS score and feedback.
    Accepts both formats:
      - Flat:   {"fullName": "...", "technicalSkills": [...], ...}
      - Wrapped: {"cv_data": {"fullName": "...", "technicalSkills": [...], ...}}
    """
    try:
        candidate_data = request.resolve()
        result = await llama.analyze(_build_cv_data(candidate_data))
        return AnalysisSchema(**result.get("analysis", {}))
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="CV analysis model is not running. Start it with: python sho8lmenna/server.py")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/analyze-cv/{cvId}", response_model=AnalysisSchema)
async def analyze_existing_cv(
    cvId: int,
    usecase: CvTextParserUsecaseDep,
    llama: LlamaClientDep,
) -> AnalysisSchema:
    """Parse an existing stored CV then analyze it with the local Llama model."""
    try:
        parsed_cv = await usecase.parse_existing_cv(cvId)
        candidate_data = CandidateDataSchema(**parsed_cv)
    except ResumeNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e

    try:
        result = await llama.analyze(_build_cv_data(candidate_data))
        return AnalysisSchema(**result.get("analysis", {}))
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="CV analysis model is not running. Start it with: python sho8lmenna/cv_api_server.py")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))