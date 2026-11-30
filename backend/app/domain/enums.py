"""String enums stored as plain VARCHAR columns (portable across SQLite/PostgreSQL)."""
from enum import StrEnum


class Role(StrEnum):
    FARMER = "farmer"
    BUYER = "buyer"
    ADMIN = "admin"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class TokenPurpose(StrEnum):
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"


class VerificationStatus(StrEnum):
    NOT_SUBMITTED = "not_submitted"
    PENDING = "pending"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    MORE_INFO_REQUIRED = "more_information_required"


class CropCycleStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    HARVESTED = "harvested"
    CLOSED = "closed"
    ABANDONED = "abandoned"


class ObservationType(StrEnum):
    GENERAL = "general"
    PEST = "pest"
    DISEASE = "disease"
    NUTRIENT = "nutrient"
    WEATHER_DAMAGE = "weather_damage"


class Severity(StrEnum):
    NONE = "none"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"


class ActivityStatus(StrEnum):
    PLANNED = "planned"
    DONE = "done"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class ActivityType(StrEnum):
    IRRIGATION = "irrigation"
    FERTILIZER = "fertilizer"
    INSPECTION = "inspection"
    PEST_MONITORING = "pest_monitoring"
    SPRAYING = "spraying"
    HARVEST_PREPARATION = "harvest_preparation"
    EQUIPMENT_MAINTENANCE = "equipment_maintenance"
    SOWING = "sowing"
    LAND_PREPARATION = "land_preparation"
    OTHER = "other"


class InputCategory(StrEnum):
    SEED = "seed"
    FERTILIZER = "fertilizer"
    ORGANIC_MANURE = "organic_manure"
    PESTICIDE = "pesticide"
    HERBICIDE = "herbicide"
    IRRIGATION_MATERIAL = "irrigation_material"
    EQUIPMENT = "equipment"
    OTHER = "other"


class ExpenseCategory(StrEnum):
    SEED = "seed"
    FERTILIZER = "fertilizer"
    PESTICIDE = "pesticide"
    LABOUR = "labour"
    IRRIGATION = "irrigation"
    MACHINERY = "machinery"
    TRANSPORT = "transport"
    STORAGE = "storage"
    LAND_LEASE = "land_lease"
    PACKAGING = "packaging"
    OTHER = "other"


class ExpenseKind(StrEnum):
    PLANNED = "planned"
    ACTUAL = "actual"


class ListingStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    SOLD_OUT = "sold_out"
    DEACTIVATED = "deactivated"
    REMOVED_BY_MODERATOR = "removed_by_moderator"


class EnquiryStatus(StrEnum):
    OPEN = "open"
    RESPONDED = "responded"
    NEGOTIATING = "negotiating"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    ORDERED = "ordered"


class OfferStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COUNTERED = "countered"
    WITHDRAWN = "withdrawn"


class OrderStatus(StrEnum):
    PENDING_CONFIRMATION = "pending_confirmation"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    DISPUTED = "disputed"


class PaymentStatus(StrEnum):
    # The platform has no payment gateway; payment is never marked "paid" automatically.
    NOT_TRACKED = "not_tracked"
    REPORTED_BY_BUYER = "reported_by_buyer"
    CONFIRMED_BY_FARMER = "confirmed_by_farmer"


class AgentRunStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    SKIPPED = "skipped"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"
