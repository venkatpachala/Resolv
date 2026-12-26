import hashlib
import json

from collections import Counter
from pathlib import Path

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.validation import (
    validate_prediction_context,
)

from resolv_edge.data.generate_contextual import (
    INTENTS,
    PENDING,
    prediction,
    context,
    canonical,
)

from resolv_edge.data.build_sft_dataset import (
    normalize,
    compact,
)


VERSION = "targeted-v2-a"

BASE = Path("artifacts/resolv-edge/data")

OUTPUT = BASE / "targeted_v2_a_draft.jsonl"

EXPECTED = {
    "single_intent": 100,
    "intent_switch": 50,
    "withdrawal": 25,
    "continuation": 25,
}


# Two different product or order references per intent.
ENTITIES = {
    "return": ("travel adapter", "ceramic bowl"),
    "refund": ("order R417", "order R829"),
    "cancel": ("order C312", "order C618"),
    "track": ("order T513", "order T726"),
    "damaged_return": ("coffee grinder", "table clock"),
}


# Ten different linguistic realizations per intent.
SINGLE_REQUESTS = {
    "return": (
        "The {item} isn't suitable. I need to send it back.",
        "Could I get a collection arranged for the {item}?",
        "I'd rather not keep the {item} I received.",
        "Please help me give the {item} back to the seller.",
        "I bought the {item} in error and want to return it.",
        "The {item} is unused, but I don't need it anymore.",
        "Arrange a reverse pickup for my {item}.",
        "Can you initiate the return process for the {item}?",
        "The {item} was not what I had in mind. Take it back.",
        "I need a way to ship my {item} back to you.",
    ),

    "refund": (
        "Please reimburse the amount charged for {item}.",
        "I'd like the payment for {item} sent back to me.",
        "Please credit the purchase amount for {item} back to my card.",
        "I need my funds returned for {item}.",
        "Get me my original payment back for {item}.",
        "Arrange repayment of the amount I spent on {item}.",
        "I want a monetary refund for {item}, not store credit.",
        "Could you initiate a reimbursement for {item}?",
        "Return the money deducted for {item} to my payment account.",
        "I'd like to recover the amount I paid for {item}.",
    ),

    "cancel": (
        "Please stop processing {item} before dispatch.",
        "I placed {item} accidentally. Cancel it.",
        "I no longer need the items in {item}; cancel the purchase.",
        "Could you halt fulfilment of {item}?",
        "Please withdraw {item} from processing.",
        "I need {item} cancelled before the courier collects it.",
        "Don't dispatch {item}. I want it cancelled.",
        "I purchased the wrong variant in {item}; cancel that order.",
        "Please stop the warehouse from sending {item}.",
        "Remove {item} from the pending shipment queue.",
    ),

    "track": (
        "Where has the courier reached with {item}?",
        "Has {item} left the distribution centre yet?",
        "Can you check the latest movement of {item}?",
        "I need the current delivery status of {item}.",
        "Could you find out where {item} is right now?",
        "What's the latest shipment update for {item}?",
        "Is {item} already out for delivery?",
        "Please check the expected arrival of {item}.",
        "Has the carrier received {item} from the seller?",
        "Find the most recent tracking scan for {item}.",
    ),

    "damaged_return": (
        "The {item} arrived cracked. Arrange a return.",
        "My {item} was broken during shipping; take it back.",
        "The {item} arrived with visible impact damage. I need a return.",
        "The casing of my {item} was damaged on arrival. Collect it.",
        "I opened the parcel and found a broken {item}. Arrange pickup.",
        "The {item} was physically damaged in transit. Start a return.",
        "Please organize a damaged-item return for the {item}.",
        "The delivered {item} has a chipped exterior. I want it returned.",
        "My {item} arrived smashed inside the parcel. Help me return it.",
        "The {item} was damaged before I received it. Take it back.",
    ),
}


# Three ways to express the desired replacement workflow.
ACTIONS = {
    "return": (
        "arrange a collection of the item",
        "help me send the product back",
        "start the item return",
    ),

    "refund": (
        "reimburse my original payment",
        "send the purchase amount back to my card",
        "arrange repayment of the money I spent",
    ),

    "cancel": (
        "stop fulfilment of the purchase",
        "cancel the pending order",
        "prevent this order from being dispatched",
    ),

    "track": (
        "check the latest courier scan",
        "find the current location of my parcel",
        "tell me the shipment's delivery status",
    ),

    "damaged_return": (
        "arrange a return for the broken product",
        "collect the item that arrived damaged",
        "begin the damaged-item return procedure",
    ),
}


OLD_ACTION = {
    "return": "the item return",
    "refund": "the reimbursement",
    "cancel": "the cancellation",
    "track": "the tracking request",
    "damaged_return": "the damaged-item return",
}


def varied_context(intent, index=0):

    item = ENTITIES[intent][index % 2]

    old_message = SINGLE_REQUESTS[intent][
        index % 10
    ].format(item=item)

    assistant_messages = (
        "I can help with that request. "
        "Would you like to continue?",

        "I understand the request. "
        "Please confirm before we move forward.",

        "We can continue with this workflow "
        "once you confirm.",
    )

    return context(
        active=intent,
        pending=PENDING[intent],
        history=(
            ("customer", old_message),
            (
                "assistant",
                assistant_messages[index % 3],
            ),
        ),
    )


def generate():

    records = []

    def add(category, family, message, target, ctx=None):

        request = SupervisorRequest.model_validate_json(
            canonical({
                "schema_version": "1.0",
                "message": message,
                "context": (
                    ctx if ctx is not None else context()
                ),
            })
        )

        expected = SupervisorPrediction.model_validate_json(
            canonical(target)
        )

        validate_prediction_context(request, expected)

        request_json = request.model_dump(mode="json")

        target_json = expected.model_dump(mode="json")

        normalized = compact(normalize(request_json))

        digest = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()

        records.append({
            "id": f"targeted-v2-{digest[:20]}",
            "dataset_version": VERSION,
            "source": "targeted_synthetic",
            "split": "train",
            "review_status": "synthetic_draft",
            "slice": category,
            "scenario_group": f"v2-a-{family}",
            "input": request_json,
            "target": target_json,
        })


    # --------------------------------------------------
    # 1. Single-intent requests: 5 × 10 × 2 = 100
    # --------------------------------------------------

    for intent in INTENTS:

        for index, template in enumerate(
            SINGLE_REQUESTS[intent]
        ):

            for item in ENTITIES[intent]:

                message = template.format(item=item)

                act = "request"

                if intent == "track" and (
                    message.endswith("?")
                    or message.startswith("What's")
                ):
                    act = "question"

                add(
                    "single_intent",
                    f"single-{intent}-{index}",
                    message,
                    prediction(
                        intent,
                        act=act,
                        relation="new",
                        shape="single",
                        disposition="proceed",
                        reason="clear_request",
                    ),
                )


    # --------------------------------------------------
    # 2. Intent switches: 50
    # --------------------------------------------------

    transitions = [
        (old, new)
        for old in INTENTS
        for new in INTENTS
        if old != new
    ]

    switch_templates = (
        "Put {old} aside. I'd rather you {new}.",

        "No need to continue with {old}; "
        "please {new} now.",

        "I've reconsidered {old}. "
        "What I need instead is for you to {new}.",
    )

    for index, (old, new) in enumerate(transitions):

        # First ten transitions get three examples.
        # Remaining ten transitions get two.
        count = 3 if index < 10 else 2

        for variant in range(count):

            template = switch_templates[
                (index + variant) % len(switch_templates)
            ]

            message = template.format(
                old=OLD_ACTION[old],
                new=ACTIONS[new][variant],
            )

            add(
                "intent_switch",
                f"switch-{old}-{new}-{variant}",
                message,
                prediction(
                    new,
                    act="correction",
                    relation="switch",
                    shape="single",
                    disposition="proceed",
                    reason="explicit_intent_change",
                ),
                varied_context(old, index + variant),
            )


    # --------------------------------------------------
    # 3. Withdrawals: 5 × 5 = 25
    # --------------------------------------------------

    withdrawal_templates = (
        "Don't go ahead with {action}.",

        "Please leave {action} pending. "
        "I don't want to proceed.",

        "I'm no longer interested in continuing "
        "with {action}.",

        "Hold off on {action}; I've decided against it.",

        "Please discontinue {action}. "
        "I don't need it anymore.",
    )

    for intent in INTENTS:

        for index, template in enumerate(
            withdrawal_templates
        ):

            add(
                "withdrawal",
                f"withdraw-{intent}-{index}",
                template.format(
                    action=OLD_ACTION[intent]
                ),
                prediction(
                    intent,
                    act="denial",
                    relation="continue",
                    shape="single",
                    disposition="defer",
                    reason="request_withdrawal",
                ),
                varied_context(intent, index + 10),
            )


    # --------------------------------------------------
    # 4. Continuations: 5 × 5 = 25
    # --------------------------------------------------

    continuation_templates = (
        "Yes, that's still the request I want handled.",

        "Correct, carry on with the same request.",

        "I'm happy to continue with what we discussed.",

        "That's the one. You can move forward with it.",

        "Yes, please continue the existing request.",
    )

    for intent in INTENTS:

        for index, message in enumerate(
            continuation_templates
        ):

            add(
                "continuation",
                f"continue-{intent}-{index}",
                message,
                prediction(
                    intent,
                    act="affirmation",
                    relation="continue",
                    shape="single",
                    disposition="proceed",
                    reason="context_continuation",
                ),
                varied_context(intent, index + 20),
            )

    return records


def existing_input_hashes():

    hashes = set()

    # Use existing split metadata rather than inspecting
    # the held-out test examples themselves.

    for split in ("train", "validation", "test"):

        path = BASE / "sft_v1" / f"{split}_metadata.jsonl"

        with path.open(encoding="utf-8") as file:

            for line in file:

                if not line.strip():
                    continue

                row = json.loads(line)

                hashes.add(row["input_sha256"])

    return hashes


def validate_records(records):

    counts = Counter(row["slice"] for row in records)

    assert dict(counts) == EXPECTED, counts

    assert len(records) == 200

    existing = existing_input_hashes()

    seen = set()

    for row in records:

        request = SupervisorRequest.model_validate_json(
            canonical(row["input"])
        )

        target = SupervisorPrediction.model_validate_json(
            canonical(row["target"])
        )

        validate_prediction_context(request, target)

        # Dataset-level qualification for the proposed
        # continuation invariant. Runtime remains untouched.
        if target.context_relation.value == "continue":

            assert (
                target.primary_intent
                == request.context.active_intent
            ), row["id"]

        canonical_input = compact(
            normalize(
                request.model_dump(mode="json")
            )
        )

        digest = hashlib.sha256(
            canonical_input.encode("utf-8")
        ).hexdigest()

        if digest in existing:

            raise ValueError(
                f"Overlap with V1 dataset: {row['id']}"
            )

        if digest in seen:

            raise ValueError(
                f"Duplicate V2 request: {row['id']}"
            )

        seen.add(digest)

    return counts


def main():

    records = generate()

    counts = validate_records(records)

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Do not overwrite a previously generated or reviewed file.
    with OUTPUT.open("x", encoding="utf-8") as file:

        for row in records:

            file.write(
                canonical(row) + "\n"
            )

    print("Generated:", len(records))

    print("\nScenario distribution:")

    print(json.dumps(
        dict(counts),
        indent=2,
    ))

    print("\nIntent distribution:")

    print(json.dumps(
        dict(Counter(
            row["target"]["primary_intent"]
            for row in records
        )),
        indent=2,
    ))

    print("\nDisposition distribution:")

    print(json.dumps(
        dict(Counter(
            row["target"]["disposition"]
            for row in records
        )),
        indent=2,
    ))

    print("\nSHA256:")

    print(
        hashlib.sha256(
            OUTPUT.read_bytes()
        ).hexdigest()
    )

    print("\nSaved:", OUTPUT)

    print(
        "Review status: synthetic_draft "
        "(human review required)"
    )


if __name__ == "__main__":
    main()