from fastapi import APIRouter

router = APIRouter()


@router.post("")
async def create_application() -> dict:  # type: ignore[type-arg]
    # TODO: implement — persist + outbox + return 202
    return {"message": "application — not implemented yet"}


@router.get("/{application_id}")
async def get_application_status(application_id: str) -> dict:  # type: ignore[type-arg]
    # TODO: implement
    return {"message": "application status — not implemented yet"}
