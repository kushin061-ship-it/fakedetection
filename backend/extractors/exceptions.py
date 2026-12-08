"""Custom exceptions for review extraction."""


FALLBACK_USER_MESSAGE = (
    "We couldn't fetch reviews from this site, please paste them or upload a CSV"
)


class ExtractionError(Exception):
    """Base error raised when review extraction fails."""

    def __init__(self, message: str = FALLBACK_USER_MESSAGE, code: str = "extraction_failed"):
        self.message = message
        self.code = code
        super().__init__(message)


class InvalidURLError(ExtractionError):
    """Raised when the provided product URL is malformed or unsupported scheme."""

    def __init__(self, message: str = "Please enter a valid http(s) product URL."):
        super().__init__(message=message, code="invalid_url")


class ExtractionBlockedError(ExtractionError):
    """Raised when the target site blocks automated requests or serves a CAPTCHA."""

    def __init__(self, message: str = FALLBACK_USER_MESSAGE):
        super().__init__(message=message, code="site_blocked")


class NoReviewsFoundError(ExtractionError):
    """Raised when no customer reviews could be found on the page."""

    def __init__(self, message: str = FALLBACK_USER_MESSAGE):
        super().__init__(message=message, code="no_reviews_found")
