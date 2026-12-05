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

class InvalidFileError(AppError):
    """The uploaded file is empty or its name is not usable."""

    status_code = 422
    code = "invalid_file"
    default_message = "The uploaded file is not valid."


class FileTooLargeError(AppError):
    """The uploaded file is bigger than the allowed size."""

    status_code = 413
    code = "file_too_large"
    default_message = "The uploaded file is too large."


class UnsupportedFileTypeError(AppError):
    """The file type is not allowed, or the content does not match its extension."""

    status_code = 415
    code = "unsupported_file_type"
    default_message = "This file type is not supported."

class DuplicateFileError(AppError):
    """The same file content was already uploaded by this user."""

    status_code = 409
    code = "duplicate_file"
    default_message = "You already uploaded this file."
    
class ConflictError(AppError):
    """The request conflicts with the current state, for example a share that already exists."""

    status_code = 409
    code = "conflict"
    default_message = "The request conflicts with the current state."