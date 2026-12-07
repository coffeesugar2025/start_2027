class DomainError(Exception):
    """Expected business-rule violation."""

class NotFoundError(DomainError):
    pass

class PermissionDeniedError(DomainError):
    pass

class ApprovalRequiredError(DomainError):
    pass
