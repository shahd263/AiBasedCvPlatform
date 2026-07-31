"""Initialize Firebase Admin SDK (called once at startup)."""
import firebase_admin
from firebase_admin import credentials

from Core.config import settings

_initialized = False


def init_firebase() -> None:
    """Initialize the Firebase Admin app using the service account JSON file.

    Set FIREBASE_SERVICE_ACCOUNT_PATH in .env to the path of your downloaded
    service account key JSON file from Firebase Console →
    Project Settings → Service Accounts → Generate new private key.
    """
    global _initialized
    if _initialized:
        return
    cred = credentials.Certificate(settings.FIREBASE_SERVICE_ACCOUNT_PATH)
    firebase_admin.initialize_app(cred)
    _initialized = True
