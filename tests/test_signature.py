import asyncio
from hashlib import sha256
from hmac import new as new_hmac

import pytest
from httpx2 import AsyncClient, MockTransport, Request, Response
from pydantic import SecretStr, ValidationError

from app.config import WebhookSettings
from app.utils.signature import WebhookSignature

SECRET = "s" * 32


def test_signature_covers_timestamp_and_body() -> None:
    received: list[Request] = []

    def handler(request: Request) -> Response:
        received.append(request)
        return Response(200)

    async def run() -> None:
        async with AsyncClient(
            transport=MockTransport(handler),
            auth=WebhookSignature(SecretStr(SECRET)),
        ) as client:
            async with client.stream(
                "POST", "https://example.test/webhook", json={"amount": 1}
            ):
                pass

    asyncio.run(run())

    request = received[0]
    timestamp = request.headers["X-DispatchGate-Timestamp"]
    message = timestamp.encode() + b"." + request.content
    digest = new_hmac(SECRET.encode(), message, sha256).hexdigest()

    assert request.headers["X-DispatchGate-Signature"] == f"sha256={digest}"


def test_signing_secret_must_be_long_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DISPATCHGATE_WEBHOOK_SIGNING_SECRET", "short")

    with pytest.raises(ValidationError):
        WebhookSettings.model_validate({})
