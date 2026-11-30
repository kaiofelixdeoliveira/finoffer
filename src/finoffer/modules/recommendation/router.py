from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def get_offers() -> dict:  # type: ignore[type-arg]
    # TODO: implement recommendation flow
    return {"message": "offers — not implemented yet"}
