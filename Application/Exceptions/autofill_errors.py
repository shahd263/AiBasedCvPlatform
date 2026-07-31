"""Exceptions raised during autofill operations."""


class AutofillError(Exception):
    """Base error for autofill operations."""


class NetworkInstabilityError(AutofillError):
    """Raised when the target page or AI service cannot be reached reliably."""


class FormNotFoundError(AutofillError):
    """Raised when no fillable form can be detected on the target page."""


class AuthenticationRequiredError(AutofillError):
    """Raised when the target page requires the user to sign in first."""
