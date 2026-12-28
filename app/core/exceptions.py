class CartPilotError(Exception):
    """Base exception for all CartPilot domain errors."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str = "An unexpected error occurred.") -> None:
        super().__init__(message)
        self.message = message


class AuthenticationError(CartPilotError):
    """Raised when user identity cannot be authenticated or account is inactive."""

    status_code = 401
    error_code = "authentication_error"


class AuthorizationError(CartPilotError):
    """Raised when an authenticated user lacks the required permission."""

    status_code = 403
    error_code = "authorization_error"


class NotFoundError(CartPilotError):
    """Raised when a requested resource does not exist."""

    status_code = 404
    error_code = "not_found"


class ValidationError(CartPilotError):
    """Raised when input or domain data fails validation."""

    status_code = 422
    error_code = "validation_error"


class ConflictError(CartPilotError):
    """Raised on duplicate or conflicting state."""

    status_code = 409
    error_code = "conflict"


class InvalidStateTransitionError(ConflictError):
    """Raised when an entity state transition is not permitted."""

    error_code = "invalid_state_transition"

