import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from finoffer.modules.product_catalog.models import Product
from finoffer.modules.product_catalog.schemas import EligibilityRules, ProductCreate


def _rules_to_dict(rules: ProductCreate) -> dict[str, object]:
    er: EligibilityRules = rules.eligibility_rules
    result: dict[str, object] = {}
    if er.score_minimo is not None:
        result["score_minimo"] = er.score_minimo
    if er.renda_minima is not None:
        result["renda_minima"] = er.renda_minima
    if er.segmentos_permitidos is not None:
        result["segmentos_permitidos"] = er.segmentos_permitidos
    if er.historico_excluido is not None:
        result["historico_excluido"] = [str(uid) for uid in er.historico_excluido]
    return result


async def create_product(
    db: AsyncSession,
    payload: ProductCreate,
    tenant_id: uuid.UUID,
) -> Product:
    product = Product(
        tenant_id=tenant_id,
        nome=payload.nome,
        slug=payload.slug,
        tipo=payload.tipo.value,
        descricao=payload.descricao,
        eligibility_rules=_rules_to_dict(payload),
    )
    db.add(product)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ValueError("slug already exists for this tenant") from exc
    await db.refresh(product)
    return product


async def get_product(
    db: AsyncSession,
    product_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> Product | None:
    result = await db.execute(
        select(Product).where(
            Product.id == product_id,
            Product.tenant_id == tenant_id,
        )
    )
    return result.scalar_one_or_none()


async def list_products(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    page: int,
    page_size: int,
) -> tuple[list[Product], int]:
    offset = (page - 1) * page_size
    total_result = await db.execute(
        select(func.count()).select_from(Product).where(Product.tenant_id == tenant_id)
    )
    total = total_result.scalar_one()
    items_result = await db.execute(
        select(Product)
        .where(Product.tenant_id == tenant_id)
        .offset(offset)
        .limit(page_size)
        .order_by(Product.created_at.desc())
    )
    return list(items_result.scalars().all()), total
