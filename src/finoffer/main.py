from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from finoffer.config import settings
from finoffer.database import engine
from finoffer.shared.telemetry import setup_telemetry

# Module routers — added as each module is implemented
from finoffer.modules.customer.router import router as customer_router
from finoffer.modules.product_catalog.router import router as catalog_router
from finoffer.modules.eligibility.router import router as eligibility_router
from finoffer.modules.recommendation.router import router as recommendation_router
from finoffer.modules.offer_management.router import router as offer_router
from finoffer.modules.application_workflow.router import router as application_router
from finoffer.modules.ai_assistant.router import router as assistant_router


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[type-arg]
    setup_telemetry()
    yield
    await engine.dispose()


app = FastAPI(
    title="FinOffer API",
    description="Plataforma de ofertas financeiras fictícia",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.is_development else [],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health", tags=["ops"])
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": settings.app_version,
        "env": settings.app_env,
    }


# ── Module Routers ────────────────────────────────────────────────────────────

app.include_router(customer_router, prefix="/v1/customers", tags=["customers"])
app.include_router(catalog_router, prefix="/v1/products", tags=["products"])
app.include_router(eligibility_router, prefix="/v1/eligibility", tags=["eligibility"])
app.include_router(recommendation_router, prefix="/v1/offers", tags=["offers"])
app.include_router(offer_router, prefix="/v1/interactions", tags=["interactions"])
app.include_router(application_router, prefix="/v1/applications", tags=["applications"])
app.include_router(assistant_router, prefix="/v1/assistant", tags=["assistant"])
