from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

NON_FINITE_PAYLOAD = "Payload numbers must be finite"
INVALID_WEBHOOK_URL = "webhook_url must be an absolute HTTP or HTTPS URL"
MISSING_DELIVERY_ATTEMPT_COUNT = "Claimed delivery has no attempt count."
MISSING_DELIVERY_REPLAY_GENERATION = "Claimed delivery has no replay generation."
WEBHOOK_ATTEMPTS_EXHAUSTED = "Webhook delivery exhausted its attempts."
WEBHOOK_ATTEMPT_FAILED = "Webhook attempt failed ({error_type}). Status: {status}."
WEBHOOK_DELIVERY_CLAIMED_AGAIN = "Webhook delivery was claimed again before completion."
WEBHOOK_DELIVERY_NOT_FOUND = "Webhook delivery not found."
WEBHOOK_DELIVERY_NOT_FAILED = "Only failed webhook deliveries can be replayed."
INVALID_API_KEY = "Invalid or missing API key."
INSUFFICIENT_API_KEY_PERMISSIONS = "Insufficient API key permissions."
EVENT_SOURCE_ALREADY_EXISTS = "Event source already exists."
EVENT_SOURCE_NOT_FOUND = "Event source not found."
INCOMPLETE_EVENT_CURSOR = "Both cursor parameters must be provided together."
EVENT_NOT_FOUND = "Event not found."
RATE_LIMIT_EXCEEDED = "Rate limit exceeded."
INVALID_TRAFFIC_TIME_RANGE = (
    "Traffic time range must be positive, at most 24 hours, "
    "and aligned to minute boundaries."
)


async def validation_error(
    _request: Request, error: RequestValidationError
) -> JSONResponse:
    detail = [
        {"loc": item["loc"], "type": item["type"], "msg": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": detail},
    )
