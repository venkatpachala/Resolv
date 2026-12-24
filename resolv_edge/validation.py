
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

    active_intent = request.context.active_intent

    if prediction.context_relation in (
        ContextRelation.CONTINUE,
        ContextRelation.SWITCH,
    ):
        if active_intent in (None, Intent.UNKNOWN):
            raise PredictionContextError(
                "Continuation or switch requires active context"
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
