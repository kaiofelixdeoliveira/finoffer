"""Normalised LLM errors (ADR-009): the domain never sees provider SDK exceptions."""


class LLMError(Exception):
    """Base error for any failure talking to an LLM provider."""


class LLMRateLimitError(LLMError):
    """Transient: the provider throttled the request."""


class LLMUnavailableError(LLMError):
    """Transient: the provider is temporarily unreachable or failing."""


TRANSIENT_ERRORS: tuple[type[LLMError], ...] = (LLMRateLimitError, LLMUnavailableError)
