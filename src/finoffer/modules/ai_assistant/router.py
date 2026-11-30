from fastapi import APIRouter

router = APIRouter()


@router.post("/chat")
async def chat() -> dict:  # type: ignore[type-arg]
    # TODO: implement — RFC-002 (LLM provider) must be approved first
    return {"message": "ai assistant — not implemented yet (RFC-002 pending)"}
