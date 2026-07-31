"""Google and Apple token verification utilities."""
import httpx
from jose import jwt, JWTError
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

from Core.config import settings

APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
APPLE_ISSUER = "https://appleid.apple.com"


def verify_google_token(token: str) -> dict | None:
    """Verify a Google ID token. Returns the token payload or None."""
    if not settings.GOOGLE_CLIENT_ID:
        raise ValueError("GOOGLE_CLIENT_ID is not configured in .env")
    try:
        payload = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )
        return payload
    except Exception:
        return None


async def verify_apple_token(token: str) -> dict | None:
    """Verify an Apple identity token (JWT). Returns the token payload or None."""
    try:
        # Decode header to find key id
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")

        # Fetch Apple's public keys
        async with httpx.AsyncClient() as client:
            resp = await client.get(APPLE_JWKS_URL, timeout=10)
            jwks = resp.json()

        # Find the matching key
        key = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if not key:
            return None

        options = {"verify_at_hash": False}
        audience = settings.APPLE_APP_BUNDLE_ID or None

        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=audience,
            issuer=APPLE_ISSUER,
            options=options,
        )
        return payload
    except (JWTError, Exception):
        return None
