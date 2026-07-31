"""Verify a Firebase ID token and return the decoded claims."""
from firebase_admin import auth as firebase_auth


def verify_firebase_token(token: str) -> dict | None:
    """Verify a Firebase ID token.

    Returns the decoded token claims (includes uid, email, name, etc.)
    or None if the token is invalid / expired.
    """
    try:
        decoded = firebase_auth.verify_id_token(token)
        return decoded
    except Exception:
        return None
