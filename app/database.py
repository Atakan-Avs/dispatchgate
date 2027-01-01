from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI, Request
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.config import Settings

CONNECTION_ERRORS = (InterfaceError, OperationalError)
POOL_SIZE = 20


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
    application.state.event_engine = None
    try:
        yield
    finally:
        engine: AsyncEngine | None = application.state.event_engine
        if engine is not None:
            await engine.dispose()


def create_database_engine() -> AsyncEngine:
    settings = Settings.model_validate({})
    return create_async_engine(
        settings.database_url,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
        # Overflow connections are closed when returned, so under load the API
        # would keep reconnecting. Keep every connection in the pool instead.
        pool_size=POOL_SIZE,
        max_overflow=0,
    )


def get_database_engine(application: FastAPI) -> AsyncEngine:
    engine: AsyncEngine | None = application.state.event_engine
    if engine is None:
        engine = create_database_engine()
        application.state.event_engine = engine
    return engine


ConnectionContext = AbstractAsyncContextManager[AsyncConnection]


@asynccontextmanager
async def _connection(
    application: FastAPI, *, transaction: bool
) -> AsyncGenerator[AsyncConnection]:
    engine = get_database_engine(application)

    async with engine.begin() if transaction else engine.connect() as conn:
        yield conn


async def get_async_connection(request: Request) -> ConnectionContext:
    return _connection(request.app, transaction=False)


async def get_async_transaction(request: Request) -> ConnectionContext:
    return _connection(request.app, transaction=True)
