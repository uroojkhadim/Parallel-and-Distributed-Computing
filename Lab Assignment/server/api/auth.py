"""Token authentication for the GPUShare API."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Query, status

from shared.networking.protocol import TOKEN_HEADER


class TokenAuth:
    def __init__(self, token_provider) -> None:
        self._token_provider = token_provider

    def verify(self, token: str | None) -> None:
        expected = self._token_provider()
        if not expected:
            return
        if not token or not hmac.compare_digest(str(token), str(expected)):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing pairing token",
            )

    def header_dependency(self):
        def dependency(x_gpushare_token: str | None = Header(default=None)) -> None:
            self.verify(x_gpushare_token)

        dependency.__name__ = "require_token_header"
        return dependency

    def ws_token_valid(self, token: str | None) -> bool:
        expected = self._token_provider()
        if not expected:
            return True
        return bool(token) and hmac.compare_digest(str(token), str(expected))
