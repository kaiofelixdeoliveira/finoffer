"""Integration tests — customer tenant isolation and downstream contract (CUST-02).

Requires a live PostgreSQL instance (make docker-up).
"""

import uuid

import pytest
from httpx import AsyncClient

from tests.integration.conftest import TENANT_A_ID

VALID_PAYLOAD = {
    "nome": "Integration User",
    "cpf_hash": "hashintegration",
    "score_credito": 500,
    "renda_mensal": "3000.00",
    "segmento": "varejo",
    "historico_produtos": [],
}

EXPECTED_RESPONSE_FIELDS = {
    "id",
    "tenant_id",
    "nome",
    "cpf_hash",
    "score_credito",
    "renda_mensal",
    "segmento",
    "historico_produtos",
}


# ── R1: Tenant isolation ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_cross_tenant_returns_404(
    client_a: AsyncClient,
    client_b: AsyncClient,
) -> None:
    """GET /{id} with wrong tenant header returns 404."""
    create_resp = await client_a.post("/v1/customers", json=VALID_PAYLOAD)
    assert create_resp.status_code == 201
    customer_id = create_resp.json()["id"]

    response = await client_b.get(f"/v1/customers/{customer_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_does_not_leak_across_tenants(
    client_a: AsyncClient,
    client_b: AsyncClient,
) -> None:
    """GET / with tenant-B header returns only tenant-B customers."""
    # tenant-A creates a customer
    resp_a = await client_a.post("/v1/customers", json={**VALID_PAYLOAD, "nome": "Tenant A User"})
    assert resp_a.status_code == 201
    tenant_a_customer_id = resp_a.json()["id"]

    # tenant-B creates its own customer
    resp_b = await client_b.post("/v1/customers", json={**VALID_PAYLOAD, "nome": "Tenant B User"})
    assert resp_b.status_code == 201

    # list as tenant-B
    list_resp = await client_b.get("/v1/customers")
    assert list_resp.status_code == 200
    data = list_resp.json()

    ids = [c["id"] for c in data["items"]]
    assert tenant_a_customer_id not in ids
    # Every item returned belongs to tenant-B, never tenant-A
    assert all(c["tenant_id"] != str(TENANT_A_ID) for c in data["items"])


# ── R2: 404 for nonexistent ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_nonexistent_customer_returns_404(client_a: AsyncClient) -> None:
    response = await client_a.get(f"/v1/customers/{uuid.uuid4()}")
    assert response.status_code == 404


# ── R3: Downstream contract ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_response_contract_exact_fields(client_a: AsyncClient) -> None:
    """GET /{id} response contains exactly the documented fields — no extras."""
    create_resp = await client_a.post("/v1/customers", json=VALID_PAYLOAD)
    assert create_resp.status_code == 201
    customer_id = create_resp.json()["id"]

    get_resp = await client_a.get(f"/v1/customers/{customer_id}")
    assert get_resp.status_code == 200
    actual_fields = set(get_resp.json().keys())
    assert actual_fields == EXPECTED_RESPONSE_FIELDS
