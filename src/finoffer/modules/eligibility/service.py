import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.customer.models import Customer
from finoffer.modules.eligibility import engine
from finoffer.modules.eligibility.schemas import EvaluationResponse
from finoffer.modules.product_catalog.models import Product
from finoffer.modules.product_catalog.schemas import EligibilityRules


async def evaluate_eligibility(
    db: AsyncSession,
    customer_id: uuid.UUID,
    product_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> EvaluationResponse:
    customer_result = await db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.tenant_id == tenant_id,
        )
    )
    customer = customer_result.scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    product_result = await db.execute(
        select(Product).where(
            Product.id == product_id,
            Product.tenant_id == tenant_id,
        )
    )
    product = product_result.scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    rules = EligibilityRules.model_validate(product.eligibility_rules)
    return engine.evaluate(customer, rules, customer_id, product_id)
