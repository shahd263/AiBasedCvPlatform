from typing import Annotated
from fastapi import APIRouter, Depends
from Application.Usecases.job_search_usecase import JobSearchUsecase
from api.schemas.linkedinSchema import LinkedInSearchQuery, LinkedInSearchResponse
from Core.dependencies import get_job_search_usecase

router = APIRouter(prefix="/scraping", tags=["scraping"])

JobSearchUsecaseDep = Annotated[JobSearchUsecase, Depends(get_job_search_usecase)]

@router.get("/Job-Search", response_model=LinkedInSearchResponse)
async def job_search(
    params:LinkedInSearchQuery,
    job_search_usecase: JobSearchUsecaseDep,
) -> LinkedInSearchResponse:
    data = await job_search_usecase.search(params)
    return LinkedInSearchResponse(platform="linkedin", count=len(data), results=data)