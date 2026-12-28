from collections.abc import Generator
from hashlib import sha256
from hmac import new as new_hmac
from time import time

from httpx2 import Auth, Request, Response
from pydantic import SecretStr


def sign(secret: str, timestamp: str, body: bytes) -> str:
    message = timestamp.encode("ascii") + b"." + body
    return "sha256=" + new_hmac(secret.encode(), message, sha256).hexdigest()


class WebhookSignature(Auth):
    """Sign the exact request body so receivers can verify its origin."""

    requires_request_body = True

    def __init__(self, secret: SecretStr) -> None:
        self._secret = secret

    def auth_flow(self, request: Request) -> Generator[Request, Response]:
        timestamp = str(int(time()))
        request.headers["X-DispatchGate-Timestamp"] = timestamp
        request.headers["X-DispatchGate-Signature"] = sign(
            self._secret.get_secret_value(), timestamp, request.content
        )
        yield request
