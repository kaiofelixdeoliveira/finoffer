"""
Controlled tools for the assistant (AIA-05, FR-14).

Every tool is a thin, read-only adapter over an existing deterministic service. The assistant
*presents* what the engine returned; it never decides eligibility, approves a proposal or
calculates anything (INV-03, AGENTS.md).

Invariants:
- ``tenant_id`` comes from the request context (``ToolContext``), never from the model. Every
  argument model forbids extra fields, so a model-supplied ``tenant_id`` is rejected, and no
  published JSON schema declares it.
- Tools are an allow-list: a call to any other name is rejected without side effects.
- No PII in logs, spans or metrics: only the tool name, outcome and ``tenant_id`` are recorded,
  never arguments or results.
"""

import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.ai_assistant.providers.base import ToolCall, ToolDefinition
from finoffer.modules.application_workflow.service import get_application
from finoffer.modules.eligibility.service import evaluate_eligibility
from finoffer.modules.recommendation.service import get_offers

logger = structlog.get_logger(__name__)

Outcome = Literal["ok", "unknown_tool", "invalid_arguments", "not_found", "error"]


@dataclass(frozen=True)
class ToolContext:
    """Per-request context. ``tenant_id`` must come from ``get_tenant_id()``."""

    db: AsyncSession
    tenant_id: uuid.UUID


@dataclass(frozen=True)
class ToolResult:
    tool_call_id: str
    outcome: Outcome
    content: str  # JSON string, ready to be sent back as a ``tool`` message

    @property
    def is_error(self) -> bool:
        return self.outcome != "ok"


class _StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EligibilityResultArgs(_StrictArgs):
    customer_id: uuid.UUID
    product_id: uuid.UUID


class OffersArgs(_StrictArgs):
    customer_id: uuid.UUID


class ProposalStatusArgs(_StrictArgs):
    proposal_id: uuid.UUID


Handler = Callable[[Any, ToolContext], Awaitable[BaseModel]]


class ProposalStatusResult(BaseModel):
    proposal_id: uuid.UUID
    status: str


async def _eligibility_result(args: EligibilityResultArgs, ctx: ToolContext) -> BaseModel:
    return await evaluate_eligibility(ctx.db, args.customer_id, args.product_id, ctx.tenant_id)


async def _offers(args: OffersArgs, ctx: ToolContext) -> BaseModel:
    return await get_offers(args.customer_id, ctx.tenant_id, ctx.db)


async def _proposal_status(args: ProposalStatusArgs, ctx: ToolContext) -> BaseModel:
    application = await get_application(ctx.db, args.proposal_id, ctx.tenant_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Proposal not found")
    return ProposalStatusResult(proposal_id=application.id, status=application.status)


@dataclass(frozen=True)
class _Tool:
    name: str
    description: str
    args_model: type[_StrictArgs]
    handler: Handler

    def definition(self) -> ToolDefinition:
        schema = self.args_model.model_json_schema()
        schema.pop("title", None)
        schema["additionalProperties"] = False
        return ToolDefinition(name=self.name, description=self.description, parameters=schema)


_TOOLS: tuple[_Tool, ...] = (
    _Tool(
        name="get_eligibility_result",
        description=(
            "Returns the eligibility result computed by the deterministic engine for a customer "
            "and a product, with the per-criterion outcome. Present it as is: never recompute, "
            "override or predict it."
        ),
        args_model=EligibilityResultArgs,
        handler=_eligibility_result,
    ),
    _Tool(
        name="list_offers",
        description=(
            "Returns the ranked offers the recommendation engine computed for a customer. "
            "Present them as is: never re-rank, recalculate scores or promise approval."
        ),
        args_model=OffersArgs,
        handler=_offers,
    ),
    _Tool(
        name="get_proposal_status",
        description=(
            "Returns the current status of a proposal. Read-only: it cannot approve, reject "
            "or change a proposal."
        ),
        args_model=ProposalStatusArgs,
        handler=_proposal_status,
    ),
)

_BY_NAME: dict[str, _Tool] = {t.name: t for t in _TOOLS}


def tool_definitions() -> list[ToolDefinition]:
    """Strict JSON-schema definitions to hand to ``LLMProvider.complete(tools=...)``."""
    return [t.definition() for t in _TOOLS]


def _error(call_id: str, outcome: Outcome, message: str) -> ToolResult:
    return ToolResult(call_id, outcome, json.dumps({"error": message}))


async def execute_tool(call: ToolCall, ctx: ToolContext) -> ToolResult:
    """Validate and run one model-requested tool call; never raises for model-caused errors."""
    tool = _BY_NAME.get(call.name)
    if tool is None:
        return _finish(ctx, call, _error(call.id, "unknown_tool", "Unknown tool"))
    try:
        args = tool.args_model.model_validate(call.arguments)
    except ValidationError as exc:
        # Report only field names and error types: input values may carry PII.
        fields = sorted({".".join(str(p) for p in e["loc"]) or "arguments" for e in exc.errors()})
        return _finish(
            ctx, call, _error(call.id, "invalid_arguments", f"Invalid arguments: {fields}")
        )
    try:
        result = await tool.handler(args, ctx)
    except HTTPException as exc:
        if exc.status_code == 404:
            return _finish(ctx, call, _error(call.id, "not_found", "Resource not found"))
        return _finish(ctx, call, _error(call.id, "error", "Tool failed"))
    return _finish(ctx, call, ToolResult(call.id, "ok", result.model_dump_json()))


def _finish(ctx: ToolContext, call: ToolCall, result: ToolResult) -> ToolResult:
    # Never log arguments or content: they can contain customer data.
    tool = call.name if call.name in _BY_NAME else "unknown"
    logger.info("ai_tool_executed", tool=tool, outcome=result.outcome, tenant_id=str(ctx.tenant_id))
    return result
