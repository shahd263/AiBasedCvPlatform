"""CV upload and Resume API routes."""
from io import BytesIO
from typing import Annotated
from fastapi import APIRouter, Depends, File, HTTPException, status, UploadFile
from starlette.responses import FileResponse, StreamingResponse
from Application.Usecases.upload_cv_usecase import UploadCvUsecase
from api.schemas.resumeSchema import (
    AddCvRequest,
    DeleteResumeResponse,
    ResumeListResponse,
    ResumeResponse,
    UpdateFileNameRequest,
)
from Application.DTOs.AuthResultDTO import AuthResult
from Application.Services.ResumeService import (
    ResumeFileNotFoundError,
    ResumeNotFoundError,
    ResumeService,
    InvalidCVFileError,
    CVTextExtractionError,
    PdfGenerationError,
)
from Core.dependencies import get_current_user, get_resume_service, get_upload_cv_usecase
from api.schemas.templateSchema import PreviewResponse
router = APIRouter(tags=["resume"])

ResumeServiceDep = Annotated[ResumeService, Depends(get_resume_service)]
CurrentUser = Annotated[AuthResult, Depends(get_current_user)]
UploadCvUsecaseDep = Annotated[UploadCvUsecase, Depends(get_upload_cv_usecase)]


def _resume_entity_to_response(resume) -> ResumeResponse:
    """Map domain Resume entity to Pydantic ResumeResponse."""
    return ResumeResponse(
        id=resume.id,
        user_id=resume.user_id,
        file_name=resume.file_name,
        file_path=resume.file_path,
        keyword=resume.keyword,
        location=resume.location,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
        extracted_text=resume.extracted_text,
        CvJson=resume.CvJson,
    )


def _resume_entity_to_list_response(resume) -> ResumeListResponse:
    """Map domain Resume entity to lightweight resume list response."""
    return ResumeListResponse(
        id=resume.id,
        user_id=resume.user_id,
        file_name=resume.file_name,
        file_path=resume.file_path,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )


@router.post("/upload-cv", response_model=ResumeResponse)
async def upload_cv(
    current_user: CurrentUser,
    usecase: UploadCvUsecaseDep,
    file: UploadFile = File(..., description="CV file (PDF or DOCX, max 5MB)"),
) -> ResumeResponse:
    """
    Upload a CV file (PDF or DOCX, max 5MB). Validation and extraction are done in the service.
    Requires authentication.
    """
    try:
        content = await file.read()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read file: {e!s}",
        ) from e

    try:
        resume = await usecase.upload_cv(
            user_id=current_user.id,
            file_content=content,
            filename=file.filename or "document",
        )
    except InvalidCVFileError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e
    except CVTextExtractionError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message) from e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e

    return _resume_entity_to_response(resume)


@router.post("/confirm-cv-generation")
async def save_as_pdf(usecase: UploadCvUsecaseDep, body: PreviewResponse ,current_user: CurrentUser):

    try:
        pdf_bytes = await usecase.generate_pdf_from_html(body.html, body.filename, current_user.id)
    except PdfGenerationError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=e.message) from e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={body.filename}.pdf"
        }
    )

@router.get("/resumes/{resume_id}/download")
async def download_resume(
    resume_id: int,
    current_user: CurrentUser,
    resume_service: ResumeServiceDep,
):
    """Download a resume file by id for the current user."""
    try:
        file_path, download_name = await resume_service.prepare_resume_download(
            resume_id=resume_id,
            user_id=current_user.id,
        )
    except ResumeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    except ResumeFileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    return FileResponse(path=file_path, filename=download_name, media_type="application/octet-stream")

# --- Resume CRUD ---


@router.get("/resumes", response_model=list[ResumeListResponse])
async def get_user_resumes(
    current_user: CurrentUser,
    resume_service: ResumeServiceDep,
) -> list[ResumeListResponse]:
    """Return all resumes that belong to the current user."""
    resumes = await resume_service.get_user_resumes(current_user.id)
    return [_resume_entity_to_list_response(r) for r in resumes]


@router.get("/resumes/{resume_id}", response_model=ResumeResponse)
async def get_resume_by_id(
    resume_id: int,
    current_user: CurrentUser,
    resume_service: ResumeServiceDep,
) -> ResumeResponse:
    """Return a resume by id. 404 if not found or not owned by current user."""
    try:
        resume = await resume_service.get_resume_by_id(resume_id)
    except ResumeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    if resume.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return _resume_entity_to_response(resume)




@router.post("/resumes", response_model=ResumeResponse)
async def add_cv(
    body: AddCvRequest,
    current_user: CurrentUser,
    resume_service: ResumeServiceDep,
) -> ResumeResponse:
    """Create a new resume (file_path, optional file_name and extracted_text) for the current user."""
    resume = await resume_service.add_cv(
        user_id=current_user.id,
        file_path=body.file_path,
        file_name=body.file_name,
        extracted_text=body.extracted_text,
        keyword=body.keyword,
        CvJson=body.CvJson,
        location=body.location,
    )
    return _resume_entity_to_response(resume)


@router.delete("/resumes/{resume_id}", response_model=DeleteResumeResponse)
async def delete_cv(
    resume_id: int,
    current_user: CurrentUser,
    resume_service: ResumeServiceDep,
) -> DeleteResumeResponse:
    """Delete a resume. 404 if not found or not owned by current user."""
    try:
        resume = await resume_service.get_resume_by_id(resume_id)
    except ResumeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    if resume.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    await resume_service.delete_cv(resume_id)
    return DeleteResumeResponse(message="Resume deleted successfully")


@router.patch("/resumes/{resume_id}/file-name", response_model=ResumeResponse)
async def update_file_name(
    resume_id: int,
    body: UpdateFileNameRequest,
    current_user: CurrentUser,
    resume_service: ResumeServiceDep,
) -> ResumeResponse:
    """Update file name (and rename file on disk). 404 if not found or not owned by current user."""
    try:
        resume = await resume_service.get_resume_by_id(resume_id)
    except ResumeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    if resume.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    resume = await resume_service.update_file_name(resume_id, body.new_file_name)
    return _resume_entity_to_response(resume)
