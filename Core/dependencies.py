"""Dependency injection for FastAPI."""
import asyncio
from typing import Annotated
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from playwright.async_api import Browser
from sqlalchemy.ext.asyncio import AsyncSession
from Application.DTOs.AuthResultDTO import AuthResult
from Application.Services.AutoFillService import AutoFillService
from Application.Services.AuthenticationService import AuthenticationService
from Application.Services.AiService import AiService
from Application.Services.ResumeService import ResumeService
from Application.Services.AnalysisService import AnalysisService
from Application.Services.TemplateService import TemplateService
from Application.Services.FileParserService import FileParserService
from Application.Services.fileStorageService import FileStorageService
from Application.Usecases.job_search_usecase import JobSearchUsecase
from Application.Usecases.run_autofill_usecase import RunAutofillUsecase
from Application.Usecases.upload_cv_usecase import UploadCvUsecase
from Infrastructure.Database.database import get_db
from Infrastructure.Ai.AnthropicClient import AnthropicClient
from Infrastructure.Ai.LlamaClient import LlamaClient
from Infrastructure.Repositories.resume_repository import ResumeRepository
from Infrastructure.Repositories.analysis_repository import AnalysisRepository
from Infrastructure.Repositories.application_repository import ApplicationRepository
from Infrastructure.Repositories.template_repository import TemplateRepository
from Infrastructure.Repositories.user_repository import UserRepository
from Application.Usecases.preview_Usecase import GeneratePreviewUsecase
from Application.Usecases.cvTextParserUsecase import CvTextParserUsecase
from Application.Services.linkedinScraperService import LinkedinScraperService
from Infrastructure.Ai.Gemini_Client import GeminiClient


security_scheme = HTTPBearer(auto_error=False)


def get_user_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserRepository:
    """Provide UserRepository implementation."""
    return UserRepository(db)


def get_authentication_service(
    repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> AuthenticationService:
    """Provide AuthenticationService."""
    return AuthenticationService(repo)


def get_resume_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResumeRepository:
    """Provide ResumeRepository implementation."""
    return ResumeRepository(db)


def get_file_parser_service() -> FileParserService:
    return FileParserService()

def get_file_storage_service() -> FileStorageService:
    return FileStorageService()

def get_resume_service(
    repo: Annotated[ResumeRepository, Depends(get_resume_repository)],
    file_storage: Annotated[FileStorageService, Depends(get_file_storage_service)],
) -> ResumeService:
    """Provide ResumeService."""
    return ResumeService(repo, file_storage)


def get_analysis_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AnalysisRepository:
    """Provide AnalysisRepository implementation."""
    return AnalysisRepository(db)


def get_analysis_service(
    repo: Annotated[AnalysisRepository, Depends(get_analysis_repository)],
) -> AnalysisService:
    """Provide AnalysisService."""
    return AnalysisService(repo)


def get_template_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TemplateRepository:
    """Provide TemplateRepository implementation."""
    return TemplateRepository(db)


def get_template_service(
    repo: Annotated[TemplateRepository, Depends(get_template_repository)],
) -> TemplateService:
    """Provide TemplateService."""
    return TemplateService(repo)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)],
    auth_service: Annotated[AuthenticationService, Depends(get_authentication_service)],
) -> AuthResult:
    """Extract Bearer token and return current user or raise 401."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    result = await auth_service.get_current_user(token=credentials.credentials)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return result



def get_ai_service() -> AiService:
    return AiService(
        client=GeminiClient(),
        autofill_client=AnthropicClient(),
    )


def get_llama_client() -> LlamaClient:
    return LlamaClient()



def get_preview_usecase(
    ai_service: Annotated[AiService, Depends(get_ai_service)],
    template_service: Annotated[TemplateService, Depends(get_template_service)],
    resume_service: Annotated[ResumeService, Depends(get_resume_service)],
) -> GeneratePreviewUsecase:
    return GeneratePreviewUsecase(ai_service, template_service, resume_service)

def get_cv_text_parser_usecase(
    ai_service: Annotated[AiService, Depends(get_ai_service)],
    resume_service: Annotated[ResumeService, Depends(get_resume_service)],
    file_parser_service: Annotated[FileParserService, Depends(get_file_parser_service)],
) -> CvTextParserUsecase:
    return CvTextParserUsecase(ai_service, resume_service, file_parser_service)

def get_linkedin_scraper_service() -> LinkedinScraperService:
    return LinkedinScraperService()

def get_browser(request: Request) -> Browser:
    browser = getattr(request.app.state, "browser", None)
    if browser is None:
        raise HTTPException(status_code=503, detail="Browser not initialized")
    return browser


def get_scrape_semaphore(request: Request) -> asyncio.Semaphore:
    sem = getattr(request.app.state, "scrape_semaphore", None)
    if sem is None:
        raise HTTPException(status_code=503, detail="Semaphore not initialized")
    return sem

def get_job_search_usecase(
    scraper: Annotated[LinkedinScraperService, Depends(get_linkedin_scraper_service)],
    browser: Annotated[Browser, Depends(get_browser)],
    semaphore: Annotated[asyncio.Semaphore, Depends(get_scrape_semaphore)],
    resume_service: Annotated[ResumeService, Depends(get_resume_service)],
) -> JobSearchUsecase:
    return JobSearchUsecase(scraper, browser, semaphore, resume_service)

def get_upload_cv_usecase(
    resume_service: Annotated[ResumeService, Depends(get_resume_service)],
    file_parser_service: Annotated[FileParserService, Depends(get_file_parser_service)],
    file_storage_service: Annotated[FileStorageService, Depends(get_file_storage_service)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
) -> UploadCvUsecase:
    return UploadCvUsecase(resume_service, file_parser_service, file_storage_service, ai_service)

def get_application_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApplicationRepository:
    return ApplicationRepository(db)

def get_auto_fill_service() -> AutoFillService:
    return AutoFillService()

def get_run_autofill_usecase(
    auto_fill_service: Annotated[AutoFillService, Depends(get_auto_fill_service)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
    resume_service: Annotated[ResumeService, Depends(get_resume_service)],
    application_repo: Annotated[ApplicationRepository, Depends(get_application_repository)],
) -> RunAutofillUsecase:
    return RunAutofillUsecase(auto_fill_service, ai_service, resume_service, application_repo)