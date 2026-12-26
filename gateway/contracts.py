"""Additive V3 contracts; legacy routes retain their existing response fields."""
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator
from urllib.parse import urlsplit


class StrictDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProfileFields(StrictDTO):
    website_url: str = Field(default="", max_length=2048)
    support_hours: str = Field(default="", max_length=256)
    timezone: str = Field(default="UTC", max_length=64)
    widget_greeting: str = Field(default="How can we help?", min_length=1, max_length=140)
    widget_accent_colour: str = Field(default="#DCF58F", pattern=r"^#[0-9A-Fa-f]{6}$")
    widget_position: Literal["bottom_right", "bottom_left"] = "bottom_right"

    @field_validator("website_url")
    @classmethod
    def website(cls, value):
        if value:
            url = urlsplit(value)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("Use an HTTPS website URL without credentials")
        return value  # Stored only; never fetched.

    @field_validator("timezone")
    @classmethod
    def timezone_name(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown timezone")
        return value


class HandoffInput(StrictDTO):
    email: str = Field(min_length=3, max_length=256, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    order_number: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[\w #./-]+$")


class HandoffResult(StrictDTO):
    id: str
    case_id: str
    status: Literal["human_owned"]
    created_at: str
    notification_status: Literal["unavailable", "queued", "delivered", "failed"] = "unavailable"


class SetupResult(StrictDTO):
    current_step: Literal["brand", "policies", "test", "install"]
    profile_saved: bool
    policies_available: bool
    completed: bool = False
    blockers: list[str]
    test_accepted: bool = False
    installation_state: Literal["not_checked", "skipped", "verified"] = "not_checked"
    policy_active: bool = False


class WidgetConfig(StrictDTO):
    tenant_id: str
    display_name: str
    support_email: str
    support_hours: str
    timezone: str
    greeting: str
    accent_colour: str
    position: Literal["bottom_right", "bottom_left"]
    state: Literal["active", "paused", "not_active"]
    answer_delivery: Literal["buffered"] = "buffered"
    max_message_characters: int = 1000


class SessionResult(StrictDTO):
    session_id: str
    tenant_id: str
    expires_at: str


class TestMessage(StrictDTO):
    message: str = Field(min_length=1, max_length=1000)

    @field_validator("message")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value


class TextPolicy(StrictDTO):
    title: str = Field(min_length=1, max_length=128)
    category: Literal["returns", "refunds", "shipping", "cancellation", "exchange", "other"]
    text: str = Field(min_length=1, max_length=100000)

    @field_validator("title", "text")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("Policy title and text cannot be blank")
        return value


class ActivationInput(StrictDTO):
    enabled: bool


class KnowledgeDocument(StrictDTO):
    id: str
    document_id: str | None = None
    filename: str
    page_count: int
    status: Literal["ingested", "error", "deleted", "superseded"]
    error: str | None
    created_at: str | None


class ActivationResult(StrictDTO):
    policy_assistant_active: bool
    order_checks_enabled: Literal[False] = False
    financial_actions_enabled: Literal[False] = False


class OrderCheckResult(StrictDTO):
    id: str
    status: Literal["PENDING", "APPROVED", "DECLINED", "CANCELLED"]
    enabled: Literal[False] = False
    blockers: list[str] = Field(default_factory=list)


class OrderCheckList(StrictDTO):
    items: list[OrderCheckResult]


class KnowledgeCapabilities(StrictDTO):
    pdf: bool
    text: bool
    store_import: bool
    versions: bool
    restore: bool
    coverage: Literal["not_evaluated"]
    replacement: Literal["unavailable", "available"]


class TestTurnResult(BaseModel):
    model_config = ConfigDict(extra="allow")  # Existing buffered chat metadata retained.
    response: str
    case_id: str | None = None
    answer_delivery: Literal["buffered"]
    disposition: Literal["human_owned", "handoff", "blocked", "answered"]


class EvidenceList(StrictDTO):
    items: list[dict]


class DashboardResult(StrictDTO):
    total_live_conversations: int
    resolved_conversations: int
    human_handoff_conversations: int
    bot_handled_conversations: int
    needs_you: int
    daily_usage: int
    daily_limit: int
    remaining: int
    percentage_consumed: float
    warning_state: Literal["normal", "warning", "limit_reached"]
    usage_basis: Literal["existing_daily_request_counter"]
    historical_usage_provenance: Literal["unverified"]
    legacy_conversations_excluded: int
    test_interactions: int
    setup: SetupResult
    policy_coverage: dict


class VersionEdit(TextPolicy):
    expected_revision: int = Field(ge=1)


class VersionRestore(StrictDTO):
    version_id: str = Field(min_length=1, max_length=64)
    expected_revision: int = Field(ge=1)


class SetupProgressInput(StrictDTO):
    accept_test: bool = False
    skip_installation: bool = False


class DocumentVersion(StrictDTO):
    version_id: str
    source_type: Literal['pdf', 'text', 'unknown']
    content_digest: str | None
    created_at: str
    state: Literal['Active', 'Superseded', 'Failed', 'Deleted']
    failure_reason: str | None


class VersionedDocument(StrictDTO):
    document_id: str
    title: str
    revision: int
    active_version_id: str | None
    deleted: bool
    versions: list[DocumentVersion]


class BufferedChatResponse(BaseModel):
    model_config = ConfigDict(extra='allow')
    response: str
    case_id: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    answer_delivery: Literal['buffered'] = 'buffered'
    disposition: Literal['human_owned','handoff','blocked','answered']


class InboxItem(BaseModel):
    model_config = ConfigDict(extra='allow')
    id: str
    brandId: str
    status: str
    subject: str
    provenance: Literal['LIVE','TEST','LEGACY']


class InboxPage(StrictDTO):
    items: list[InboxItem]
    next_cursor: str | None
    sort: Literal['created_at_desc_id_desc']


class InboxMessage(StrictDTO):
    id: int
    author: str
    body: str
    citation: str | None = None
    createdAt: str


class InboxDetail(StrictDTO):
    conversation: InboxItem
    handoff: dict | None
    evidence: list[dict]
    deliveries: list[dict]
    messages: list[InboxMessage]


class BrandSettingsResponse(ProfileFields):
    brand_name: str
    tone: str
    support_email: str
    auto_refund_max: float
    manager_refund_max: float


class APIError(StrictDTO):
    code: str
    message: str
    request_id: str
    retryable: bool


class APIErrorResponse(StrictDTO):
    detail: str
    error: APIError
