"""Explainable, rule-based IT ticket classifier.

Design principle: human oversight. Every result explains its evidence
(matched keywords and priority reasons) and low-confidence or security
tickets are routed to a human analyst.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .knowledge import KNOWLEDGE_BASE

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Password / Account": [
        "password", "locked out", "lockout", "cannot log in", "can't log in",
        "sign in", "login", "mfa", "authenticator", "reset my",
    ],
    "Microsoft 365": [
        "outlook", "teams", "onedrive", "sharepoint", "microsoft 365",
        "office 365", "excel", "word document", "powerpoint", "mailbox",
    ],
    "Network": [
        "wi-fi", "wifi", "network", "internet", "vpn", "ethernet",
        "no connection", "connection drops", "slow connection",
    ],
    "Hardware": [
        "laptop", "monitor", "keyboard", "mouse", "printer", "screen",
        "battery", "charger", "headset", "docking station", "broken",
    ],
    "Software": [
        "install", "application crashes", "app crashes", "error message",
        "software", "update failed", "won't open", "not opening",
    ],
    "Security": [
        "phishing", "suspicious email", "malware", "virus", "ransomware",
        "hacked", "security breach", "suspicious link", "spam email",
    ],
    "Access Request": [
        "access to", "permission", "shared drive", "shared folder",
        "need access", "grant access", "new starter", "onboarding",
    ],
}

# Priority signals: (phrase, weight). Higher total = higher priority.
PRIORITY_SIGNALS: list[tuple[str, int]] = [
    ("security breach", 4), ("ransomware", 4), ("malware", 3),
    ("phishing", 3), ("whole office", 3), ("nobody can work", 3),
    ("everyone", 2), ("all users", 3), ("cannot work", 2),
    ("can't work", 2), ("urgent", 2), ("asap", 2), ("down", 2),
    ("office", 1), ("deadline", 1), ("meeting", 1), ("slow", 1),
]


@dataclass
class TicketResult:
    category: str
    priority: str
    confidence: float
    matched_keywords: list[str]
    priority_reasons: list[str]
    suggested_resolution: str
    route_to_human: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _find_keywords(text: str, keywords: list[str]) -> list[str]:
    return [kw for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", text)]


def classify_ticket(text: str) -> TicketResult:
    """Classify one ticket description and explain the result."""
    cleaned = " ".join(text.lower().split())
    if not cleaned:
        raise ValueError("Ticket text must not be empty.")

    scores: dict[str, list[str]] = {
        category: _find_keywords(cleaned, keywords)
        for category, keywords in CATEGORY_KEYWORDS.items()
    }
    best_category = max(scores, key=lambda c: len(scores[c]))
    matched = scores[best_category]

    if not matched:
        category, confidence = "Other", 0.30
    else:
        category = best_category
        # More matched keywords = higher confidence, capped at 0.95.
        confidence = min(0.55 + 0.15 * len(matched), 0.95)

    priority_score = 0
    reasons: list[str] = []
    for phrase, weight in PRIORITY_SIGNALS:
        if phrase in cleaned:
            priority_score += weight
            reasons.append(phrase)

    if priority_score >= 5:
        priority = "Critical"
    elif priority_score >= 3:
        priority = "High"
    elif priority_score >= 1:
        priority = "Medium"
    else:
        priority = "Low"

    route_to_human = confidence < 0.45 or category == "Security"

    return TicketResult(
        category=category,
        priority=priority,
        confidence=round(confidence, 2),
        matched_keywords=matched,
        priority_reasons=reasons,
        suggested_resolution=KNOWLEDGE_BASE[category],
        route_to_human=route_to_human,
    )
