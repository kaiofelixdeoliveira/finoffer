import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from finoffer.modules.ai_assistant.tools import catalog
from finoffer.modules.ai_assistant.tools.catalog import MAX_CALLS, MAX_OFFERS, ToolBudget, run_tool

TENANT = uuid.UUID(int=0xA)
CUSTOMER = uuid.UUID(int=0xC1)
PRODUCT = uuid.UUID(int=0xB1)
APP = uuid.UUID(int=0xE1)
SECRET_INCOME = "renda R$ 98.765"


def _crit(rule: str, passed: bool) -> SimpleNamespace:
    return SimpleNamespace(rule=rule, passed=passed, detail=SECRET_INCOME)


def _offer(i: int) -> SimpleNamespace:
    eligible = i % 2 == 0
    return SimpleNamespace(
        product_id=uuid.UUID(int=i),
        product_name=f"P{i}",
        product_tipo="cartao",
        eligible=eligible,
        score=float(i),
        criteria=[_crit("renda", eligible)],
    )


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    seen: list[uuid.UUID] = []

    async def fake_offers(customer_id: uuid.UUID, tenant_id: uuid.UUID, db: object) -> Any:
        seen.append(tenant_id)
        offers = [_offer(i) for i in range(1, 9)]
        return SimpleNamespace(total_products=8, eligible_count=4, offers=offers)

    async def fake_elig(db: object, c: uuid.UUID, p: uuid.UUID, tenant_id: uuid.UUID) -> Any:
        seen.append(tenant_id)
        return SimpleNamespace(
            eligible=False, criteria=[_crit("score", False), _crit("renda", True)]
        )

    async def fake_app(db: object, a: uuid.UUID, tenant_id: uuid.UUID) -> Any:
        seen.append(tenant_id)
        return SimpleNamespace(status="processing") if a == APP else None

    monkeypatch.setattr(catalog, "get_offers", fake_offers)
    monkeypatch.setattr(catalog, "evaluate_eligibility", fake_elig)
    monkeypatch.setattr(catalog, "get_application", fake_app)
    return seen


async def _run(name: str, args: dict[str, Any], budget: ToolBudget | None = None) -> dict[str, Any]:
    return await run_tool(name, args, tenant_id=TENANT, db=None, budget=budget or ToolBudget())  # type: ignore[arg-type]


async def test_list_offers_returns_at_most_five_eligible_first(stub: list[uuid.UUID]) -> None:
    out = await _run("list_offers", {"customer_id": str(CUSTOMER)})
    assert len(out["offers"]) == MAX_OFFERS
    assert all(o["eligible"] for o in out["offers"][:4])
    assert out["omitted_offers"] == 3


async def test_engine_detail_never_reaches_the_model(stub: list[uuid.UUID]) -> None:
    for name, args in [
        ("list_offers", {"customer_id": str(CUSTOMER)}),
        ("check_eligibility", {"customer_id": str(CUSTOMER), "product_id": str(PRODUCT)}),
    ]:
        out = await _run(name, args)
        assert SECRET_INCOME not in str(out)
        assert "detail" not in str(out)


async def test_check_eligibility_returns_failed_rule_names(stub: list[uuid.UUID]) -> None:
    out = await _run(
        "check_eligibility", {"customer_id": str(CUSTOMER), "product_id": str(PRODUCT)}
    )
    assert out == {"eligible": False, "failed_rules": ["score"]}


async def test_tenant_comes_from_runtime_not_from_model(stub: list[uuid.UUID]) -> None:
    out = await _run("list_offers", {"customer_id": str(CUSTOMER), "tenant_id": str(uuid.uuid4())})
    assert out == {"error": "invalid arguments"}
    assert stub == []


async def test_status_lookup_is_tenant_scoped_and_returns_status_only(
    stub: list[uuid.UUID],
) -> None:
    out = await _run("get_application_status", {"application_id": str(APP)})
    assert out == {"application_id": str(APP), "status": "processing"}
    assert stub == [TENANT]


async def test_unknown_application_is_a_plain_error(stub: list[uuid.UUID]) -> None:
    out = await _run("get_application_status", {"application_id": str(uuid.uuid4())})
    assert out == {"error": "application not found"}


async def test_model_cannot_invoke_a_write_tool(stub: list[uuid.UUID]) -> None:
    assert await _run("approve_application", {"application_id": str(APP)}) == {
        "error": "unknown tool"
    }


@pytest.mark.parametrize(
    "bad", [{}, {"customer_id": "not-a-uuid"}, {"customer_id": str(CUSTOMER), "x": 1}]
)
async def test_invalid_arguments_are_rejected(stub: list[uuid.UUID], bad: dict[str, Any]) -> None:
    assert await _run("list_offers", bad) == {"error": "invalid arguments"}


async def test_budget_limits_total_calls_per_question(stub: list[uuid.UUID]) -> None:
    budget = ToolBudget()
    results = [
        await _run("list_offers", {"customer_id": str(CUSTOMER)}, budget)
        for _ in range(MAX_CALLS + 2)
    ]
    assert sum("error" not in r for r in results) == MAX_CALLS
    assert results[-1] == {"error": "tool call budget exceeded"}


async def test_service_404_becomes_a_generic_tool_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi import HTTPException

    async def missing(customer_id: uuid.UUID, tenant_id: uuid.UUID, db: object) -> Any:
        raise HTTPException(status_code=404, detail="Customer not found")

    monkeypatch.setattr(catalog, "get_offers", missing)
    out = await _run("list_offers", {"customer_id": str(CUSTOMER)})
    assert out == {"error": "not found"}
