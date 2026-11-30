from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def list_products() -> dict:  # type: ignore[type-arg]
    # TODO: implement
    return {"message": "products — not implemented yet"}
