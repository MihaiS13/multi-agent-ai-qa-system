"""Safe, provider-independent errors for callers of LLM adapters."""

from enum import StrEnum


class TimeoutCategory(StrEnum):
    CONNECT = "connect_timeout"
    READ = "read_timeout"
    WRITE = "write_timeout"
    POOL = "pool_timeout"
    SERVER = "server_timeout"
    UNKNOWN = "unknown_timeout"


class ProviderError(Exception):
    """The provider could not complete generation."""

    http_status: int | None = None


class ConfigurationError(ProviderError):
    """Invalid provider configuration."""


class AuthenticationError(ProviderError):
    """Credentials are missing or invalid."""


class AccessDeniedError(ProviderError):
    """The account lacks permission."""


class UnsupportedRequestError(ProviderError):
    """The model or requested capability is unavailable."""


class ResponseError(ProviderError):
    """Output is missing, incomplete or invalid."""


class TransientError(ProviderError):
    """A temporary service or transport error."""


class RateLimitError(TransientError):
    """Quota or rate limit reached."""


class RequestTimeoutError(TransientError):
    """The request exceeded its timeout."""

    category: TimeoutCategory = TimeoutCategory.UNKNOWN
