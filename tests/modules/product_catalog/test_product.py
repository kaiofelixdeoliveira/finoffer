"""Unit tests for PROD-01 — Product CRUD with tenant isolation."""

import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import OTHER_TENANT_ID, TEST_TENANT_ID

VALID_PAYLOAD = {
    "nome": "Crédito Pessoal Plus",
    "slug": "credito-pessoal-plus",
    "tipo": "credito_pessoal",
    "descricao": "Produto de crédito pessoal premium",
    "eligibility_rules": {
        "score_minimo": 500,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["varejo", "premium"],
    },
}


# ── Create ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_product_returns_201(client: AsyncClient) -> None:
    response = await client.post("/v1/products", json=VALID_PAYLOAD)
    assert response.status_code == 201
    data = response.json()
    assert data["nome"] == "Crédito Pessoal Plus"
    assert data["slug"] == "credito-pessoal-plus"
    assert data["tenant_id"] == str(TEST_TENANT_ID)
    assert "id" in data


@pytest.mark.asyncio
async def test_create_product_ignores_tenant_id_in_body(client: AsyncClient) -> None:
    payload = {**VALID_PAYLOAD, "slug": "credito-pessoal-2", "tenant_id": str(OTHER_TENANT_ID)}
    response = await client.post("/v1/products", json=payload)
    assert response.status_code == 201
    assert response.json()["tenant_id"] == str(TEST_TENANT_ID)


@pytest.mark.asyncio
async def test_create_product_without_x_tenant_id_header() -> None:
    from httpx import ASGITransport, AsyncClient

    from finoffer.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        response = await c.post("/v1/products", json=VALID_PAYLOAD)
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_product_slug_duplicate_same_tenant_returns_409(
    client: AsyncClient,
) -> None:
    await client.post("/v1/products", json=VALID_PAYLOAD)
    response = await client.post("/v1/products", json=VALID_PAYLOAD)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_create_product_slug_duplicate_different_tenant_returns_201(
    client: AsyncClient, db_session
) -> None:
    from httpx import ASGITransport, AsyncClient

    from finoffer.database import get_db_session
    from finoffer.main import app

    await client.post("/v1/products", json=VALID_PAYLOAD)

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db_session] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        response = await other_client.post("/v1/products", json=VALID_PAYLOAD)
    # Note: dependency_overrides already cleared by the outer client fixture teardown
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_create_product_eligibility_rules_partial(client: AsyncClient) -> None:
    payload = {
        "nome": "Cartão Básico",
        "slug": "cartao-basico",
        "tipo": "cartao",
        "eligibility_rules": {"score_minimo": 300},
    }
    response = await client.post("/v1/products", json=payload)
    assert response.status_code == 201
    rules = response.json()["eligibility_rules"]
    assert rules["score_minimo"] == 300
    assert rules.get("renda_minima") is None


@pytest.mark.asyncio
async def test_create_product_eligibility_rules_empty(client: AsyncClient) -> None:
    payload = {
        "nome": "Investimento Livre",
        "slug": "investimento-livre",
        "tipo": "investimento",
        "eligibility_rules": {},
    }
    response = await client.post("/v1/products", json=payload)
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_create_product_eligibility_rules_invalid_type_returns_422(
    client: AsyncClient,
) -> None:
    payload = {
        **VALID_PAYLOAD,
        "slug": "novo-slug",
        "eligibility_rules": {"score_minimo": "invalido"},
    }
    response = await client.post("/v1/products", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_product_tipo_invalid_returns_422(client: AsyncClient) -> None:
    payload = {**VALID_PAYLOAD, "slug": "outro-slug", "tipo": "tipo_invalido"}
    response = await client.post("/v1/products", json=payload)
    assert response.status_code == 422


# ── Read by ID ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_product_by_id_returns_200(client: AsyncClient) -> None:
    create_resp = await client.post("/v1/products", json=VALID_PAYLOAD)
    product_id = create_resp.json()["id"]
    response = await client.get(f"/v1/products/{product_id}")
    assert response.status_code == 200
    assert response.json()["id"] == product_id


@pytest.mark.asyncio
async def test_get_product_cross_tenant_returns_404(client: AsyncClient, db_session) -> None:
    from httpx import ASGITransport, AsyncClient

    from finoffer.database import get_db_session
    from finoffer.main import app

    create_resp = await client.post("/v1/products", json=VALID_PAYLOAD)
    product_id = create_resp.json()["id"]

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db_session] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        response = await other_client.get(f"/v1/products/{product_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_nonexistent_product_returns_404(client: AsyncClient) -> None:
    response = await client.get(f"/v1/products/{uuid.uuid4()}")
    assert response.status_code == 404


# ── List ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_products_returns_only_own_tenant(client: AsyncClient) -> None:
    await client.post("/v1/products", json=VALID_PAYLOAD)
    response = await client.get("/v1/products")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    for item in data["items"]:
        assert item["tenant_id"] == str(TEST_TENANT_ID)


@pytest.mark.asyncio
async def test_list_does_not_leak_across_tenants(client: AsyncClient, db_session) -> None:
    from httpx import ASGITransport, AsyncClient

    from finoffer.database import get_db_session
    from finoffer.main import app

    # tenant-A creates a product
    await client.post("/v1/products", json=VALID_PAYLOAD)

    async def override_db():
        yield db_session

    app.dependency_overrides[get_db_session] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Tenant-Id": str(OTHER_TENANT_ID)},
    ) as other_client:
        # tenant-B lists — must see zero items
        response = await other_client.get("/v1/products")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


@pytest.mark.asyncio
async def test_pagination_exact_page_size(client: AsyncClient) -> None:
    slugs = [f"produto-{i}" for i in range(3)]
    for slug in slugs:
        await client.post("/v1/products", json={**VALID_PAYLOAD, "slug": slug})
    response = await client.get("/v1/products?page=1&page_size=3")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert len(data["items"]) == 3


@pytest.mark.asyncio
async def test_pagination_second_page_empty(client: AsyncClient) -> None:
    slugs = [f"pagina-{i}" for i in range(2)]
    for slug in slugs:
        await client.post("/v1/products", json={**VALID_PAYLOAD, "slug": slug})
    response = await client.get("/v1/products?page=2&page_size=100")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []


# ── Response contract ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_response_contract_exact_fields(client: AsyncClient) -> None:
    create_resp = await client.post("/v1/products", json=VALID_PAYLOAD)
    product_id = create_resp.json()["id"]
    response = await client.get(f"/v1/products/{product_id}")
    assert response.status_code == 200
    keys = set(response.json().keys())
    expected = {"id", "tenant_id", "nome", "slug", "tipo", "descricao", "eligibility_rules"}
    assert keys == expected
