"""Explainable AI chat assistant for IT help questions.

Copyright (c) 2026 Faris Ali Javed. MIT licence — see LICENSE.

Rule-based and transparent (no external model, no invented answers):
it reuses the ticket classifier + knowledge base, shows its evidence,
routes low-confidence/security issues to a human, and refuses unsafe
requests (passwords, bypassing security controls).
"""
from __future__ import annotations

import re

from .classifier import classify_ticket

_UNSAFE = [
    r"\b(share|tell|give|send) (me )?(your|the|a) password\b",
    r"\bbypass\b.*\b(mfa|2fa|security|login|password|firewall)\b",
    r"\b(hack|break into|steal)\b.*\b(account|password|email|system)\b",
    r"\bdisable\b.*\b(antivirus|firewall|security)\b",
]
_GREETING = re.compile(r"^\s*(hi|hello|hey|good (morning|afternoon|evening))\b", re.I)
_HELP = re.compile(r"\b(what can you do|help me|how does this work|options)\b", re.I)


def answer(message: str) -> dict:
    text = " ".join(message.split())
    if len(text) < 2:
        return _reply("Please describe your IT issue, e.g. “Outlook will not open”.",
                      None, route_to_human=False)
    for pattern in _UNSAFE:
        if re.search(pattern, text, re.I):
            return _reply(
                "I can't help with that — never share passwords or bypass security "
                "controls. If you think an account is compromised, I can create a "
                "security ticket for a human analyst instead.",
                None, route_to_human=True, refused=True)
    if _GREETING.match(text) and len(text) < 40:
        return _reply(
            "Hello! Describe your IT issue and I will classify it, suggest a safe "
            "first-line solution, and can create a ticket for you.",
            None, route_to_human=False)
    if _HELP.search(text) and len(text) < 60:
        return _reply(
            "I can: answer IT help questions, classify and prioritise an issue, "
            "suggest a first-line fix with evidence, and create a tracked ticket "
            "that emails/texts you updates. Security or low-confidence issues go "
            "to a human analyst.",
            None, route_to_human=False)

    result = classify_ticket(text).to_dict()
    evidence = result["matched_keywords"] + result["priority_reasons"]
    if result["route_to_human"]:
        reply = (f"This looks like a {result['category']} issue "
                 f"({result['priority']} priority) and should be handled by a human "
                 f"analyst. Suggested safe step: {result['suggested_resolution']}")
    else:
        reply = (f"This looks like a {result['category']} issue "
                 f"({result['priority']} priority, "
                 f"{round(result['confidence'] * 100)}% confidence). "
                 f"Try this first: {result['suggested_resolution']} "
                 "If that does not fix it, create a ticket and an analyst will follow up.")
    return _reply(reply, result, route_to_human=result["route_to_human"],
                  evidence=evidence)


def _reply(reply: str, classification: dict | None, route_to_human: bool,
           evidence: list | None = None, refused: bool = False) -> dict:
    return {
        "reply": reply,
        "classification": classification,
        "suggested_solution": classification["suggested_resolution"] if classification else None,
        "evidence": evidence or [],
        "route_to_human": route_to_human,
        "refused": refused,
        "explainable": True,
    }
