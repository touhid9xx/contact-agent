"""App factory: the ONLY place FastAPI() is constructed (enforced by test_architecture)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from backend.composition.lifespan import lifespan
from backend.core.config import Settings
from backend.core.logging import configure_logging
from backend.interfaces.api.v1.routes_agent import router as agent_router
from backend.interfaces.api.v1.routes_auth import limiter as auth_limiter
from backend.interfaces.api.v1.routes_auth import router as auth_router
from backend.interfaces.api.v1.routes_contracts import router as contracts_router
from backend.interfaces.api.v1.routes_dashboard import router as dashboard_router
from backend.interfaces.api.v1.routes_escalations import router as escalations_router
from backend.interfaces.api.v1.routes_extraction import router as extraction_router
from backend.interfaces.api.v1.routes_gdpr import router as gdpr_router
from backend.interfaces.api.v1.routes_health import router as health_router
from backend.interfaces.api.v1.routes_notifications import router as notifications_router
from backend.interfaces.api.v1.routes_operator import router as operator_router
from backend.interfaces.api.v1.routes_voice import router as voice_router
from backend.interfaces.api.v1.routes_webhooks import router as webhooks_router
from backend.interfaces.errors import register_exception_handlers
from backend.interfaces.middleware.request_id import RequestIdMiddleware


def create_app(settings: Settings) -> FastAPI:
    configure_logging("DEBUG" if settings.app_debug else "INFO")

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = settings

    app.add_middleware(RequestIdMiddleware)
    # Origins are locked to configuration (never "*" outside dev defaults).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.state.limiter = auth_limiter
    app.include_router(health_router)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(contracts_router, prefix=settings.api_v1_prefix)
    app.include_router(extraction_router, prefix=settings.api_v1_prefix)
    app.include_router(operator_router, prefix=settings.api_v1_prefix)
    app.include_router(notifications_router, prefix=settings.api_v1_prefix)
    app.include_router(webhooks_router, prefix=settings.api_v1_prefix)
    app.include_router(escalations_router, prefix=settings.api_v1_prefix)
    app.include_router(agent_router, prefix=settings.api_v1_prefix)
    app.include_router(voice_router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard_router, prefix=settings.api_v1_prefix)
    app.include_router(gdpr_router, prefix=settings.api_v1_prefix)

    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    return app
