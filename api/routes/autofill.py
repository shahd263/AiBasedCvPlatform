import logging
from typing import Annotated, Any
from fastapi import APIRouter, Depends, HTTPException

logger = logging.getLogger(__name__)

from Application.Services.ResumeService import ResumeNotFoundError
from Application.Exceptions.autofill_errors import (
    AuthenticationRequiredError,
    FormNotFoundError,
    NetworkInstabilityError,
)
from Application.Usecases.run_autofill_usecase import RunAutofillUsecase
from Core.dependencies import get_run_autofill_usecase
from api.schemas.linkedinSchema import AutofillRequest


router = APIRouter(tags=["autofill"])

RunAutofillUsecaseDep = Annotated[RunAutofillUsecase, Depends(get_run_autofill_usecase)]


@router.post("/autofill/preview")
async def autofill_preview(
    request: AutofillRequest,
    run_autofill_usecase: RunAutofillUsecaseDep,
) -> dict[str, Any]:
    try:
        fields = await run_autofill_usecase.preview_autofill(request.url, request.resume_id)
        return {
            "fields": fields,
            "total_fields": len(fields),
            "available": sum(1 for f in fields if f["available"]),
        }
    except ResumeNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except NetworkInstabilityError as e:
        raise HTTPException(status_code=502, detail={"code": "network_instability", "message": str(e)}) from e
    except AuthenticationRequiredError as e:
        raise HTTPException(status_code=401, detail={"code": "authentication_required", "message": str(e)}) from e
    except FormNotFoundError as e:
        raise HTTPException(status_code=422, detail={"code": "form_not_found", "message": str(e)}) from e
    except Exception as e:
        logger.error("Preview error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"An error occurred: {str(e)}") from e


@router.post("/autofill")
async def autofill(
    request: AutofillRequest,
    run_autofill_usecase: RunAutofillUsecaseDep,
) -> dict[str, Any]:
    try:
        return await run_autofill_usecase.run_autofill(request.url, request.resume_id, overrides=request.overrides)
    except ResumeNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except NetworkInstabilityError as e:
        raise HTTPException(
            status_code=502,
            detail={"code": "network_instability", "message": str(e)},
        ) from e
    except AuthenticationRequiredError as e:
        raise HTTPException(
            status_code=401,
            detail={"code": "authentication_required", "message": str(e)},
        ) from e
    except FormNotFoundError as e:
        raise HTTPException(
            status_code=422,
            detail={"code": "form_not_found", "message": str(e)},
        ) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"An error occurred: {str(e)}") from e

