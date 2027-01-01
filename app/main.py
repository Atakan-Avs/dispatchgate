from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.config import ApiKeySettings, RateLimitSettings
from app.database import lifespan as database_lifespan
from app.err import AppError, app_error, validation_error
from app.routers import destinations, events, health, metrics, sources
from app.utils.rate_limit import create_redis
from app.utils.rejections import rejection_recorder


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
    application.state.api_key_settings = ApiKeySettings.model_validate({})
    application.state.rate_limit_settings = RateLimitSettings.model_validate({})
    application.state.redis = create_redis(application.state.rate_limit_settings)

    async with (
        application.state.redis,
        database_lifespan(application),
        rejection_recorder(application),
    ):
        yield


app = FastAPI(
    title="DispatchGate",
    lifespan=lifespan,
    exception_handlers={
        AppError: app_error,
        RequestValidationError: validation_error,
    },
)
app.include_router(health.router)
app.include_router(metrics.router)
app.include_router(events.router)
app.include_router(sources.router)
app.include_router(destinations.router)
