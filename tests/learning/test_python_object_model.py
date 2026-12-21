"""Executable object-model lessons using support requests and conversation state.

Run with: uv run --no-sync pytest tests/learning/test_python_object_model.py -v
The deliberately unsafe default lives inside its test so every run starts fresh.
"""

from __future__ import annotations

from copy import copy, deepcopy
from typing import TypedDict

import pytest

from runtime.context import AuthContext, RequestContext
from runtime.models import SupportRequest


class Turn(TypedDict):
    role: str
    text: str


class Memory(TypedDict):
    conversation_turns: list[Turn]


def test_assignment_aliases_an_object_but_rebinding_changes_one_name() -> None:
    turns = ["customer: where is my order?"]
    alias = turns

    assert alias is turns
    alias.append("assistant: checking")
    assert turns == ["customer: where is my order?", "assistant: checking"]

    alias = []
    assert alias is not turns
    assert len(turns) == 2


def test_equal_requests_can_have_distinct_identities() -> None:
    first = RequestContext(message="Track my order")
    second = RequestContext(message="Track my order")

    # Dataclasses generate field-based equality by default.
    assert first == second
    assert first is not second
    assert id(first) != id(second)

    second.message = "Cancel my order"
    assert first != second
    assert first.message == "Track my order"


def test_immutable_tuple_can_refer_to_a_mutable_list() -> None:
    turns: list[str] = []
    envelope = ("session-1", turns)
    envelope[1].append("customer: hello")

    assert envelope == ("session-1", ["customer: hello"])
    with pytest.raises(TypeError):
        envelope[0] = "session-2"  # type: ignore[index]  # Deliberate invalid write.


def test_function_mutation_is_visible_but_parameter_rebinding_is_local() -> None:
    def record_then_rebind(turns: list[str]) -> list[str]:
        turns.append("assistant: checking")
        turns = ["local replacement"]
        return turns

    caller_turns = ["customer: track order"]
    replacement = record_then_rebind(caller_turns)

    assert caller_turns == ["customer: track order", "assistant: checking"]
    assert replacement == ["local replacement"]
    assert replacement is not caller_turns


def test_immutable_argument_update_requires_using_the_return_value() -> None:
    def increment(turn_count: int) -> int:
        turn_count += 1
        return turn_count

    count = 0
    result = increment(count)
    assert count == 0
    assert result == 1

    count = increment(count)
    assert count == 1


def test_list_augmented_assignment_mutates_but_addition_builds_a_list() -> None:
    turns = ["customer"]
    alias = turns

    turns += ["assistant"]
    assert turns is alias
    assert alias == ["customer", "assistant"]

    turns = turns + ["tool"]
    assert turns is not alias
    assert turns == ["customer", "assistant", "tool"]
    assert alias == ["customer", "assistant"]


def test_mutable_function_default_is_shared_across_calls() -> None:
    def unsafe_record(turn: str, turns: list[str] = []) -> list[str]:
        # Intentional bug: the default list is created when this def executes.
        turns.append(turn)
        return turns

    first_session = unsafe_record("session-1: hello")
    second_session = unsafe_record("session-2: refund")

    assert first_session is second_session
    assert first_session == ["session-1: hello", "session-2: refund"]
    assert unsafe_record.__defaults__ is not None
    assert unsafe_record.__defaults__[0] is first_session


def test_none_default_allocates_per_call_and_preserves_a_supplied_empty_list() -> None:
    def record(turn: str, turns: list[str] | None = None) -> list[str]:
        if turns is None:
            turns = []
        turns.append(turn)
        return turns

    first = record("session-1: hello")
    second = record("session-2: refund")
    assert first is not second
    assert first == ["session-1: hello"]
    assert second == ["session-2: refund"]

    supplied: list[str] = []
    assert record("customer: track order", supplied) is supplied
    assert supplied == ["customer: track order"]


def test_request_context_defaults_are_independent_per_request() -> None:
    first = RequestContext(message="Hello")
    second = RequestContext(message="Hello")

    assert first.auth is not second.auth
    assert first.auth.verified_order_ids is not second.auth.verified_order_ids
    assert first.metadata is not second.metadata
    assert first.memory_context is not second.memory_context

    first.auth.verified_order_ids.append("order-1")
    first.metadata["request_source"] = "widget"
    first.memory_context["pending_order_id"] = "order-1"

    assert second.auth.verified_order_ids == []
    assert second.metadata == {}
    assert second.memory_context == {}


def test_default_factory_does_not_copy_explicitly_supplied_memory() -> None:
    shared: Memory = {"conversation_turns": []}
    first = SupportRequest(
        message="Hello", channel="chat", tenant_id="zepto", customer_id="one",
        memory=shared,
    )
    second = SupportRequest(
        message="Refund", channel="chat", tenant_id="zepto", customer_id="two",
        memory=shared,
    )

    assert first.memory is second.memory is shared
    first.memory["conversation_turns"].append({"role": "user", "text": "Hello"})
    assert second.memory["conversation_turns"] == [{"role": "user", "text": "Hello"}]


@pytest.mark.parametrize("method", ["dict.copy", "copy.copy"])
def test_shallow_copy_replaces_outer_dict_but_shares_nested_objects(method: str) -> None:
    original: Memory = {"conversation_turns": [{"role": "user", "text": "Hello"}]}
    cloned = original.copy() if method == "dict.copy" else copy(original)

    assert cloned == original
    assert cloned is not original
    assert cloned["conversation_turns"] is original["conversation_turns"]
    assert cloned["conversation_turns"][0] is original["conversation_turns"][0]

    cloned["conversation_turns"][0]["text"] = "Changed through shared turn"
    assert original["conversation_turns"][0]["text"] == "Changed through shared turn"

    cloned["conversation_turns"] = []
    assert len(original["conversation_turns"]) == 1


def test_deep_copy_isolates_nested_conversation_mutation() -> None:
    original: Memory = {"conversation_turns": [{"role": "user", "text": "Hello"}]}
    cloned = deepcopy(original)

    assert cloned == original
    assert cloned is not original
    assert cloned["conversation_turns"] is not original["conversation_turns"]
    assert cloned["conversation_turns"][0] is not original["conversation_turns"][0]

    cloned["conversation_turns"][0]["text"] = "Changed only in clone"
    cloned["conversation_turns"].append({"role": "assistant", "text": "Hi"})
    assert original == {"conversation_turns": [{"role": "user", "text": "Hello"}]}


def test_deep_copy_preserves_aliases_within_one_copied_graph() -> None:
    turns: list[str] = ["customer: hello"]
    original = {"chat_history": turns, "audit_view": turns}

    cloned = deepcopy(original)

    assert cloned["chat_history"] is cloned["audit_view"]
    assert cloned["chat_history"] is not turns
    cloned["chat_history"].append("assistant: hi")
    assert cloned["audit_view"] == ["customer: hello", "assistant: hi"]
    assert turns == ["customer: hello"]


def test_deep_copy_handles_a_cycle() -> None:
    original: list[object] = []
    original.append(original)

    cloned = deepcopy(original)

    assert cloned is not original
    assert cloned[0] is cloned
    # Recursive value equality is not a suitable check for these cyclic lists.


def test_graph_seed_copies_the_verified_order_list() -> None:
    context = RequestContext(
        message="Track order", auth=AuthContext(verified_order_ids=["order-1"]),
    )

    seed = context.to_graph_seed()

    assert seed["verified_order_ids"] == context.auth.verified_order_ids
    assert seed["verified_order_ids"] is not context.auth.verified_order_ids
    seed["verified_order_ids"].append("order-2")
    assert context.auth.verified_order_ids == ["order-1"]


def test_graph_seed_memory_copy_is_shallow_and_shares_nested_turns() -> None:
    context = RequestContext(
        message="Track order",
        memory_context={"conversation_turns": [{"role": "user", "text": "Hello"}]},
    )

    seed = context.to_graph_seed()
    seeded_memory = seed["memory_context"]

    assert seeded_memory is not context.memory_context
    seeded_memory["pending_order_id"] = "order-1"
    assert "pending_order_id" not in context.memory_context

    assert seeded_memory["conversation_turns"] is context.memory_context["conversation_turns"]
    seeded_memory["conversation_turns"][0]["text"] = "Changed in graph"
    assert context.memory_context["conversation_turns"][0]["text"] == "Changed in graph"
