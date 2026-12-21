# Python's object model, demonstrated in Resolv

The governing rule: **names bind to objects; assignment does not copy objects**.
Function calls bind parameter names to supplied objects. Containers hold references
to objects. Most confusing behavior follows from these three facts.

This lesson uses the current `D:\D2C` workspace as Resolv. The application examples
exercise existing code in `runtime/context.py` and `runtime/models.py`; they do not
change runtime behavior.

## 1. Names and objects

An object has an identity, a type, and a value. Names are bindings in namespaces,
such as a function's locals or a module's globals. A name is not a box containing
its own independent copy of a value. Lists and dictionaries are objects too.

```python
turns = ["customer"]
alias = turns
alias.append("assistant")
assert turns == ["customer", "assistant"]

alias = []
assert turns == ["customer", "assistant"]
```

After `alias = turns`, both names reach one list:

```text
turns ----+
          +--> list ["customer"]
alias ----+
```

`append` changes that object. `alias = []` creates a new list and rebinds only
`alias`. Likewise, `state["turns"] = []` changes a dictionary entry;
`state["turns"].append(...)` mutates the list reached through that entry.
Deleting a name removes a binding; it does not guarantee immediate object
destruction if other references remain. CPython's reference counting and cyclic
garbage collector are implementation details, not a reason to depend on cleanup
timing. Use context managers for resources.

Test: `test_assignment_aliases_an_object_but_rebinding_changes_one_name`.

## 2. Identity and equality

| Expression | Meaning | Application |
| --- | --- | --- |
| `a is b` | Both references designate the same object | Detect shared state; compare a sentinel with `is None` |
| `a == b` | Equality defined by the types' comparison methods | Compare request fields, order IDs, text, and values |
| `id(a)` | Identity represented as an integer | Debug aliasing among objects alive at the same time |

`is` cannot be customized. `==` uses the rich comparison protocol, including
`__eq__`; its behavior depends on the type. It need not mean equal fields, and
custom implementations can even return non-boolean results. A plain user-defined
class starts with identity-based equality; dataclasses normally generate equality
from their comparable fields for instances of the same class.

Two separately constructed `RequestContext(message="Hello")` instances compare
equal initially but have different identities. Changing one need not change the
other. Conversely, a floating-point NaN can compare unequal to itself: identity
and equality answer different questions.

Use `order_id == expected_id`, never `order_id is expected_id`. Integer caching
and string interning can make incorrect identity comparisons appear to work.
Do not test their implementation-dependent boundaries. An object's identity is
stable during its lifetime, but an `id` can be reused after destruction. It is
not a persistent request identifier or portable memory address.

Test: `test_equal_requests_can_have_distinct_identities`.

## 3. Mutability belongs to objects

Lists, dictionaries, and sets are mutable. Integers, strings, and tuples are
immutable. A name can be rebound regardless of whether its current object is
mutable. An immutable tuple fixes its element references; it does not freeze
the objects those references reach. A tuple containing a list still permits
that list's mutation, and cannot be hashed just because it is a tuple.

`x += y` attempts in-place addition and falls back to ordinary addition when
needed, then assigns the result to its target. For a built-in list, `+=` mutates
the existing list. For an integer or string, it produces an updated value and
rebinds the name. User-defined types control their own behavior. Do not infer
aliasing effects from the operator's spelling alone.

Tests: `test_immutable_tuple_can_refer_to_a_mutable_list` and
`test_list_augmented_assignment_mutates_but_addition_builds_a_list`.

## 4. Argument passing: sharing an object, binding a local name

Python uses **call by sharing**, also called passing by assignment. Calling
`record(turns)` evaluates the argument and binds the function's parameter to the
same object. There is no automatic copy, and the function does not receive the
caller's variable slot.

```python
def record(turns: list[str]) -> None:
    turns.append("assistant")  # Changes the shared list.
    turns = []                 # Rebinds only this function's local name.
```

This rule is identical for mutable and immutable objects. Mutation is possible
only if the object's type supports it. To update a caller's integer count,
return the updated count and assign it at the call site. Returning a list does
not copy it either.

In Resolv, accepting a conversation-memory dictionary means accepting a reference
to potentially shared state. Type annotations document its shape; they do not
copy it, freeze it, or create exclusive ownership. Specify whether a boundary
borrows, mutates, or copies its input.

Tests: `test_function_mutation_is_visible_but_parameter_rebinding_is_local` and
`test_immutable_argument_update_requires_using_the_return_value`.

## 5. Mutable defaults: lifetime of a function versus lifetime of a call

Default expressions are evaluated when the `def` statement executes, not each
time the function is called. That often happens during module import. Thus
`def record(turn, turns=[])` retains one list on the function, reachable through
`record.__defaults__`. Every call omitting `turns` uses that list. In a support
service, one session's messages could appear in another session.

```python
def record(turn: str, turns: list[str] | None = None) -> list[str]:
    if turns is None:
        turns = []
    turns.append(turn)
    return turns
```

Use `is None`, rather than `turns = turns or []`: an explicitly supplied empty
list is falsey but may be the exact object the caller expects you to update.
If `None` is itself a meaningful supplied value, use a dedicated `object()`
sentinel. The lifetime rule applies to defaults containing mutable children too,
and to expressions such as timestamps that should be recomputed per call.

Resolv's `RequestContext` already uses `field(default_factory=dict)` for memory
and metadata and `field(default_factory=AuthContext)` for auth. The dataclass
calls those factories when an instance omits the field. `AuthContext` separately
allocates its order list in `__post_init__` when the field is `None`.

Factories do not copy explicitly supplied objects. `SupportRequest(memory=shared)`
stores `shared` directly, so two requests given that dictionary share it. This
is existing behavior, not evidence that the application currently leaks data.

Tests: the mutable-default, `None`-default, request-default-isolation, and
explicitly-supplied-memory tests in the lesson module.

## 6. Shallow and deep copy: copying an object graph

| Operation | New outer container? | Nested mutable objects shared with original? |
| --- | --- | --- |
| `alias = state` | No | Yes |
| `state.copy()` / `copy.copy(state)` for a dict | Yes | Yes |
| `copy.deepcopy(state)` for ordinary nested dicts/lists | Yes | No |

These guarantees describe the built-in containers in the tests. Custom classes
can implement `__copy__` and `__deepcopy__` with different behavior. Immutable
objects can be reused during copying; deep copy does not promise a new identity
for every object.

```python
state = {"turns": [{"text": "Hello"}]}
branch = state.copy()
branch["turns"][0]["text"] = "Changed"  # Also changes state.
branch["turns"] = []                    # Only changes branch's entry.
```

Shallow copying duplicates one container and retains its outgoing references.
Deep copying recursively copies supported objects, using a memo mapping from
original objects to their copies. That memo handles cycles and preserves aliases
within one copy operation: if two original keys reference one list, both copied
keys reference one new list. Two separate `deepcopy` calls normally have separate
memos. Deep copy isolates the copied graph from the original; it does not split
every internal alias into separate objects.

In current Resolv code, `RequestContext.to_graph_seed()` creates a new outer seed,
copies `verified_order_ids` with `list(...)`, and copies `memory_context` with
`dict(...)`. Adding an order ID to the seeded list leaves the context list
unchanged. Adding a top-level memory key also leaves context memory unchanged.
But changing a turn inside a nested memory list changes the context's turn too.
The tests deliberately verify that current shallow-copy boundary.

For independent speculative agent branches, choose an explicit copy boundary:
copy each mutable level you intend to edit, or deep-copy a small data-only
payload when full isolation is needed. Copying only the list of turns still
shares each turn dictionary. For this simple flat-turn shape, a targeted copy
could be:

```python
branch = {**state, "turns": [dict(turn) for turn in state["turns"]]}
```

That still shares nested values inside each turn dictionary. It is a proposal
for a known schema, not a change made to Resolv. Copying is not synchronization:
another task can mutate shared input while a copy is being constructed. Establish
ownership or appropriate synchronization when consistent snapshots are required.

For ordinary payloads, shallow copying costs roughly the number of entries in
the outer container; deep copying costs roughly the reachable data traversed,
with extra allocations and memo storage. Measure with realistic history sizes.
Do not deep-copy an entire runtime containing database sessions, locks, clients,
or tool handles; copying may fail or violate their intended ownership. A Python
deep copy is also not durable persistence or a serialized workflow checkpoint.

Tests: the shallow-copy, deep-copy isolation, alias, cycle, and graph-seed tests.

## Run and read the demonstrations

From PowerShell in `D:\D2C`, using the existing environment:

```powershell
uv run --no-sync pytest tests/learning/test_python_object_model.py -v
```

The lesson uses pytest and existing runtime classes, with no new dependencies.
The parent `tests/conftest.py` supplies the project's temporary database settings
and model-call guards; the tests do not invoke models, tools, or network APIs.
The unsafe function is defined inside its test, making the intentional shared
default deterministic across repeated runs in one process.

Passing these tests demonstrates Python semantics and the specific runtime
boundaries described above. It does not establish isolation throughout every
Resolv graph node or concurrent workflow. No production implementation is
changed by this lesson.
