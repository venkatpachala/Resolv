"""Turn everything found into one line per question: found, missing, or two pages disagree."""
from __future__ import annotations

import re
from typing import Dict, List

from resolv.knowledge.extract import norm, numbers
from resolv.knowledge.sheet import RULES, topic_of

_NO = re.compile(r"^(no\b|not |we (do not|don't)|exchanges? (are|is) not)", re.I)


def _same(key: str, a: str, b: str) -> bool:
    if key == "contact.email" or key == "contact.phone":
        return re.sub(r"[\s()+-]", "", a.lower()) == re.sub(r"[\s()+-]", "", b.lower())
    if norm(a) == norm(b):
        return True
    if key == "exchange.allowed" and bool(_NO.match(a)) != bool(_NO.match(b)):
        return False
    first, second = numbers(a), numbers(b)
    return not first or not second or first <= second or second <= first


def sheet(found: List[Dict[str, str]], known: Dict[str, str] | None = None,
          brand: Dict[str, str] | None = None) -> List[dict]:
    """``known`` is what the bot uses today, ``brand`` the owner's brand details. Each line is
    {key, topic, question, must, example, state, value, options: [{value, quote, source}]}."""
    lines = []
    for rule in RULES:
        options: List[Dict[str, str]] = []
        for source, values in (("Brand details", brand or {}), ("What the bot uses now", known or {})):
            if values.get(rule.key):
                options.append({"value": values[rule.key], "quote": "", "source": source})
        # The owner typed their contact details in Settings, so a page can't argue with those.
        if not (options and options[0]["source"] == "Brand details"):
            options += [{k: item[k] for k in ("value", "quote", "source")} for item in found if item["key"] == rule.key]
        distinct: List[Dict[str, str]] = []
        for option in options:
            twin = next((d for d in distinct if _same(rule.key, d["value"], option["value"])), None)
            if twin is None:
                distinct.append(dict(option))
            elif not twin["quote"] and option["quote"]:
                twin.update(quote=option["quote"], source=option["source"])
            elif option["quote"] and option["quote"] != twin["quote"]:
                twin.setdefault("also", []).append(option["quote"])  # the same rule said on another page
        state = "missing" if not distinct else "found" if len(distinct) == 1 else "conflict"
        lines.append({"key": rule.key, "topic": topic_of(rule.key), "question": rule.question, "must": rule.must,
                      "example": rule.example, "state": state, "options": distinct,
                      "value": distinct[0]["value"] if state == "found" else ""})
    return lines


def coverage(answers: Dict[str, str]) -> Dict[str, bool]:
    """Topic -> every must-have question answered."""
    result: Dict[str, bool] = {}
    for rule in RULES:
        if rule.must:
            topic = topic_of(rule.key)
            result[topic] = result.get(topic, True) and bool((answers.get(rule.key) or "").strip())
    return result
