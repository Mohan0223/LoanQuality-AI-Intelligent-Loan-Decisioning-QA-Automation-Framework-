"""Import reviewed model classes to register all initial tables in Base.metadata."""

from app.models.audit import AuditLog
from app.models.authentication import AuthRateLimit, Notification
from app.models.decisions import (
    DecisionAssignment,
    DecisionExecution,
    DecisionPolicy,
    DecisionProviderAttempt,
    LoanDecision,
)
from app.models.identity import (
    AccountToken,
    Permission,
    RefreshToken,
    Role,
    RolePermission,
    SessionFamily,
    User,
    UserRole,
)
from app.models.kyc import (
    KycCase,
    KycDocument,
    KycProviderAttempt,
    KycVerification,
    MockProviderControl,
    SyntheticIdentityClaim,
)
from app.models.loans import (
    Applicant,
    ApplicationStatusHistory,
    FinancialProfile,
    IdempotencyRequest,
    LoanApplication,
    LoanProduct,
)
from app.models.reviews import (
    ReviewAssignment,
    ReviewEvent,
    ReviewEvidenceAcceptance,
    ReviewEvidenceRequest,
    ReviewEvidenceSubmission,
    ReviewEvidenceVerification,
    ReviewOverrideGrant,
    ReviewResolution,
)

__all__ = [
    "AccountToken",
    "Applicant",
    "ApplicationStatusHistory",
    "AuditLog",
    "AuthRateLimit",
    "DecisionAssignment",
    "DecisionExecution",
    "DecisionPolicy",
    "DecisionProviderAttempt",
    "LoanDecision",
    "FinancialProfile",
    "IdempotencyRequest",
    "KycCase",
    "KycDocument",
    "KycProviderAttempt",
    "KycVerification",
    "MockProviderControl",
    "SyntheticIdentityClaim",
    "LoanApplication",
    "LoanProduct",
    "Notification",
    "Permission",
    "RefreshToken",
    "Role",
    "RolePermission",
    "ReviewAssignment",
    "ReviewEvent",
    "ReviewEvidenceRequest",
    "ReviewEvidenceSubmission",
    "ReviewEvidenceVerification",
    "ReviewEvidenceAcceptance",
    "ReviewOverrideGrant",
    "ReviewResolution",
    "SessionFamily",
    "User",
    "UserRole",
]
