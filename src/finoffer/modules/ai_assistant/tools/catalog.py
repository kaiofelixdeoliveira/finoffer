"""Read-only tool catalog (ADR-016). Each tool wraps one deterministic service.

Rules enforced here:
- tenant_id is injected by the runtime, never read from model arguments.
- Arguments are validated by strict schemas (extra fields rejected).
- Engine ``detail`` fields (income, score) are never returned to the model (ADR-016, point 6).
- At most MAX_OFFERS offers are returned (ADR-016, point 7).
- At most MAX_CALLS tool calls per question (ADR-016, point 5).
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.application_workflow.service import get_application
from finoffer.modules.eligibility.service import evaluate_eligibility
from finoffer.modules.recommendation.service import get_offers

MAX_OFFERS = 5
MAX_CALLS = 4


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListOffersArgs(_Strict):
    customer_id: uuid.UUID


class CheckEligibilityArgs(_Strict):
    customer_id: uuid.UUID
    product_id: uuid.UUID


class GetApplicationStatusArgs(_Strict):
    application_id: uuid.UUID


class ToolError(Exception):
    """Returned to the model as a tool error; never exposes internal detail."""


async def list_offers(
    args: ListOffersArgs, tenant_id: uuid.UUID, db: AsyncSession
) -> dict[str, Any]:
    resp = await get_offers(args.customer_id, tenant_id, db)
    ordered = sorted(resp.offers, key=lambda o: (not o.eligible, -o.score, str(o.product_id)))
    return {
        "total_products": resp.total_products,
        "eligible_count": resp.eligible_count,
        "offers": [
            {
                "product_id": str(o.product_id),
                "product_name": o.product_name,
                "product_tipo": o.product_tipo,
                "eligible": o.eligible,
                "failed_rules": [c.rule for c in o.criteria if not c.passed],
            }
            for o in ordered[:MAX_OFFERS]
        ],
        "omitted_offers": max(0, len(ordered) - MAX_OFFERS),
    }


async def check_eligibility(
    args: CheckEligibilityArgs, tenant_id: uuid.UUID, db: AsyncSession
) -> dict[str, Any]:
    resp = await evaluate_eligibility(db, args.customer_id, args.product_id, tenant_id)
    return {
        "eligible": resp.eligible,
        "failed_rules": [c.rule for c in resp.criteria if not c.passed],
    }


async def get_application_status(
    args: GetApplicationStatusArgs, tenant_id: uuid.UUID, db: AsyncSession
) -> dict[str, Any]:
    app = await get_application(db, args.application_id, tenant_id)
    if app is None:
        raise ToolError("application not found")
    return {"application_id": str(args.application_id), "status": app.status}


Handler = Callable[[Any, uuid.UUID, AsyncSession], Awaitable[dict[str, Any]]]

CATALOG: dict[str, tuple[type[BaseModel], Handler]] = {
    "list_offers": (ListOffersArgs, list_offers),
    "check_eligibility": (CheckEligibilityArgs, check_eligibility),
    "get_application_status": (GetApplicationStatusArgs, get_application_status),
}


class ToolBudget:
    """Counts every tool call made for one question, including calls in the same model turn."""

    def __init__(self, limit: int = MAX_CALLS) -> None:
        self.limit = limit
        self.used = 0

    def take(self) -> bool:
        if self.used + 1 > self.limit:
            return False
        self.used += 1
        return True


async def run_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    tenant_id: uuid.UUID,
    db: AsyncSession,
    budget: ToolBudget,
) -> dict[str, Any]:
    """Runs one tool call. Errors are returned as {"error": ...}, never raised to the model."""
    if not budget.take():
        return {"error": "tool call budget exceeded"}
    entry = CATALOG.get(name)
    if entry is None:
        return {"error": "unknown tool"}
    schema, handler = entry
    try:
        args = schema.model_validate(arguments)
    except ValidationError:
        return {"error": "invalid arguments"}
    try:
        return await handler(args, tenant_id, db)
    except ToolError as exc:
        return {"error": str(exc)}
    except HTTPException:
        # Services answer 404 for ids outside the tenant; the model gets a generic error only.
        return {"error": "not found"}
