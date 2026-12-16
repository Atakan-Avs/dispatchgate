from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.config import ApiKeySettings
from app.database import lifespan as database_lifespan
from app.err import validation_error
from app.routers import events, health, sources


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
    application.state.api_key_settings = ApiKeySettings.model_validate({})

    async with database_lifespan(application):
        yield


app = FastAPI(
    title="DispatchGate",
    lifespan=lifespan,
    exception_handlers={RequestValidationError: validation_error},
)
app.include_router(health.router)
app.include_router(events.router)
app.include_router(sources.router)
