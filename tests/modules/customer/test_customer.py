"""Unit tests for CUST-01 — Customer CRUD with tenant isolation."""

import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

VALID_PAYLOAD = {
    "nome": "João Silva",
    "cpf_hash": "abc123hash",
    "score_credito": 750,
    "renda_mensal": "5000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}


# ── Create ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_customer_returns_201(client: AsyncClient) -> None:
    response = await client.post("/v1/customers", json=VALID_PAYLOAD)
    assert response.status_code == 201
    data = response.json()
    assert data["nome"] == "João Silva"
    assert data["tenant_id"] == str(TEST_TENANT_ID)
    assert "id" in data


@pytest.mark.asyncio
async def test_create_customer_ignores_tenant_id_in_body(client: AsyncClient) -> None:
    payload = {**VALID_PAYLOAD, "tenant_id": str(OTHER_TENANT_ID)}
    response = await client.post("/v1/customers", json=payload)
    assert response.status_code == 201
    # tenant_id must come from context, not body
    assert response.json()["tenant_id"] == str(TEST_TENANT_ID)


@pytest.mark.asyncio
async def test_create_customer_without_tenant_header_returns_401(client: AsyncClient) -> None:
    response = await client.post(
        "/v1/customers",
        json=VALID_PAYLOAD,
        headers={"X-Tenant-Id": ""},
    )
    # Empty string is not a valid UUID → 400
    assert response.status_code in (400, 401)


@pytest.mark.asyncio
async def test_create_customer_without_x_tenant_id_header() -> None:
    from httpx import ASGITransport, AsyncClient

    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        response = await c.post("/v1/customers", json=VALID_PAYLOAD)
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_customer_invalid_score_returns_422(client: AsyncClient) -> None:
    payload = {**VALID_PAYLOAD, "score_credito": 1001}
    response = await client.post("/v1/customers", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_customer_missing_required_field_returns_422(client: AsyncClient) -> None:
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "nome"}
    response = await client.post("/v1/customers", json=payload)
    assert response.status_code == 422


# ── Get by ID ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_customer_by_id_returns_200(client: AsyncClient) -> None:
    create_resp = await client.post("/v1/customers", json=VALID_PAYLOAD)
    customer_id = create_resp.json()["id"]

    response = await client.get(f"/v1/customers/{customer_id}")
    assert response.status_code == 200
    assert response.json()["id"] == customer_id


@pytest.mark.asyncio
async def test_get_customer_wrong_tenant_returns_404(client: AsyncClient, db_session) -> None:
    """Tenant isolation: a customer created by TEST_TENANT must not be visible to OTHER_TENANT."""
    create_resp = await client.post("/v1/customers", json=VALID_PAYLOAD)
    customer_id = create_resp.json()["id"]

    from httpx import ASGITransport
    from httpx import AsyncClient as AsyncClientHTTX

    from finoffer.database import get_db_session
    from finoffer.main import app

    async def override_db():  # type: ignore[return]
        yield db_session

    app.dependency_overrides[get_db_session] = override_db
    async with AsyncClientHTTX(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        response = await other_client.get(f"/v1/customers/{customer_id}")
    app.dependency_overrides.clear()

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_nonexistent_customer_returns_404(client: AsyncClient) -> None:
    response = await client.get(f"/v1/customers/{uuid.uuid4()}")
    assert response.status_code == 404


# ── List ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_customers_returns_only_own_tenant(client: AsyncClient, db_session) -> None:
    """Two tenants in the same DB — list must never leak across tenants."""
    await client.post("/v1/customers", json=VALID_PAYLOAD)
    await client.post("/v1/customers", json={**VALID_PAYLOAD, "nome": "Maria"})

    # Create a customer for the OTHER tenant directly via service
    from finoffer.modules.customer.schemas import CustomerCreate
    from finoffer.modules.customer.service import create_customer

    other_payload = CustomerCreate(**{**VALID_PAYLOAD, "nome": "Other Tenant User"})  # type: ignore[arg-type]
    await create_customer(db_session, other_payload, OTHER_TENANT_ID)
    await db_session.commit()

    response = await client.get("/v1/customers")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert all(c["tenant_id"] == str(TEST_TENANT_ID) for c in data["items"])


@pytest.mark.asyncio
async def test_list_customers_pagination(client: AsyncClient) -> None:
    for i in range(5):
        await client.post("/v1/customers", json={**VALID_PAYLOAD, "nome": f"Cliente {i}"})

    response = await client.get("/v1/customers?page=1&page_size=3")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 5
    assert len(data["items"]) == 3
    assert data["page"] == 1
    assert data["page_size"] == 3


@pytest.mark.asyncio
async def test_list_customers_beyond_total_returns_empty(client: AsyncClient) -> None:
    await client.post("/v1/customers", json=VALID_PAYLOAD)

    response = await client.get("/v1/customers?page=999&page_size=20")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["total"] == 1


@pytest.mark.asyncio
async def test_list_customers_empty_tenant(client: AsyncClient) -> None:
    response = await client.get("/v1/customers")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["total"] == 0


# ── Edge cases — score boundaries ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_customer_score_zero_accepted(client: AsyncClient) -> None:
    response = await client.post("/v1/customers", json={**VALID_PAYLOAD, "score_credito": 0})
    assert response.status_code == 201
    assert response.json()["score_credito"] == 0


@pytest.mark.asyncio
async def test_create_customer_score_max_accepted(client: AsyncClient) -> None:
    response = await client.post("/v1/customers", json={**VALID_PAYLOAD, "score_credito": 1000})
    assert response.status_code == 201
    assert response.json()["score_credito"] == 1000


@pytest.mark.asyncio
async def test_create_customer_score_negative_returns_422(client: AsyncClient) -> None:
    response = await client.post("/v1/customers", json={**VALID_PAYLOAD, "score_credito": -1})
    assert response.status_code == 422
    body = response.json()
    assert any("score_credito" in str(e.get("loc", "")) for e in body.get("detail", []))


@pytest.mark.asyncio
async def test_create_customer_score_over_max_returns_422(client: AsyncClient) -> None:
    response = await client.post("/v1/customers", json={**VALID_PAYLOAD, "score_credito": 1001})
    assert response.status_code == 422
    body = response.json()
    assert any("score_credito" in str(e.get("loc", "")) for e in body.get("detail", []))


# ── Edge cases — historico_produtos vazio ─────────────────────────────────────


@pytest.mark.asyncio
async def test_create_customer_empty_historico_persists(client: AsyncClient) -> None:
    response = await client.post("/v1/customers", json={**VALID_PAYLOAD, "historico_produtos": []})
    assert response.status_code == 201
    created_id = response.json()["id"]

    get_resp = await client.get(f"/v1/customers/{created_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["historico_produtos"] == []


# ── Edge cases — paginação exata ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pagination_exact_page_size(client: AsyncClient) -> None:
    n = 3
    for i in range(n):
        await client.post("/v1/customers", json={**VALID_PAYLOAD, "nome": f"Cliente {i}"})

    response = await client.get(f"/v1/customers?page=1&page_size={n}")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == n
    assert len(data["items"]) == n


@pytest.mark.asyncio
async def test_pagination_second_page_empty(client: AsyncClient) -> None:
    n = 3
    for i in range(n):
        await client.post("/v1/customers", json={**VALID_PAYLOAD, "nome": f"Cliente {i}"})

    response = await client.get(f"/v1/customers?page=2&page_size={n}")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == n
    assert data["items"] == []
