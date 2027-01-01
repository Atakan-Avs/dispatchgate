from enum import StrEnum

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ErrorCode(StrEnum):
    INVALID_API_KEY = "AUTH1001"
    INSUFFICIENT_API_KEY_PERMISSIONS = "AUTH1002"

    EVENT_NOT_FOUND = "EVT1001"
    INCOMPLETE_EVENT_CURSOR = "EVT1002"
    EVENT_ID_CONFLICT = "EVT1003"

    EVENT_SOURCE_NOT_FOUND = "SRC1001"
    EVENT_SOURCE_ALREADY_EXISTS = "SRC1002"
    INVALID_TRAFFIC_TIME_RANGE = "SRC1003"
    INCOMPLETE_ALERT_CURSOR = "SRC1004"

    WEBHOOK_DELIVERY_NOT_FOUND = "WHK1001"
    WEBHOOK_DELIVERY_NOT_FAILED = "WHK1002"
    WEBHOOK_DESTINATION_NOT_FOUND = "WHK1003"
    WEBHOOK_DESTINATION_ALREADY_EXISTS = "WHK1004"

    RATE_LIMIT_EXCEEDED = "RATE1001"


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.headers = headers


NON_FINITE_PAYLOAD = "Payload numbers must be finite"
UNSUPPORTED_PAYLOAD_TEXT = "Payload text must be valid Unicode without null characters"
INVALID_WEBHOOK_URL = "must be an absolute HTTP or HTTPS URL"
MISSING_DELIVERY_URL = "Claimed delivery has no URL."
MISSING_DELIVERY_ATTEMPT_COUNT = "Claimed delivery has no attempt count."
MISSING_DELIVERY_REPLAY_GENERATION = "Claimed delivery has no replay generation."
WEBHOOK_ATTEMPTS_EXHAUSTED = "Webhook delivery exhausted its attempts."
WEBHOOK_ATTEMPT_FAILED = "Webhook attempt failed ({error_type}). Status: {status}."
WEBHOOK_DELIVERY_CLAIMED_AGAIN = "Webhook delivery was claimed again before completion."


class InvalidApiKeyError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.INVALID_API_KEY,
            message="Invalid or missing API key.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "APIKey"},
        )


class InsufficientApiKeyPermissionsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.INSUFFICIENT_API_KEY_PERMISSIONS,
            message="Insufficient API key permissions.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class EventNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.EVENT_NOT_FOUND,
            message="Event not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class IncompleteEventCursorError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.INCOMPLETE_EVENT_CURSOR,
            message="Both cursor parameters must be provided together.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


class EventIdConflictError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.EVENT_ID_CONFLICT,
            message="Event ID is already used by a different event.",
            status_code=status.HTTP_409_CONFLICT,
        )


class EventSourceNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.EVENT_SOURCE_NOT_FOUND,
            message="Event source not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class EventSourceAlreadyExistsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.EVENT_SOURCE_ALREADY_EXISTS,
            message="Event source already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )


class InvalidTrafficTimeRangeError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.INVALID_TRAFFIC_TIME_RANGE,
            message="Traffic time range must be positive, at most 24 hours, and aligned to minute boundaries.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


class IncompleteAlertCursorError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.INCOMPLETE_ALERT_CURSOR,
            message="Both cursor parameters must be provided together.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


class WebhookDeliveryNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.WEBHOOK_DELIVERY_NOT_FOUND,
            message="Webhook delivery not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class WebhookDeliveryNotFailedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.WEBHOOK_DELIVERY_NOT_FAILED,
            message="Only failed webhook deliveries can be replayed.",
            status_code=status.HTTP_409_CONFLICT,
        )


class WebhookDestinationNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.WEBHOOK_DESTINATION_NOT_FOUND,
            message="Webhook destination not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class WebhookDestinationAlreadyExistsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code=ErrorCode.WEBHOOK_DESTINATION_ALREADY_EXISTS,
            message="Webhook destination already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )


class RateLimitExceededError(AppError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message="Rate limit exceeded.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
        )


async def app_error(_request: Request, error: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={"code": error.code.value, "detail": error.message},
        headers=error.headers,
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
