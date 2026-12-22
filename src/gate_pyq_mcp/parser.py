"""
parser.py â€” Structured question-block parser for GATE PYQs.

Responsibilities:
  1. Extract questions from Next.js embedded JSON (__NEXT_DATA__) when available,
     yielding clean questions, options, answers, and explanations.
  2. Fallback to DOM-based question-block extraction respecting question boundaries
     (e.g., Question 1 ... Question 2 ...) rather than indiscriminate child-element search.
  3. Strict filtering of navigation/filler text (e.g. 'Ace BasicsOperating System...').
  4. Multi-format option extraction (separated cleanly from question body).
  5. Decoupled metadata extraction: year (optional!), marks, set, and question type.
  6. Normalized deduplication merging the richest available records.
"""

import html
import json
import os
import re
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# 1. LaTeX & Text Cleaning Utilities
# ---------------------------------------------------------------------------


def normalize_soup_math(soup: BeautifulSoup) -> None:
    """Convert HTML math elements (<sup>, <sub>) to standard LaTeX notation."""
    for sup in soup.find_all("sup"):
        text = sup.get_text().strip()
        sup.replace_with(f"^{{{text}}}")
    for sub in soup.find_all("sub"):
        text = sub.get_text().strip()
        sub.replace_with(f"_{{{text}}}")


def clean_html_text(raw_html_or_text: str) -> str:
    """Strip HTML tags, collapse whitespace, and unescape entities."""
    if not raw_html_or_text:
        return ""
    # If string contains HTML tags, parse them
    if "<" in raw_html_or_text and ">" in raw_html_or_text:
        soup = BeautifulSoup(raw_html_or_text, "html.parser")
        normalize_soup_math(soup)
        text = soup.get_text()
    else:
        text = raw_html_or_text

    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_for_dedup(text: str) -> str:
    """Normalize question text to an alphanumeric key for deduplication."""
    cleaned = re.sub(r"[^a-z0-9]+", "", text.lower())
    return cleaned[:140]


# ---------------------------------------------------------------------------
# 2. Metadata Extraction (Year, Marks, Set, Type)
# ---------------------------------------------------------------------------

_YEAR_PATTERNS = [
    re.compile(
        r"\bGATE[\s\-]*(?:CS|CSE|IT|EC|EE|ME|CE|IN)?[\s\-_]*((?:19|20)\d{2})\b",
        re.IGNORECASE,
    ),
]

_MARKS_PATTERNS = [
    re.compile(r"\[?\s*(\d+)\s*[-|]?\s*[Mm]arks?\s*\]?", re.IGNORECASE),
    re.compile(r"\(\s*\|\s*(\d+)\s*[-|]?\s*[Mm]arks?\s*\)", re.IGNORECASE),
    re.compile(r"\b(\d+)\s*[-|]\s*[Mm]ark\b", re.IGNORECASE),
]

_SET_PATTERN = re.compile(r"\b[Ss]et[\s\-:]*(\d+)\b", re.IGNORECASE)

_TYPE_PATTERN = re.compile(r"\b(MCQ|MSQ|NAT)\b", re.IGNORECASE)


def extract_metadata(text: str) -> dict[str, Any]:
    """
    Extract structured metadata (year, marks, set, type) and strip metadata
    tags from the question string. Year is completely OPTIONAL.
    """
    cleaned = text
    year_val: int | None = None
    marks_val: int | None = None
    set_val: int | None = None
    type_val: str | None = None

    # 1. Year
    for yp in _YEAR_PATTERNS:
        ym = yp.search(cleaned)
        if ym:
            try:
                candidate = int(ym.group(1))
                # Validate reasonable GATE year range (1987 to 2026)
                if 1987 <= candidate <= 2026:
                    year_val = candidate
                    break
            except ValueError:
                pass

    # 2. Marks
    for mp in _MARKS_PATTERNS:
        mm = mp.search(cleaned)
        if mm:
            try:
                marks_val = int(mm.group(1))
                break
            except ValueError:
                pass

    # 3. Set
    sm = _SET_PATTERN.search(cleaned)
    if sm:
        try:
            set_val = int(sm.group(1))
        except ValueError:
            pass

    # 4. Type
    tm = _TYPE_PATTERN.search(cleaned)
    if tm:
        type_val = tm.group(1).upper()

    # 5. Clean metadata tokens from question text
    # Remove leading question number e.g. "Question 1", "Question 5:", "Q.1", "Q1."
    cleaned = re.sub(
        r"^(?:Question|Q)\s*\.?\s*\d+\s*[:.\-]?\s*", "", cleaned, flags=re.IGNORECASE
    )

    # Remove trailing/embedded tags like "GATE CSE 2021", ",SET1 - [1Marks] (MSQ)", "(| 1-mark)", "Set 2 - 2Marks (MCQ)"
    meta_strip_patterns = [
        r",?\s*Set\s*[-:]?\s*\d+\s*[-|,]?\s*\[?\s*\d+\s*[Mm]arks?\]?\s*\(?(?:MCQ|MSQ|NAT)?\)?",
        r",?\s*SET\s*\d+\s*[-|,]?\s*\[?\s*\d+\s*[Mm]arks?\]?\s*\(?(?:MCQ|MSQ|NAT)?\)?",
        r"\(\s*\|\s*\d+\s*[-|]?\s*[Mm]arks?\s*\)",
        r"\[?\s*\d+\s*[Mm]arks?\s*\]?",
        r"\(?(?:MCQ|MSQ|NAT)\)?",
        r"GATE[\s\-]*(?:CS|CSE|IT|EC|EE)?[\s\-_]*(?:19|20)\d{2}",
        r"\bSubmit\b",
    ]
    for msp in meta_strip_patterns:
        cleaned = re.sub(msp, "", cleaned, flags=re.IGNORECASE)

    # Strip remaining boundary delimiters
    cleaned = re.sub(r"^[\s,.\-|:]+", "", cleaned)
    cleaned = re.sub(r"[\s,.\-|:]+$", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()

    return {
        "year": year_val,
        "marks": marks_val,
        "set": set_val,
        "type": type_val,
        "clean_question": cleaned,
    }


def classify_page_provenance(soup: BeautifulSoup, source_url: str = "") -> dict[str, Any]:
    """
    Classify source provenance using explicit page metadata.

    Only a structured GATE paper-question title can establish
    official PYQ provenance. Generic GATE quiz pages cannot.
    """
    title_tag = soup.title
    title = title_tag.get_text(" ", strip=True) if title_tag else ""

    description_tag = soup.find("meta", attrs={"name": "description"})
    description = description_tag.get("content", "") if description_tag else ""

    og_title_tag = soup.find("meta", property="og:title")
    og_title = og_title_tag.get("content", "") if og_title_tag else ""

    # Prefer the structured page title; use OG title if title is unavailable.
    page_title = title or og_title

    official_pattern = re.compile(
        r"^GATE\s*\|\s*(?:CS|CSE|IT|EC|EE|ME|CE|IN)"
        r"\s*\|\s*((?:19|20)\d{2})\s*\|.+"
        r"\|\s*Question\s+\d+\s*$",
        re.IGNORECASE,
    )

    match = official_pattern.match(page_title)

    if match:
        hostname = (urlparse(source_url).hostname or "").lower().rstrip(".")

        trusted_domains = {
            domain.strip().lower().lstrip(".").rstrip(".")
            for domain in os.getenv("GATE_OFFICIAL_DOMAINS", "").split(",")
            if domain.strip()
        }

        is_trusted_domain = any(
            hostname == domain or hostname.endswith("." + domain)
            for domain in trusted_domains
        )

        if is_trusted_domain:
            return {
                "exam": "GATE",
                "source_type": "official_pyq",
                "year": int(match.group(1)),
            }

        return {
            "exam": None,
            "source_type": "unverified_gate_source",
            "year": None,
        }

    text = f"{page_title} {description} {og_title}".lower()

    if "gate" in text and any(
        word in text for word in ("practice", "mock test", "practice questions")
    ):
        return {
            "exam": None,
            "source_type": "gate_practice",
            "year": None,
        }

    if page_title or description:
        return {
            "exam": None,
            "source_type": "general_practice",
            "year": None,
        }

    return {
        "exam": None,
        "source_type": "unknown",
        "year": None,
    }


# ---------------------------------------------------------------------------
# 3. Robust Option Extraction
# ---------------------------------------------------------------------------


def extract_options_from_text(text: str) -> tuple[dict[str, str], str]:
    """
    Extract multiple choice options from text using various patterns.
    Returns:
        (options_dict, question_text_without_options)
    """
    options: dict[str, str] = {}
    clean_q = text

    # Pattern A: Standard delimited options e.g. (A) ... (B) ... (C) ... (D) ...
    # or A. ... B. ... C. ... D. ...
    delimited_pat = re.compile(
        r"(?:\A|\s)(?:\(?([A-Da-d])\)?[\.\)]\s+)(.+?)(?=(?:\s\(?[A-Da-d]\)?[\.\)]\s+)|$)",
        re.DOTALL,
    )
    matches = list(delimited_pat.finditer(text))
    if len(matches) >= 3:
        first_match_start = matches[0].start()
        clean_q = text[:first_match_start].strip()
        for m in matches:
            label = m.group(1).upper()
            content = clean_html_text(m.group(2))
            if content:
                options[label] = content
        if len(options) >= 3:
            return options, clean_q

    # Pattern B: Concatenated inline button format from modern quizzes
    # e.g. "A1 levelsB2 levelsC3 levelsD4 levels" or "A4 KBB8 KBC16 KBD32 KB"
    inline_pat = re.compile(
        r"A(?P<A>.+?)B(?P<B>.+?)C(?P<C>.+?)D(?P<D>.+?)$",
        re.DOTALL,
    )
    # Search near the end of text
    match_inline = inline_pat.search(text)
    if match_inline:
        opt_a = clean_html_text(match_inline.group("A"))
        opt_b = clean_html_text(match_inline.group("B"))
        opt_c = clean_html_text(match_inline.group("C"))
        opt_d = clean_html_text(match_inline.group("D"))

        # Verify options are reasonably short (under 120 chars each) to avoid false positives
        if all(len(o) < 120 and len(o) > 0 for o in [opt_a, opt_b, opt_c, opt_d]):
            clean_q = text[: match_inline.start()].strip()
            options = {
                "A": opt_a,
                "B": opt_b,
                "C": opt_c,
                "D": opt_d,
            }
            return options, clean_q

    return options, clean_q


# ---------------------------------------------------------------------------
# 4. Strict Validation (Filter Out Junk / Navigation)
# ---------------------------------------------------------------------------

_JUNK_TOKENS = [
    "ace basics",
    "typeskernelsystem",
    "boot processprocess",
    "secondary memorydisk scheduling",
    "placement 360",
    "table of contents",
    "related articles",
    "recommended articles",
    "bookmark this page",
    "preparation strategy",
    "how to prepare for gate",
    "gate syllabus",
    "last updated :",
    "difficulty leveleasy",
]


def is_valid_question(text: str) -> bool:
    """
    Validate that text constitutes an authentic technical question.
    Year is NOT required.
    """
    if len(text) < 30:
        return False

    lower = text.lower()

    # Reject navigation / article summaries
    for jt in _JUNK_TOKENS:
        if jt in lower:
            return False

    # Check for technical problem characteristics
    has_signals = (
        "?" in text
        or re.search(r"is\s+_+", lower)
        or any(
            w in lower
            for w in [
                "consider",
                "suppose",
                "calculate",
                "determine",
                "find the",
                "what is",
                "which of",
                "how many",
                "assume",
                "given that",
                "let ",
                "evaluate",
                "maximum number",
                "minimum number",
            ]
        )
        or any(
            kw in lower
            for kw in [
                "page",
                "paging",
                "frame",
                "virtual address",
                "cache",
                "memory",
                "process",
                "segment",
                "tlb",
                "fault",
            ]
        )
    )

    return has_signals


# ---------------------------------------------------------------------------
# 5. Parser Strategy A: Embedded JSON (__NEXT_DATA__)
# ---------------------------------------------------------------------------


def parse_next_data_questions(
    soup: BeautifulSoup, source_url: str, topic: str, subject: str
) -> list[dict[str, Any]]:
    """Extract structured questions directly from Next.js __NEXT_DATA__."""
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        return []

    try:
        data = json.loads(script.string)
    except Exception:  # noqa: BLE001
        return []

    page_props = data.get("props", {}).get("pageProps", {})
    raw_items: list[dict[str, Any]] = []

    # 1. Multi-question quiz data
    quiz_data = page_props.get("quizData", {})
    if isinstance(quiz_data, dict) and "results" in quiz_data:
        raw_items.extend(quiz_data.get("results", []))

    # 2. Single-question page detail
    single_q = page_props.get("questionSingleQuestionDetail", {})
    if isinstance(single_q, dict) and single_q.get("question"):
        raw_items.append(single_q)

    extracted: list[dict[str, Any]] = []

    for item in raw_items:
        raw_q_html = item.get("question", "")
        if not raw_q_html:
            continue

        raw_q_text = clean_html_text(raw_q_html)
        if not is_valid_question(raw_q_text):
            continue

        # Extract options
        options: dict[str, str] = {}
        correct_ans_letters: list[str] = []
        answers_list = item.get("answers", [])
        if isinstance(answers_list, list) and len(answers_list) > 0:
            # Sort answers by sort_order
            sorted_answers = sorted(answers_list, key=lambda a: a.get("sort_order", 0))
            letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            for i, ans in enumerate(sorted_answers):
                if i < len(letters):
                    lbl = letters[i]
                    ans_text = clean_html_text(ans.get("answer", ""))
                    if ans_text:
                        options[lbl] = ans_text
                    if ans.get("correct") is True:
                        correct_ans_letters.append(lbl)

        # If options weren't in answers_list, try text fallback
        clean_q = raw_q_text
        if not options:
            options, clean_q = extract_options_from_text(raw_q_text)

        # Extract metadata and clean question
        meta = extract_metadata(clean_q)

        # Explanation
        raw_expl = item.get("explanation", "")
        expl_text = clean_html_text(raw_expl) if raw_expl else None
        if expl_text and len(expl_text) < 10:
            expl_text = None

        extracted.append(
            {
                "exam": None,
                "source_type": "unknown",
                "subject": subject,
                "topic": topic,
                "year": meta["year"],
                "marks": meta["marks"],
                "set": meta["set"],
                "type": meta["type"],
                "question": meta["clean_question"],
                "options": options,
                "correct_answer": ",".join(correct_ans_letters)
                if correct_ans_letters
                else None,
                "explanation": expl_text,
                "source_url": source_url,
            }
        )

    return extracted


# ---------------------------------------------------------------------------
# 6. Parser Strategy B: DOM Question-Block Extraction (Boundary Preserving)
# ---------------------------------------------------------------------------


def parse_dom_question_blocks(
    soup: BeautifulSoup, source_url: str, topic: str, subject: str
) -> list[dict[str, Any]]:
    """
    Extract questions using discrete question boundaries (Question 1 ... Question 2 ...)
    avoiding child element fragmentation.
    """
    normalize_soup_math(soup)
    extracted: list[dict[str, Any]] = []

    # Strategy B1: Containers with explicit question card classes
    cards = soup.find_all(
        ["div", "article", "section"],
        class_=re.compile(
            r"quiz-question|question-card|qa-q-view|problem-statement|question-wrapper",
            re.IGNORECASE,
        ),
    )

    if not cards:
        # Fallback to main content container
        main = soup.find(
            ["article", "main", "div"],
            class_=re.compile(r"entry-content|article-body|qa-main"),
        )
        cards = [main] if main else [soup.body or soup]

    for card in cards:
        # Collect top-level paragraphs / headings and split by Question marker
        card_text = clean_html_text(card.get_text())

        # Split along sequential Question markers: "Question 1", "Question 2", "Q.1", etc.
        pattern = re.compile(r"(?=(?:Question|Q)\s*\.?\s*\d+\b)", re.IGNORECASE)
        chunks = pattern.split(card_text)

        for chunk in chunks:
            chunk = chunk.strip()
            if not is_valid_question(chunk):
                continue

            # Extract options and separate from question
            options, clean_q = extract_options_from_text(chunk)
            meta = extract_metadata(clean_q)

            if len(meta["clean_question"]) < 30:
                continue

            extracted.append(
                {
                    "exam": None,
                    "source_type": "unknown",
                    "subject": subject,
                    "topic": topic,
                    "year": meta["year"],
                    "marks": meta["marks"],
                    "set": meta["set"],
                    "type": meta["type"],
                    "question": meta["clean_question"],
                    "options": options,
                    "correct_answer": None,
                    "explanation": None,
                    "source_url": source_url,
                }
            )

    return extracted


# ---------------------------------------------------------------------------
# 7. Deduplication & Richest-Record Merging
# ---------------------------------------------------------------------------


def deduplicate_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Deduplicate questions using normalized text key while merging richer metadata.
    Preserves original source ordering.
    """
    dedup_map: dict[str, dict[str, Any]] = {}
    ordered_keys: list[str] = []

    for q in questions:
        key = normalize_for_dedup(q["question"])
        if not key or len(key) < 15:
            continue

        if key not in dedup_map:
            dedup_map[key] = dict(q)
            ordered_keys.append(key)
        else:
            # Merge richer fields into existing record
            existing = dedup_map[key]

            # Prefer non-null metadata
            if existing.get("year") is None and q.get("year") is not None:
                existing["year"] = q["year"]
            if existing.get("marks") is None and q.get("marks") is not None:
                existing["marks"] = q["marks"]
            if existing.get("set") is None and q.get("set") is not None:
                existing["set"] = q["set"]
            if existing.get("type") is None and q.get("type") is not None:
                existing["type"] = q["type"]

            # Prefer populated options
            if not existing.get("options") and q.get("options"):
                existing["options"] = q["options"]

            # Prefer valid explanation
            if not existing.get("explanation") and q.get("explanation"):
                existing["explanation"] = q["explanation"]

            # Prefer valid correct_answer
            if not existing.get("correct_answer") and q.get("correct_answer"):
                existing["correct_answer"] = q["correct_answer"]

            # Prefer longer / cleaner question text
            if len(q.get("question", "")) > len(existing.get("question", "")):
                existing["question"] = q["question"]

    return [dedup_map[k] for k in ordered_keys]


# ---------------------------------------------------------------------------
# 8. Main Parser Entrypoint
# ---------------------------------------------------------------------------


def parse_html_to_questions(
    html_content: str, source_url: str, topic: str, subject: str = "Operating Systems"
) -> list[dict[str, Any]]:
    """
    Parse raw HTML into structured GATE question records.
    Tries Next.js embedded JSON first, falls back to DOM question-block parsing.
    """
    if not html_content:
        return []

    soup = BeautifulSoup(html_content, "html.parser")

    # 1. First attempt Next.js embedded JSON
    questions = parse_next_data_questions(soup, source_url, topic, subject)

    # 2. If no questions extracted from JSON, use DOM block parsing
    if not questions:
        questions = parse_dom_question_blocks(soup, source_url, topic, subject)

    provenance = classify_page_provenance(soup, source_url)

    for question in questions:
        question["exam"] = provenance["exam"]
        question["source_type"] = provenance["source_type"]

        # Use the page's year only when the question has no explicit GATE year.
        if question.get("year") is None:
            question["year"] = provenance["year"]

    # Debug reporting
    total_candidates = len(questions)
    with_opts = sum(1 for q in questions if q.get("options"))
    with_year = sum(1 for q in questions if q.get("year") is not None)
    without_year = total_candidates - with_year

    import sys

    print(f"[PARSER] Candidate question blocks: {total_candidates}", file=sys.stderr)
    print(f"[PARSER] Questions with options: {with_opts}", file=sys.stderr)
    print(f"[PARSER] Questions with year: {with_year}", file=sys.stderr)
    print(f"[PARSER] Questions without year (VALID!): {without_year}", file=sys.stderr)

    return questions



