"""Structured exception hierarchy for PNETLab integration.

Handles connection, authentication, session lifecycle, and UNetLab/EVE-NG API errors.
"""
from typing import Optional, Any, Dict


class PNETLabError(Exception):
    """Base exception for all PNETLab integration errors."""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def __str__(self) -> str:
        if self.details:
            return f"{self.message} (details: {self.details})"
        return self.message


class PNETLabConnectionError(PNETLabError):
    """Raised when network connectivity to PNETLab fails or times out."""
    pass


class PNETLabTLSVerificationError(PNETLabConnectionError):
    """Raised when TLS certificate verification fails."""
    pass


class PNETLabConfigurationError(PNETLabError):
    """Raised when required PNETLab configuration (such as credentials) is missing or invalid."""
    pass


class PNETLabAuthenticationError(PNETLabError):
    """Raised when authentication with PNETLab fails."""
    pass


class PNETLabCaptchaRequiredError(PNETLabAuthenticationError):
    """Raised when PNETLab authentication is blocked by a CAPTCHA challenge.

    In accordance with system policy, CAPTCHA challenges are not automatically solved
    or bypassed. To resolve, either disable CAPTCHA in PNETLab System Settings or use
    manual session injection mode.
    """
    def __init__(self, message: str = "PNETLab login requires CAPTCHA verification.", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details)


class PNETLabSessionExpiredError(PNETLabAuthenticationError):
    """Raised when a PNETLab session has expired or timed out (e.g., error 90001)."""
    def __init__(self, message: str = "PNETLab session has expired or timed out (error 90001).", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, details)


class PNETLabAPIError(PNETLabError):
    """Raised when PNETLab API returns an error response code or status failure."""
    def __init__(
        self,
        message: str,
        status_code: int = 500,
        api_code: Optional[int] = None,
        api_status: Optional[str] = None,
        api_message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, details)
        self.status_code = status_code
        self.api_code = api_code
        self.api_status = api_status
        self.api_message = api_message

    def __str__(self) -> str:
        parts = [self.message]
        if self.api_code is not None:
            parts.append(f"code={self.api_code}")
        if self.api_status:
            parts.append(f"status='{self.api_status}'")
        if self.api_message:
            parts.append(f"api_message='{self.api_message}'")
        return " | ".join(parts)


class PNETLabInvalidResponseError(PNETLabError):
    """Raised when PNETLab returns a malformed, unexpected, or non-JSON response."""
    pass

