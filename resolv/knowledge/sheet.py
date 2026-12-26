"""The policy sheet: the same questions for every brand, whatever their policies looked like."""
from __future__ import annotations

from typing import Dict, List, NamedTuple


class Rule(NamedTuple):
    key: str
    question: str
    must: bool  # asked for on the review page when it isn't found
    example: str


TOPICS: Dict[str, str] = {
    "returns": "Returns", "refunds": "Refunds", "damaged": "Damaged or wrong item", "exchange": "Exchange",
    "cancellation": "Cancellation", "shipping": "Shipping", "contact": "Contact",
}

RULES: List[Rule] = [
    Rule("returns.window", "How many days does a customer have to return an item?", True, "7 days from delivery"),
    Rule("returns.condition", "What condition must a returned item be in?", False, "Unused, with tags and box"),
    Rule("returns.excluded", "Which items can't be returned?", False, "Sale items and innerwear"),
    Rule("returns.cost", "Who pays for return shipping?", False, "Free pickup"),
    Rule("returns.how", "How does a customer start a return?", False, "Email us with the order number"),
    Rule("refunds.time", "How long does a refund take?", True, "5 to 7 working days after we get the item"),
    Rule("refunds.method", "How is the refund paid?", False, "To the original payment method"),
    Rule("damaged.window", "How soon must a customer report a damaged or wrong item?", True, "Within 48 hours of delivery"),
    Rule("damaged.proof", "What must a customer send for a damaged or wrong item?", False, "Photos or an unboxing video"),
    Rule("exchange.allowed", "Can a customer exchange an item, and within how many days?", True, "Yes, size exchanges within 7 days"),
    Rule("cancellation.window", "Until when can an order be cancelled?", True, "Any time before it ships"),
    Rule("shipping.time", "How long does delivery take?", True, "3 to 7 working days"),
    Rule("shipping.cost", "How much does shipping cost?", False, "Free above ₹999, otherwise ₹79"),
    Rule("shipping.areas", "Where do you deliver?", False, "All over India"),
    Rule("contact.email", "What is the support email?", True, "care@mybrand.com"),
    Rule("contact.phone", "What is the support phone or WhatsApp number?", False, "+91 98765 43210"),
    Rule("contact.hours", "What are the support hours?", False, "Mon to Sat, 10:00 to 19:00"),
]
BY_KEY: Dict[str, Rule] = {rule.key: rule for rule in RULES}


def topic_of(key: str) -> str:
    return key.split(".", 1)[0]


def topic_body(answers: Dict[str, str], topic: str, extra: str = "") -> str:
    """The text the bot reads for one topic: question and answer, one per line."""
    lines = [f"{rule.question} {' '.join(answers[rule.key].split())}" for rule in RULES
             if topic_of(rule.key) == topic and (answers.get(rule.key) or "").strip()]
    return "\n".join(lines + ([extra.strip()] if extra.strip() and lines else []))


def read_body(body: str) -> tuple[Dict[str, str], str]:
    """The reverse of topic_body: (answers, lines the owner added)."""
    answers: Dict[str, str] = {}
    extra: List[str] = []
    for line in (body or "").splitlines():
        rule = next((r for r in RULES if line.startswith(r.question)), None)
        if rule is None:
            extra.append(line)
        elif line[len(rule.question):].strip():
            answers[rule.key] = line[len(rule.question):].strip()
    return answers, "\n".join(extra).strip()
