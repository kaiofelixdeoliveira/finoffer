import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.customer.models import Customer
from finoffer.modules.eligibility import engine as eligibility_engine
from finoffer.modules.product_catalog.models import Product
from finoffer.modules.product_catalog.schemas import EligibilityRules
from finoffer.modules.recommendation import ranker
from finoffer.modules.recommendation.schemas import RecommendationResponse
from finoffer.shared import metrics
from finoffer.shared.metrics import tenant_attributes


async def get_offers(
    customer_id: uuid.UUID,
    tenant_id: uuid.UUID,
    session: AsyncSession,
) -> RecommendationResponse:
    # Fetch customer scoped to tenant
    result = await session.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.tenant_id == tenant_id,
        )
    )
    customer = result.scalar_one_or_none()
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found",
        )

    # Fetch all products for this tenant
    products_result = await session.execute(select(Product).where(Product.tenant_id == tenant_id))
    products = list(products_result.scalars().all())

    eligible_results = []
    for product in products:
        raw = product.eligibility_rules or {}
        # Coerce historico_excluido UUIDs (stored as strings in JSON column)
        excluido = raw.get("historico_excluido")
        if isinstance(excluido, list):
            raw["historico_excluido"] = [
                uuid.UUID(str(v)) if not isinstance(v, uuid.UUID) else v for v in excluido
            ]
        rules = EligibilityRules(**raw)

        evaluation = eligibility_engine.evaluate(
            customer=customer,
            rules=rules,
            customer_id=customer_id,
            product_id=product.id,
        )
        if evaluation.eligible:
            eligible_results.append((evaluation, product.nome, product.tipo, rules))

    offers = ranker.rank_offers(
        score_credito=customer.score_credito,
        renda_mensal=customer.renda_mensal,
        eligible_results=eligible_results,
    )

    # offers_served sums the offers actually returned, so an empty response adds zero.
    attributes = tenant_attributes(tenant_id)
    metrics.app_metrics.recommendation_requests.add(1, attributes)
    metrics.app_metrics.offers_served.add(len(offers), attributes)

    total_products = len(products)
    eligible_count = len(offers)
    coverage_ratio = eligible_count / total_products if total_products > 0 else 0.0

    return RecommendationResponse(
        customer_id=customer_id,
        total_products=total_products,
        eligible_count=eligible_count,
        coverage_ratio=coverage_ratio,
        offers=offers,
    )
