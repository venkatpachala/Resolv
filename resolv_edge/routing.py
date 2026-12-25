
from enum import Enum

from resolv_edge.contracts import (
    Disposition,
    Intent,
    ReasonCode,
    SupervisorPrediction,
)


class Route(str, Enum):
    KNOWLEDGE = "knowledge"
    CONVERSATIONAL = "conversational"
    IDENTITY_GATE = "identity_gate"
    CLARIFICATION = "clarification"
    HUMAN_REVIEW = "human_review"
    FALLBACK = "fallback"
    HOLD = "hold"
    BLOCKED = "blocked"


INTENT_ROUTES = {
    Intent.POLICY_QUERY: Route.KNOWLEDGE,
    Intent.GENERAL: Route.CONVERSATIONAL,
    Intent.TRACK: Route.IDENTITY_GATE,
    Intent.RETURN: Route.IDENTITY_GATE,
    Intent.REFUND: Route.IDENTITY_GATE,
    Intent.CANCEL: Route.IDENTITY_GATE,
    Intent.DAMAGED_RETURN: Route.IDENTITY_GATE,
}


def resolve_route(
    prediction: SupervisorPrediction,
    *,
    guardrails_blocked: bool,
) -> Route:

    if guardrails_blocked:
        return Route.BLOCKED

    if prediction.risk_flags:
        return Route.HUMAN_REVIEW

    if prediction.reason_code == ReasonCode.REQUEST_WITHDRAWAL:
        return Route.HOLD

    if prediction.disposition == Disposition.ESCALATE:
        return Route.HUMAN_REVIEW

    if prediction.disposition == Disposition.CLARIFY:
        return Route.CLARIFICATION

    if prediction.disposition == Disposition.DEFER:
        return Route.FALLBACK

    return INTENT_ROUTES.get(
        prediction.primary_intent,
        Route.FALLBACK,
    )
