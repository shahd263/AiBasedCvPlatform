"""Analysis API routes (create, list, get by id, delete)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from Application.DTOs.AuthResultDTO import AuthResult
from Application.Services.AnalysisService import AnalysisNotFoundError, AnalysisService
from api.schemas.analysisSchema import AddAnalysisRequest, AnalysisRecordResponse, DeleteAnalysisResponse
from Core.dependencies import get_analysis_service, get_current_user

router = APIRouter(tags=["analysis"])

AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
CurrentUser = Annotated[AuthResult, Depends(get_current_user)]


def _analysis_to_response(analysis) -> AnalysisRecordResponse:
    return AnalysisRecordResponse(
        id=analysis.id,
        user_id=analysis.user_id,
        filename=analysis.filename,
        score=analysis.score,
        analysis_json=analysis.analysis_json,
        created_at=analysis.created_at,
    )


@router.post("/analysis", response_model=AnalysisRecordResponse, status_code=status.HTTP_201_CREATED)
async def add_analysis(
    body: AddAnalysisRequest,
    current_user: CurrentUser,
    analysis_service: AnalysisServiceDep,
) -> AnalysisRecordResponse:
    """Create a saved analysis for the current user."""
    analysis = await analysis_service.add_analysis(
        user_id=current_user.id,
        analysis_json=body.analysis_json,
        filename=body.filename,
        score=body.score,
    )
    return _analysis_to_response(analysis)


@router.get("/analysis", response_model=list[AnalysisRecordResponse])
async def get_user_analyses(
    current_user: CurrentUser,
    analysis_service: AnalysisServiceDep,
) -> list[AnalysisRecordResponse]:
    """Return all saved analyses for the current user."""
    rows = await analysis_service.get_all_by_user_id(current_user.id)
    return [_analysis_to_response(a) for a in rows]


@router.get("/analysis/{analysis_id}", response_model=AnalysisRecordResponse)
async def get_analysis_by_id(
    analysis_id: int,
    current_user: CurrentUser,
    analysis_service: AnalysisServiceDep,
) -> AnalysisRecordResponse:
    """Return one analysis by id. 404 if missing or not owned by the current user."""
    try:
        analysis = await analysis_service.get_by_id(analysis_id)
    except AnalysisNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    if analysis.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    return _analysis_to_response(analysis)


@router.delete("/analysis/{analysis_id}", response_model=DeleteAnalysisResponse)
async def delete_analysis(
    analysis_id: int,
    current_user: CurrentUser,
    analysis_service: AnalysisServiceDep,
) -> DeleteAnalysisResponse:
    """Delete an analysis. 404 if missing or not owned by the current user."""
    try:
        analysis = await analysis_service.get_by_id(analysis_id)
    except AnalysisNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    if analysis.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    await analysis_service.delete(analysis_id)
    return DeleteAnalysisResponse(message="Analysis deleted successfully")
