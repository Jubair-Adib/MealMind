"""Domain enumerations stored as VARCHAR + CHECK constraints (see db/types.str_enum)."""

from __future__ import annotations

import enum


class UserRole(enum.StrEnum):
    STUDENT = "student"
    MODERATOR = "moderator"
    ADMIN = "admin"
    # Runs one or more canteens: sees and records only the canteens assigned to them.
    CANTEEN_MANAGER = "canteen_manager"


class AccountStatus(enum.StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class DataSource(enum.StrEnum):
    """Provenance of a record. Synthetic data is always labelled as such."""

    FIELD_SURVEY = "field_survey"
    OWNER_SUBMITTED = "owner_submitted"
    STUDENT_SUBMITTED = "student_submitted"
    ADMIN_ENTERED = "admin_entered"
    PUBLIC_RECORD = "public_record"
    SYNTHETIC_SEED = "synthetic_seed"


class AcademicUnitKind(enum.StrEnum):
    DEPARTMENT = "department"
    INSTITUTE = "institute"


class Residency(enum.StrEnum):
    RESIDENT = "resident"
    ATTACHED = "attached"
    NON_RESIDENT = "non_resident"


class DuVerificationStatus(enum.StrEnum):
    """Student status from institutional email (ADR 0023).

    VERIFIED: the account confirmed ownership of an email address at one of its institution's
    student email domains. It shows the address belongs to the institution; it is not proof of
    current enrolment. Set only by the server (``identity.student_email``).
    """

    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class VerificationEvidenceType(enum.StrEnum):
    """Legacy (document review, retired by ADR 0023): kept only for the unused table."""

    STUDENT_ID_CARD = "student_id_card"
    REGISTRATION_CARD = "registration_card"
    ADMISSION_LETTER = "admission_letter"
    IN_PERSON = "in_person"
    OTHER_DOCUMENT = "other_document"


class VerificationRequestStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class ConsentType(enum.StrEnum):
    INTERACTION_LOGGING = "interaction_logging"
    GEOLOCATION = "geolocation"
    RESEARCH_USE = "research_use"


class PlaceStatus(enum.StrEnum):
    """Operational status only. Visibility is separate (published_at / archived_at)."""

    ACTIVE = "active"
    TEMPORARILY_CLOSED = "temporarily_closed"
    PERMANENTLY_CLOSED = "permanently_closed"


class AreaKind(enum.StrEnum):
    LANDMARK = "landmark"
    COMMERCIAL_AREA = "commercial_area"
    DEPARTMENT = "department"
    RESIDENTIAL_HALL = "residential_hall"
    OTHER = "other"


class LocationMethod(enum.StrEnum):
    """How a coordinate was obtained (geographic provenance)."""

    GPS_PHONE = "gps_phone"
    GPS_DEVICE = "gps_device"
    SURVEYED_OTHER = "surveyed_other"
    SYNTHETIC = "synthetic"
    # Taken from a published external source (e.g. OpenStreetMap) -- NOT field-surveyed.
    EXTERNAL_REFERENCE = "external_reference"
    # Legacy coordinates recorded before Phase 4 without a method. Never chosen for new data.
    UNSPECIFIED = "unspecified"


class ImportKind(enum.StrEnum):
    CAMPUS_AREAS = "campus_areas"
    FOOD_PLACES = "food_places"
    MENU_ITEMS = "menu_items"
    FIELD_OBSERVATIONS = "field_observations"


class RecordVerificationStatus(enum.StrEnum):
    """Verification state of catalogue data (places, prices)."""

    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DISPUTED = "disputed"


class ReviewStatus(enum.StrEnum):
    PUBLISHED = "published"
    PENDING = "pending"
    HIDDEN = "hidden"  # by a moderator; restorable
    REMOVED = "removed"
    WITHDRAWN = "withdrawn"  # by its author; can be re-published by editing


class NutritionBasis(enum.StrEnum):
    """How a menu item's nutrition values were obtained (always shown with the values)."""

    ESTIMATE = "estimate"  # calculated from a cited food-composition table / recipe
    VERIFIED = "verified"  # measured or confirmed first-hand (e.g. lab analysis, standard recipe)


class CrowdLevel(enum.StrEnum):
    """How busy a place is right now, as reported (Feature 07)."""

    LOW = "low"
    MODERATE = "moderate"
    BUSY = "busy"


class WaitBand(enum.StrEnum):
    """Reported waiting time for food, in minutes."""

    UNDER_5 = "under_5"  # 0-5
    FROM_5_TO_10 = "5_to_10"
    FROM_10_TO_20 = "10_to_20"
    OVER_20 = "over_20"


class CrowdSource(enum.StrEnum):
    STAFF = "staff"  # the place's canteen manager or a MealMind admin
    STUDENT = "student"


class SyntheticDataset(enum.StrEnum):
    """Which synthetic dataset a row belongs to. NULL = real data."""

    DEV_FIXTURE = "dev_fixture"  # small labelled test fixtures (`make seed`, E2E)
    DEMO = "demo"  # generated demonstration dataset (`make seed-demo`)


class InstitutionVerificationPolicy(enum.StrEnum):
    """How an institution confirms that an account belongs to one of its students."""

    # Confirmed ownership of an email address at one of the institution's student domains.
    INSTITUTIONAL_EMAIL = "institutional_email"


class ReportReason(enum.StrEnum):
    SPAM = "spam"
    OFFENSIVE = "offensive"
    FALSE_INFORMATION = "false_information"
    CONFLICT_OF_INTEREST = "conflict_of_interest"
    PRIVACY = "privacy"
    OTHER = "other"


class ReportStatus(enum.StrEnum):
    OPEN = "open"
    DISMISSED = "dismissed"
    ACTIONED = "actioned"


class ModerationTargetType(enum.StrEnum):
    REVIEW = "review"
    USER = "user"
    FOOD_PLACE = "food_place"


class ModerationActionType(enum.StrEnum):
    HIDE_REVIEW = "hide_review"
    RESTORE_REVIEW = "restore_review"
    REMOVE_REVIEW = "remove_review"
    WARN_USER = "warn_user"
    SUSPEND_USER = "suspend_user"
    REINSTATE_USER = "reinstate_user"
    HIDE_PLACE = "hide_place"
    RESTORE_PLACE = "restore_place"
    DISMISS_REPORT = "dismiss_report"  # Phase 5: report rejected, review stays visible


class VisitSource(enum.StrEnum):
    SELF_REPORTED = "self_reported"
    REVIEW = "review"


class RecommendationInteractionType(enum.StrEnum):
    IMPRESSION = "impression"
    CLICK = "click"
    SAVE = "save"
    DISMISS = "dismiss"
    HELPFUL = "helpful"
    NOT_HELPFUL = "not_helpful"
    TOO_EXPENSIVE = "too_expensive"
    TOO_FAR = "too_far"
    VISIT_INTENT = "visit_intent"  # "I plan to go here" (Phase 7)


class MealTime(enum.StrEnum):
    """Service period of a canteen sales / pre-order record (canteen demand prediction)."""

    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    SNACKS = "snacks"
    DINNER = "dinner"
