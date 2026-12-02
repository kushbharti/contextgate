"""Application error hierarchy.

API handlers convert these exceptions into consistent JSON error responses.
Messages must never reveal whether a protected resource exists.
"""


class AppError(Exception):
    """Base class for all expected application errors."""

    status_code: int = 500
    code: str = "internal_error"
    default_message: str = "An internal error occurred."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class AuthenticationError(AppError):
    """The caller could not be authenticated."""

    status_code = 401
    code = "authentication_failed"
    default_message = "Authentication failed."


class PermissionDeniedError(AppError):
    """The caller is authenticated but not allowed to perform the action."""

    status_code = 403
    code = "permission_denied"
    default_message = "You do not have permission to perform this action."


class NotFoundError(AppError):
    """The resource does not exist or is not visible to the caller."""

    status_code = 404
    code = "not_found"
    default_message = "Resource not found."