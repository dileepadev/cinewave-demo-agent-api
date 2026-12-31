"""Verifies the core API's access tokens with its public key. No secret is shared."""

import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt

from .errors import ApiError


@dataclass(frozen=True)
class Caller:
    user_id: str
    token: str = field(repr=False)
    # Whose conversations these are. Everyone who tries the demo shares one account, so there the
    # sign-in session decides.
    owner: str


def unauthorized() -> ApiError:
    return ApiError(
        401, "not_signed_in", "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"}
    )


class TokenVerifier:
    MIN_REFETCH_SECONDS = 10
    MAX_AGE_SECONDS = 3600

    def __init__(self, core: httpx.AsyncClient, issuer: str, audience: str) -> None:
        self._core = core
        self._issuer = issuer
        self._audience = audience
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched = float("-inf")

    async def _key(self, kid: str) -> jwt.PyJWK:
        age = time.monotonic() - self._fetched
        if age > self.MAX_AGE_SECONDS or (kid not in self._keys and age > self.MIN_REFETCH_SECONDS):
            try:
                response = await self._core.get("/.well-known/jwks.json")
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise ApiError(
                    503, "core_api_unavailable", "CineWave can't be reached. Try again soon."
                ) from exc
            self._keys = {k["kid"]: jwt.PyJWK(k) for k in response.json()["keys"]}
            self._fetched = time.monotonic()
        if kid not in self._keys:
            raise unauthorized()
        return self._keys[kid]

    async def verify(self, token: str) -> Caller:
        try:
            kid = jwt.get_unverified_header(token).get("kid", "")
            claims: dict[str, Any] = jwt.decode(
                token,
                await self._key(kid),
                algorithms=["EdDSA"],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "sub", "sid"]},
            )
        except jwt.PyJWTError as exc:
            raise unauthorized() from exc
        user_id = claims["sub"]
        owner = f"{user_id}:{claims['sid']}" if claims.get("demo") else user_id
        return Caller(user_id=user_id, token=token, owner=owner)
