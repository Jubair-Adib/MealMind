"""Import every ORM model so Base.metadata is complete (Alembic autogenerate, tests)."""

from mealmind_api.modules.audit.models import AuditLog
from mealmind_api.modules.catalog.models import (
    CampusArea,
    FieldObservation,
    FoodPlace,
    MealCategory,
    MenuItem,
    MenuItemPriceHistory,
    PlaceCategory,
    PlaceRatingSummary,
)
from mealmind_api.modules.data_import.models import ImportBatch
from mealmind_api.modules.demo.models import SyntheticDatasetRun
from mealmind_api.modules.engagement.models import (
    ModerationAction,
    PlaceVisit,
    Review,
    ReviewReport,
    UserFavorite,
    UserPreferenceProfile,
)
from mealmind_api.modules.identity.models import (
    AuthRateLimit,
    EmailVerificationToken,
    User,
    UserConsent,
    UserSession,
)
from mealmind_api.modules.institutions.models import Institution
from mealmind_api.modules.organization.models import (
    AcademicUnit,
    ResidentialHall,
    StudentProfile,
)
from mealmind_api.modules.recommendations.ml.models import MLModelActivation
from mealmind_api.modules.recommendations.models import (
    RecommendationInteraction,
    RecommendationRun,
    RecommendationRunItem,
)
from mealmind_api.modules.verification.models import StudentVerificationRequest

__all__ = [
    "AcademicUnit",
    "AuditLog",
    "AuthRateLimit",
    "CampusArea",
    "EmailVerificationToken",
    "FieldObservation",
    "FoodPlace",
    "ImportBatch",
    "Institution",
    "MLModelActivation",
    "MealCategory",
    "MenuItem",
    "MenuItemPriceHistory",
    "ModerationAction",
    "PlaceCategory",
    "PlaceRatingSummary",
    "PlaceVisit",
    "RecommendationInteraction",
    "RecommendationRun",
    "RecommendationRunItem",
    "ResidentialHall",
    "Review",
    "ReviewReport",
    "StudentProfile",
    "StudentVerificationRequest",
    "SyntheticDatasetRun",
    "User",
    "UserConsent",
    "UserFavorite",
    "UserPreferenceProfile",
    "UserSession",
]
