"""Error types shared by the dispatch desk modules.

Callers at the depot counter and in the driver handout flow catch these
types to decide whether to show a sign in prompt, a form correction, or
a plain not found message. Keeping the hierarchy in one small module
lets every route raise the same shapes.
"""


class AuthError(PermissionError):
    """Raised when a caller is not signed in or not allowed."""


class RateLimitedError(AuthError):
    """Raised when sign in attempts are paused for an account."""


class ValidationError(ValueError):
    """Raised for malformed records or unknown references."""


class ConflictError(ValidationError):
    """Raised when a record would collide with an existing one."""


class NotFoundError(ValidationError):
    """Raised when a referenced record is not on the board."""


class StateTransitionError(ValidationError):
    """Raised when a shipment status move is not on the route card."""


def describe_error(error):
    """Return a short counter friendly label for an error instance."""
    if isinstance(error, RateLimitedError):
        return "sign in paused"
    if isinstance(error, AuthError):
        return "not allowed"
    if isinstance(error, NotFoundError):
        return "not found"
    if isinstance(error, ConflictError):
        return "already on the board"
    if isinstance(error, StateTransitionError):
        return "status move not allowed"
    if isinstance(error, ValidationError):
        return "check the form"
    return "unexpected problem"


def error_code(error):
    """Return the stable machine readable code for an error instance."""
    mapping = (
        (RateLimitedError, "rate_limited"),
        (AuthError, "auth"),
        (NotFoundError, "not_found"),
        (ConflictError, "conflict"),
        (StateTransitionError, "bad_transition"),
        (ValidationError, "validation"),
    )
    for error_type, code in mapping:
        if isinstance(error, error_type):
            return code
    return "internal"


def is_retryable(error):
    """Return True when waiting and trying again can plausibly help."""
    return isinstance(error, RateLimitedError)
