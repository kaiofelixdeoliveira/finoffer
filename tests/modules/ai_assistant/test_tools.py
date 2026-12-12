"""AIA-05 — controlled tools: strict schemas, tenant from context, no decisions, no PII in logs."""

from structlog.testing import capture_logs

from finoffer.modules.ai_assistant.providers.base import ToolCall
from finoffer.modules.ai_assistant.tools import ToolContext, execute_tool, tool_definitions
from finoffer.modules.customer.models import Customer  # noqa: F401  (register metadata)
from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

CUSTOMER = {
    "nome": "Maria Souza",
    "cpf_hash": "hashvalid123",
    "score_credito": 750,
    "renda_mensal": "5000.00",
    "segmento": "premium",
    "historico_produtos": [],
}
PRODUCT = {
    "nome": "Crédito Premium",
    "slug": "credito-premium",
    "tipo": "credito_pessoal",
    "eligibility_rules": {"score_minimo": 500, "renda_minima": 3000.0},
}


async def _seed(client):
    cid = (await client.post("/v1/customers", json=CUSTOMER)).json()["id"]
    pid = (await client.post("/v1/products", json=PRODUCT)).json()["id"]
    return cid, pid


def _ctx(db_session, tenant=TEST_TENANT_ID):
    return ToolContext(db=db_session, tenant_id=tenant)


def test_definitions_are_strict_and_never_expose_tenant_id():
    defs = tool_definitions()
    assert {d.name for d in defs} == {
        "get_eligibility_result",
        "list_offers",
        "get_proposal_status",
    }
    for d in defs:
        assert d.parameters["additionalProperties"] is False
        assert "tenant_id" not in d.parameters["properties"]
        assert set(d.parameters["required"]) == set(d.parameters["properties"])


async def test_eligibility_returns_engine_result(client, db_session):
    cid, pid = await _seed(client)
    res = await execute_tool(
        ToolCall("c1", "get_eligibility_result", {"customer_id": cid, "product_id": pid}),
        _ctx(db_session),
    )
    assert res.outcome == "ok" and res.tool_call_id == "c1"
    assert '"eligible":true' in res.content


async def test_list_offers_and_proposal_status(client, db_session):
    cid, pid = await _seed(client)
    offers = await execute_tool(
        ToolCall("c", "list_offers", {"customer_id": cid}), _ctx(db_session)
    )
    assert offers.outcome == "ok" and "offers" in offers.content
    r = await client.post("/v1/applications", json={"customer_id": cid, "product_id": pid})
    app_id = r.json()["id"]
    st = await execute_tool(
        ToolCall("c", "get_proposal_status", {"proposal_id": app_id}), _ctx(db_session)
    )
    assert st.outcome == "ok" and "PENDING" in st.content


async def test_model_supplied_tenant_id_is_rejected(client, db_session):
    cid, _ = await _seed(client)
    res = await execute_tool(
        ToolCall("c", "list_offers", {"customer_id": cid, "tenant_id": str(OTHER_TENANT_ID)}),
        _ctx(db_session),
    )
    assert res.outcome == "invalid_arguments" and res.is_error
    assert "tenant_id" in res.content


async def test_other_tenant_context_cannot_see_data(client, db_session):
    cid, pid = await _seed(client)
    res = await execute_tool(
        ToolCall("c", "get_eligibility_result", {"customer_id": cid, "product_id": pid}),
        _ctx(db_session, OTHER_TENANT_ID),
    )
    assert res.outcome == "not_found"


async def test_unknown_or_deciding_tools_are_rejected(db_session):
    for name in ("approve_proposal", "calculate_installment", "evaluate_eligibility"):
        res = await execute_tool(ToolCall("c", name, {}), _ctx(db_session))
        assert res.outcome == "unknown_tool"


async def test_invalid_uuid_error_does_not_echo_values(db_session):
    res = await execute_tool(
        ToolCall("c", "list_offers", {"customer_id": "Maria Souza 123.456.789-00"}),
        _ctx(db_session),
    )
    assert res.outcome == "invalid_arguments"
    assert "Maria" not in res.content and "123.456" not in res.content


async def test_logs_carry_no_arguments_or_results(client, db_session):
    cid, pid = await _seed(client)
    with capture_logs() as logs:
        await execute_tool(
            ToolCall("c", "get_eligibility_result", {"customer_id": cid, "product_id": pid}),
            _ctx(db_session),
        )
    assert logs == [
        {
            "event": "ai_tool_executed",
            "log_level": "info",
            "tool": "get_eligibility_result",
            "outcome": "ok",
            "tenant_id": str(TEST_TENANT_ID),
        }
    ]
    blob = str(logs)
    assert cid not in blob and pid not in blob
