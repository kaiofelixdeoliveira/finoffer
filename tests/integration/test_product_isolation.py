"""Integration tests — product tenant isolation and downstream contract (PROD-02).

Requires a live PostgreSQL instance (make docker-up).
"""

import uuid

import pytest
from httpx import AsyncClient

from tests.integration.conftest import TENANT_A_ID

VALID_PAYLOAD = {
    "nome": "Integration Product",
    "slug": "integration-product",
    "tipo": "credito_pessoal",
    "descricao": "Produto de integração",
    "eligibility_rules": {
        "score_minimo": 500,
        "renda_minima": 3000.0,
        "segmentos_permitidos": ["varejo", "premium"],
    },
}

EXPECTED_RESPONSE_FIELDS = {
    "id",
    "tenant_id",
    "nome",
    "slug",
    "tipo",
    "descricao",
    "eligibility_rules",
}


# ── R1: Tenant isolation ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_cross_tenant_returns_404(
    client_a: AsyncClient,
    client_b: AsyncClient,
) -> None:
    """GET /{id} with wrong tenant header returns 404."""
    create_resp = await client_a.post("/v1/products", json=VALID_PAYLOAD)
    assert create_resp.status_code == 201
    product_id = create_resp.json()["id"]

    response = await client_b.get(f"/v1/products/{product_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_does_not_leak_across_tenants(
    client_a: AsyncClient,
    client_b: AsyncClient,
) -> None:
    """GET / with tenant-B header returns only tenant-B products."""
    # tenant-A creates a product
    resp_a = await client_a.post("/v1/products", json=VALID_PAYLOAD)
    assert resp_a.status_code == 201
    tenant_a_product_id = resp_a.json()["id"]

    # tenant-B creates its own product
    resp_b = await client_b.post(
        "/v1/products", json={**VALID_PAYLOAD, "slug": "integration-product-b"}
    )
    assert resp_b.status_code == 201

    # list as tenant-B
    list_resp = await client_b.get("/v1/products")
    assert list_resp.status_code == 200
    data = list_resp.json()

    ids = [p["id"] for p in data["items"]]
    assert tenant_a_product_id not in ids
    assert all(p["tenant_id"] != str(TENANT_A_ID) for p in data["items"])


# ── R2: 404 for nonexistent ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_nonexistent_product_returns_404(client_a: AsyncClient) -> None:
    response = await client_a.get(f"/v1/products/{uuid.uuid4()}")
    assert response.status_code == 404


# ── R3: eligibility_rules round-trip ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_eligibility_rules_full_round_trip(client_a: AsyncClient) -> None:
    """POST with all eligibility_rules fields; GET returns identical values."""
    historico_id = str(uuid.uuid4())
    payload = {
        "nome": "Produto Completo",
        "slug": "produto-completo",
        "tipo": "credito_pessoal",
        "eligibility_rules": {
            "score_minimo": 600,
            "renda_minima": 5000.0,
            "segmentos_permitidos": ["premium"],
            "historico_excluido": [historico_id],
        },
    }
    create_resp = await client_a.post("/v1/products", json=payload)
    assert create_resp.status_code == 201
    product_id = create_resp.json()["id"]

    get_resp = await client_a.get(f"/v1/products/{product_id}")
    assert get_resp.status_code == 200
    rules = get_resp.json()["eligibility_rules"]

    assert rules["score_minimo"] == 600
    assert rules["renda_minima"] == 5000.0
    assert rules["segmentos_permitidos"] == ["premium"]
    assert rules["historico_excluido"] == [historico_id]


@pytest.mark.asyncio
async def test_eligibility_rules_partial_round_trip(client_a: AsyncClient) -> None:
    """POST with partial eligibility_rules; GET returns only the sent fields."""
    payload = {
        "nome": "Produto Parcial",
        "slug": "produto-parcial",
        "tipo": "cartao",
        "eligibility_rules": {"score_minimo": 300},
    }
    create_resp = await client_a.post("/v1/products", json=payload)
    assert create_resp.status_code == 201
    product_id = create_resp.json()["id"]

    get_resp = await client_a.get(f"/v1/products/{product_id}")
    assert get_resp.status_code == 200
    rules = get_resp.json()["eligibility_rules"]

    assert rules["score_minimo"] == 300
    assert rules.get("renda_minima") is None
    assert rules.get("segmentos_permitidos") is None
    assert rules.get("historico_excluido") is None


# ── R4: Downstream contract ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_response_contract_exact_fields(client_a: AsyncClient) -> None:
    """GET /{id} response contains exactly the documented fields — no extras."""
    create_resp = await client_a.post("/v1/products", json=VALID_PAYLOAD)
    assert create_resp.status_code == 201
    product_id = create_resp.json()["id"]

    get_resp = await client_a.get(f"/v1/products/{product_id}")
    assert get_resp.status_code == 200
    actual_fields = set(get_resp.json().keys())
    assert actual_fields == EXPECTED_RESPONSE_FIELDS


# ── R5: slug uniqueness ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_slug_duplicate_same_tenant_returns_409(client_a: AsyncClient) -> None:
    """Second POST with same slug in same tenant returns 409, not 500."""
    await client_a.post("/v1/products", json=VALID_PAYLOAD)
    response = await client_a.post("/v1/products", json=VALID_PAYLOAD)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_slug_duplicate_different_tenants_returns_201(
    client_a: AsyncClient,
    client_b: AsyncClient,
) -> None:
    """Same slug in different tenants: both POSTs return 201."""
    resp_a = await client_a.post("/v1/products", json=VALID_PAYLOAD)
    assert resp_a.status_code == 201

    resp_b = await client_b.post("/v1/products", json=VALID_PAYLOAD)
    assert resp_b.status_code == 201


# ── R6: Pagination ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pagination_full_page_and_empty_second(client_a: AsyncClient) -> None:
    """3 products: page=1&page_size=3 returns all; page=2 returns []."""
    slugs = ["pag-product-1", "pag-product-2", "pag-product-3"]
    for slug in slugs:
        resp = await client_a.post("/v1/products", json={**VALID_PAYLOAD, "slug": slug})
        assert resp.status_code == 201

    page1 = await client_a.get("/v1/products?page=1&page_size=3")
    assert page1.status_code == 200
    data1 = page1.json()
    assert data1["total"] == 3
    assert len(data1["items"]) == 3

    page2 = await client_a.get("/v1/products?page=2&page_size=3")
    assert page2.status_code == 200
    data2 = page2.json()
    assert data2["total"] == 3
    assert data2["items"] == []
