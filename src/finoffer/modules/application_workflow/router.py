import uuid

from fastapi import APIRouter, HTTPException, status

from finoffer.dependencies import DbSession, TenantId
from finoffer.modules.application_workflow import service
from finoffer.modules.application_workflow.schemas import (
    ApplicationCreate,
    ApplicationCreatedResponse,
    ApplicationResponse,
)

router = APIRouter()


@router.post(
    "",
    response_model=ApplicationCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_application(
    payload: ApplicationCreate,
    db: DbSession,
    tenant_id: TenantId,
) -> ApplicationCreatedResponse:
    application = await service.create_application(db, payload, tenant_id)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer or product not found",
        )
    return ApplicationCreatedResponse.model_validate(application)


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application_status(
    application_id: uuid.UUID,
    db: DbSession,
    tenant_id: TenantId,
) -> ApplicationResponse:
    application = await service.get_application(db, application_id, tenant_id)
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    return ApplicationResponse.model_validate(application)
