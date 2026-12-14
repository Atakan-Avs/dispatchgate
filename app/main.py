from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.database import lifespan
from app.err import validation_error
from app.routers import events, health

app = FastAPI(
    title="DispatchGate",
    lifespan=lifespan,
    exception_handlers={RequestValidationError: validation_error},
)
app.include_router(health.router)
app.include_router(events.router)
