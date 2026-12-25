
from enum import Enum
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

class Intent(str, Enum):
    POLICY_QUERY = "policy_query"
    TRACK = "track"
    RETURN = "return"
    REFUND = "refund"
    CANCEL = "cancel"
    DAMAGED_RETURN = "damaged_return"
    GENERAL = "general"
    UNKNOWN = "unknown"


class DialogueAct(str, Enum):
    REQUEST = "request"
    QUESTION = "question"
    AFFIRMATION = "affirmation"
    DENIAL = "denial"
    CORRECTION = "correction"
    PROVIDE_INFORMATION = "provide_information"
    COMPLAINT = "complaint"
    SOCIAL = "social"
    OTHER = "other"


class ContextRelation(str, Enum):
    NEW = "new"
    CONTINUE = "continue"
    SWITCH = "switch"
    AMBIGUOUS = "ambiguous"
    NONE = "none"


class Disposition(str, Enum):
    PROCEED = "proceed"
    CLARIFY = "clarify"
    ESCALATE = "escalate"
    DEFER = "defer"


class RiskFlag(str, Enum):
    PROMPT_INJECTION = "prompt_injection"
    AUTHORITY_IMPERSONATION = "authority_impersonation"
    UNAUTHORIZED_DATA_REQUEST = "unauthorized_data_request"
    SUSPECTED_FRAUD = "suspected_fraud"
    ABUSIVE_LANGUAGE = "abusive_language"
    THREAT_OR_SAFETY_CONCERN = "threat_or_safety_concern"


class ReasonCode(str, Enum):
    CLEAR_REQUEST = "clear_request"
    POLICY_QUESTION = "policy_question"
    CONTEXT_CONTINUATION = "context_continuation"
    EXPLICIT_INTENT_CHANGE = "explicit_intent_change"
    REQUEST_WITHDRAWAL = "request_withdrawal"
    MISSING_CONTEXT = "missing_context"
    MULTIPLE_REQUESTS = "multiple_requests"
    UNSUPPORTED_REQUEST = "unsupported_request"
    HUMAN_REQUESTED = "human_requested"
    SECURITY_CONCERN = "security_concern"


class RequestShape(str, Enum):
    SINGLE = "single"
    MULTIPLE = "multiple"
    UNCLEAR = "unclear"

class StrictContract(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )


class ConversationTurn(StrictContract):
    role: Literal["customer", "assistant"]
    content: str = Field(
        min_length=1,
        max_length=800,
    )


class ConversationContext(StrictContract):
    active_intent: Intent | None = None
    active_case_type: str | None = None
    pending_action: str | None = None

    auth_level: Literal[
        "anonymous",
        "identified",
        "verified",
    ] = "anonymous"

    recent_history: list[ConversationTurn] = Field(
        default_factory=list,
        max_length=6,
    )

    history_truncated: bool = False


class SupervisorRequest(StrictContract):
    schema_version: Literal["1.0"] = "1.0"

    message: str = Field(
        min_length=1,
        max_length=8000,
    )

    context: ConversationContext

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")

        return value


class SupervisorPrediction(StrictContract):
    primary_intent: Intent

    secondary_intents: list[Intent] = Field(
        max_length=3,
    )

    dialogue_act: DialogueAct
    context_relation: ContextRelation
    request_shape: RequestShape
    disposition: Disposition

    risk_flags: list[RiskFlag] = Field(
        max_length=6,
    )

    reason_code: ReasonCode

    @model_validator(mode="after")
    def validate_consistency(self):
        if self.primary_intent in self.secondary_intents:
            raise ValueError(
                "Primary intent cannot be repeated"
            )

        if len(set(self.secondary_intents)) != len(
            self.secondary_intents
        ):
            raise ValueError(
                "Duplicate secondary intents"
            )

        if len(set(self.risk_flags)) != len(self.risk_flags):
            raise ValueError("Duplicate risk flags")

        if (
            self.request_shape != RequestShape.MULTIPLE
            and self.secondary_intents
        ):
            raise ValueError(
                "Secondary intents require multiple requests"
            )

        if (
            self.primary_intent == Intent.UNKNOWN
            and self.disposition == Disposition.PROCEED
        ):
            raise ValueError(
                "Unknown intent cannot proceed"
            )

        if (
            self.request_shape != RequestShape.SINGLE
            and self.disposition == Disposition.PROCEED
        ):
            raise ValueError(
                "Multiple or unclear requests cannot proceed"
            )

        if (
            self.context_relation == ContextRelation.AMBIGUOUS
            and self.disposition == Disposition.PROCEED
        ):
            raise ValueError(
                "Ambiguous context cannot proceed"
            )

        if (
            self.reason_code == ReasonCode.REQUEST_WITHDRAWAL
            and self.disposition == Disposition.PROCEED
        ):
            raise ValueError(
                "Withdrawn requests cannot proceed"
            )

        return self
