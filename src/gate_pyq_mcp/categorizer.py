"""
categorizer.py — Accurate question type classification and category tagging.

Responsibilities:
  1. Detect question type (MCQ / MSQ / NAT) with priority on source metadata,
     followed by conservative text heuristics.
  2. Assign category (tricky, frequent, standard) based purely on content analysis
     (NO index-modulo tricks).
  3. Format output record according to required schema.
"""

import re
from typing import Any

# ---------------------------------------------------------------------------
# 1. Question Type Detection (MCQ / MSQ / NAT)
# ---------------------------------------------------------------------------

_NAT_PHRASES = [
    "numerical answer type",
    "round off to",
    "decimal places",
    "up to 2 decimal",
    "up to two decimal",
    "answer is ____",
    "answer is _______",
    "the value is",
    r"is\s+_+",
    r"\b\d+\s*decimal",
    "nearest integer",
    "rounded to",
]

_MSQ_PHRASES = [
    "select all",
    "one or more than one",
    "which of the following statements are",
    "which of the following statement(s) is/are",
    "is/are true",
    "is/are correct",
    "are correct with respect to",
    "choose the correct statements",
    "msq",
]


def detect_question_type(
    question_text: str, options: dict[str, str], meta_type: str | None = None
) -> str | None:
    """
    Detect question format (MCQ, MSQ, or NAT).
    Trusts explicit source metadata tag first, then checks heuristics.
    """
    if meta_type and meta_type.upper() in {"MCQ", "MSQ", "NAT"}:
        return meta_type.upper()

    q_lower = question_text.lower()

    # 1. Check for NAT indicators
    for pat in _NAT_PHRASES:
        if re.search(pat, q_lower):
            return "NAT"

    # 2. Check for MSQ indicators
    for phrase in _MSQ_PHRASES:
        if phrase in q_lower:
            return "MSQ"

    # 3. If options exist, default to MCQ
    if options and len(options) >= 2:
        return "MCQ"

    return "MCQ"


# ---------------------------------------------------------------------------
# 2. Difficulty / Trait Tagging (Tricky, Frequent, Standard)
# ---------------------------------------------------------------------------

_TRICKY_KEYWORDS = [
    "not true",
    "not correct",
    "incorrect",
    "false statement",
    "which is false",
    "which are false",
    "minimum number of",
    "maximum number of",
    "worst case",
    "best case",
    "not possible",
    "impossible",
    "cannot",
    "exception",
    "deadlock",
    "starvation",
    "does not",
    "none of the above",
    "none of these",
]

_FREQUENT_KEYWORDS = [
    "consider the following",
    "which of the following",
    "what is the",
    "what will be the",
    "the number of",
    "how many",
    "find the",
    "calculate the",
    "given that",
    "the value of",
    "match the following",
]


def assign_category_tag(question_text: str) -> str:
    """Assign difficulty/trait tag based purely on question content."""
    q_lower = question_text.lower()

    if any(kw in q_lower for kw in _TRICKY_KEYWORDS):
        return "tricky"

    if any(kw in q_lower for kw in _FREQUENT_KEYWORDS):
        return "frequent"

    return "standard"


# ---------------------------------------------------------------------------
# 3. Record Enrichment & Schema Formatting
# ---------------------------------------------------------------------------


def categorize_question_record(
    raw_record: dict[str, Any],
    index: int,
    subject: str = "Operating Systems",
    topic: str = "Paging",
) -> dict[str, Any]:
    """
    Format question record according to output schema specification.
    """
    q_text = raw_record.get("question", "")
    options = raw_record.get("options", {})
    meta_type = raw_record.get("type")

    q_type = detect_question_type(q_text, options, meta_type)
    category = assign_category_tag(q_text)

    return {
        "id": index,
        "exam": raw_record.get("exam"),
        "source_type": raw_record.get("source_type", "unknown"),
        "subject": raw_record.get("subject", subject),
        "topic": raw_record.get("topic", topic),
        "year": raw_record.get("year"),
        "set": raw_record.get("set"),
        "marks": raw_record.get("marks"),
        "question": q_text,
        "type": q_type,
        "category": category,
        "options": options,
        "correct_answer": raw_record.get("correct_answer"),
        "explanation": raw_record.get("explanation"),
        "source_url": raw_record.get("source_url", ""),
    }
