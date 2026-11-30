class FinOfferError(Exception):
    """Base exception for all domain errors."""


class NotFoundError(FinOfferError):
    def __init__(self, resource: str, resource_id: object) -> None:
        super().__init__(f"{resource} not found: {resource_id}")
        self.resource = resource
        self.resource_id = resource_id


class TenantMismatchError(FinOfferError):
    """Raised when a resource does not belong to the authenticated tenant."""


class EligibilityError(FinOfferError):
    """Raised when eligibility evaluation fails unexpectedly."""


class DuplicateError(FinOfferError):
    def __init__(self, resource: str, resource_id: object) -> None:
        super().__init__(f"{resource} already exists: {resource_id}")


class InfrastructureError(FinOfferError):
    """Raised when an infrastructure call fails (SQS, Redis, etc.)."""
