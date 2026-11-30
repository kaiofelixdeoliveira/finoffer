from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def list_customers() -> dict:  # type: ignore[type-arg]
    # TODO: implement
    return {"message": "customers — not implemented yet"}
