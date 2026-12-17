from hashlib import sha256
from hmac import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader
from pydantic import SecretStr

from app.async_queries import get_active_event_source_by_api_key_hash
from app.config import ApiKeySettings
from app.database import ConnectionContext, get_async_connection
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
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
) -> UUID | None:
    settings: ApiKeySettings = request.app.state.api_key_settings

    if api_key is not None and api_key.isascii():
        if compare_digest(api_key, settings.collection_api_key.get_secret_value()):
            return None

        if compare_digest(api_key, settings.management_api_key.get_secret_value()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=INSUFFICIENT_API_KEY_PERMISSIONS,
            )

        if len(api_key) == 43:
            api_key_hash = sha256(api_key.encode("ascii")).hexdigest()

            async with conn as connection:
                result = await get_active_event_source_by_api_key_hash(
                    connection,
                    api_key_hash=api_key_hash,
                )
                row = next(result.all(), None)

                if row is not None and isinstance(row.source_id, UUID):
                    return row.source_id

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=INVALID_API_KEY,
        headers={"WWW-Authenticate": "APIKey"},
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
