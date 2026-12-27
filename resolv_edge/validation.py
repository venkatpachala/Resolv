
from resolv_edge.contracts import (
    ContextRelation,
    Intent,
    SupervisorPrediction,
    SupervisorRequest,
)


class PredictionContextError(ValueError):
    pass


def validate_prediction_context(
    request: SupervisorRequest,
    prediction: SupervisorPrediction,
) -> None:

    context = request.context
    active_intent = context.active_intent
    has_conversation_context = (
        active_intent not in (None, Intent.UNKNOWN)
        or bool(context.pending_action)
        or bool(context.active_case_type)
        or bool(context.recent_history)
    )

    if prediction.context_relation in (
        ContextRelation.CONTINUE,
        ContextRelation.SWITCH,
    ):
        if not has_conversation_context:
            raise PredictionContextError(
                "Continuation or switch requires conversation context"
            )

    if prediction.context_relation == ContextRelation.SWITCH:
        if prediction.primary_intent == active_intent:
            raise PredictionContextError(
                "Intent switch must change the active intent"
            )

        if prediction.primary_intent == Intent.UNKNOWN:
            raise PredictionContextError(
                "Cannot switch to an unknown intent"
            )
