"""Detect transient network / connection failures across Playwright, HTTP, and OS layers."""

from __future__ import annotations

_CONNECTION_MESSAGE_FRAGMENTS = (
    "connection closed",
    "connection reset",
    "forcibly closed",
    "broken pipe",
    "connection aborted",
    "target page, context or browser has been closed",
    "browser has been closed",
    "connection closed while reading from the driver",
    "remote host",
    "eof occurred",
    "server disconnected",
    "client has been closed",
)


def is_connection_error(exc: BaseException) -> bool:
    """Return True if ``exc`` looks like a dropped network or browser-driver connection."""
    if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return True
    if isinstance(exc, OSError):
        winerror = getattr(exc, "winerror", None)
        if winerror in (10054, 10053, 10060, 10061):
            return True
        errno = getattr(exc, "errno", None)
        if errno in (104, 54, 32, 110, 111):
            return True

    message = str(exc).lower()
    return any(fragment in message for fragment in _CONNECTION_MESSAGE_FRAGMENTS)
