from fastapi import APIRouter

router = APIRouter()


@router.post("/evaluate")
async def evaluate_eligibility() -> dict:  # type: ignore[type-arg]
    # TODO: implement deterministic eligibility evaluation
    return {"message": "eligibility — not implemented yet"}
