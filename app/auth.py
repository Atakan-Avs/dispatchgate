from hmac import compare_digest
from typing import Annotated

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader
from pydantic import SecretStr

from app.config import ApiKeySettings
from app.err import INSUFFICIENT_API_KEY_PERMISSIONS, INVALID_API_KEY

api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="DispatchGateApiKey",
    auto_error=False,
)


def _require_key(
    api_key: str | None,
    expected: SecretStr,
    other: SecretStr,
) -> None:
    if api_key is not None and api_key.isascii():
        if compare_digest(api_key, expected.get_secret_value()):
            return

        if compare_digest(api_key, other.get_secret_value()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=INSUFFICIENT_API_KEY_PERMISSIONS,
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=INVALID_API_KEY,
        headers={"WWW-Authenticate": "APIKey"},
    )


async def require_collection_key(
    request: Request,
    api_key: Annotated[str | None, Security(api_key_header)],
) -> None:
    settings: ApiKeySettings = request.app.state.api_key_settings

    _require_key(
        api_key,
        settings.collection_api_key,
        settings.management_api_key,
    )


async def require_management_key(
    request: Request,
    api_key: Annotated[str | None, Security(api_key_header)],
) -> None:
    settings: ApiKeySettings = request.app.state.api_key_settings

    _require_key(
        api_key,
        settings.management_api_key,
        settings.collection_api_key,
    )
