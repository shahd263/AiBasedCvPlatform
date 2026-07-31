"""Application history routes."""
from typing import Annotated, Any
from fastapi import APIRouter, Depends
from Application.DTOs.AuthResultDTO import AuthResult
from Core.dependencies import get_application_repository, get_current_user
from Infrastructure.Repositories.application_repository import ApplicationRepository

router = APIRouter(tags=["applications"])

ApplicationRepoDep = Annotated[ApplicationRepository, Depends(get_application_repository)]
CurrentUser = Annotated[AuthResult, Depends(get_current_user)]


@router.get("/applications")
async def get_applications(
    current_user: CurrentUser,
    repo: ApplicationRepoDep,
) -> list[dict[str, Any]]:
    applications = await repo.get_all_by_user(current_user.id)
    return [
        {
            "id": a.id,
            "job_url": a.job_url,
            "resume_id": a.resume_id,
            "status": a.status,
            "fields_succeeded": a.fields_succeeded,
            "fields_failed": a.fields_failed,
            "fields_skipped": a.fields_skipped,
            "pages_filled": a.pages_filled,
            "applied_at": a.applied_at.isoformat(),
        }
        for a in applications
    ]
