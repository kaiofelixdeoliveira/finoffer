from fastapi import APIRouter

router = APIRouter()


@router.post("/impressions")
async def record_impression() -> dict:  # type: ignore[type-arg]
    # TODO: implement impression tracking
    return {"message": "impression — not implemented yet"}


@router.post("/clicks")
async def record_click() -> dict:  # type: ignore[type-arg]
    # TODO: implement click tracking
    return {"message": "click — not implemented yet"}
