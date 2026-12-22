"""
server.py — FastMCP server exposing GATE PYQ retrieval as an MCP tool.

Architecture Flow:
  MCP get_gate_pyqs()
          ↓
  gather_raw_pages(topic, subject)
          ↓
  scrape web pages
          ↓
  parse questions
          ↓
  deduplicate
          ↓
  categorize
          ↓
  return JSON
"""

import json
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastmcp import FastMCP

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

from gate_pyq_mcp.categorizer import categorize_question_record
from gate_pyq_mcp.parser import deduplicate_questions, parse_html_to_questions
from gate_pyq_mcp.scraper import gather_raw_pages


def is_question_relevant(
    question: dict[str, Any], topic: str, subject: str = "Computer Science"
) -> bool:
    """
    Check whether a scraped question is relevant to the requested topic.

    This is intentionally conservative. It is better to return fewer
    questions than to label unrelated questions as belonging to the topic.
    """

    text = question.get("question", "").lower()
    topic = topic.lower().strip()

    if not text or not topic:
        return False

    subject_normalized = re.sub(r"[^a-z0-9]+", " ", subject.lower()).strip()

    # OOP-specific filtering
    if subject_normalized in {
        "oop",
        "object oriented",
        "object oriented programming",
    }:
        topic_normalized = re.sub(r"[^a-z0-9]+", " ", topic).strip()

        if topic_normalized in {"interface", "interfaces"}:
            unrelated_context = [
                "network interface",
                "network interfaces",
                "router interface",
                "router interfaces",
                "external interface",
                "external interfaces",
                "user interface",
                "user interfaces",
            ]

            if any(term in text for term in unrelated_context):
                return False

            oop_interface_context = [
                "java",
                "c++",
                "c#",
                "c sharp",
                "typescript",
                "implements",
                "implementation",
                "functional interface",
                "abstract class",
                "pure virtual",
                "object oriented",
                "object-oriented",
                "inheritance",
                "polymorphism",
                "encapsulation",
                "abstraction",
                "interface declaration",
                "interface keyword",
                "interface method",
            ]

            return "interface" in text and any(
                term in text for term in oop_interface_context
            )

        oop_keywords = [
            "object oriented",
            "object-oriented",
            "inheritance",
            "polymorphism",
            "encapsulation",
            "abstraction",
            "method overriding",
            "method overloading",
            "constructor",
            "dynamic binding",
            "virtual function",
        ]

        return any(keyword in text for keyword in oop_keywords)

    # Direct topic match
    if topic in text:
        return True

    # Topic-specific terminology.
    topic_keywords = {
        "paging": [
            "paging",
            "page table",
            "page tables",
            "multilevel page table",
            "multi-level page table",
            "page size",
            "page fault",
            "page faults",
            "page frame",
            "page frames",
            "page replacement",
            "page replacement policy",
            "page replacement algorithm",
            "page reference",
            "page reference string",
            "virtual address",
            "virtual memory",
            "physical address",
            "logical address",
            "address translation",
            "tlb",
            "translation lookaside buffer",
            "belady",
            "belady's anomaly",
            "lru page",
            "fifo page",
            "optimal page replacement",
            "demand paging",
            "demand-paged",
            "mmu",
            "memory management unit",
        ],
        "segmentation": [
            "segmentation",
            "segment table",
            "segment",
            "segmented",
        ],
        "deadlock": [
            "deadlock",
            "deadlocks",
            "banker's algorithm",
            "bankers algorithm",
            "resource allocation graph",
            "safe state",
            "unsafe state",
        ],
        "disk scheduling": [
            "disk scheduling",
            "sstf",
            "fcfs disk",
            "scan",
            "c-scan",
            "look",
            "c-look",
            "disk arm",
            "disk head",
            "cylinder",
        ],
        "normalization": [
            "normalization",
            "normal forms",
            "1nf",
            "2nf",
            "3nf",
            "bcNF",
            "bcnf",
            "boyce-codd",
            "functional dependency",
            "functional dependencies",
            "candidate key",
            "candidate keys",
            "prime attribute",
            "prime attributes",
            "partial dependency",
            "transitive dependency",
            "multivalued dependency",
            "multi-valued dependency",
            "join dependency",
            "lossless decomposition",
            "dependency preservation",
            "decomposition",
        ],
    }

    keywords = topic_keywords.get(topic, [])

    if keywords:
        return any(keyword in text for keyword in keywords)

    # Generic fallback for topics not explicitly listed.
    topic_words = [word for word in re.findall(r"[a-z0-9]+", topic) if len(word) > 2]

    if not topic_words:
        return False

    # Require at least one meaningful topic word.
    return any(word in text for word in topic_words)


# Initialize FastMCP Server
mcp = FastMCP("GATE PYQ Server")


@mcp.tool()
def get_gate_pyqs(
    topic: str, subject: str = "Computer Science", target_count: int = 100
) -> str:
    """
    Dynamically scrape and retrieve GATE Previous Year Questions (PYQs)
    with options, metadata, and explanations.

    Args:
        topic: The specific technical topic (e.g., 'Paging', 'B+ Trees', 'Dijkstra').
        subject: GATE discipline stream (e.g., 'Computer Science', 'OS').
        target_count: Target number of questions to attempt retrieving (default: 100).
    """
    import sys

    print(
        f"\n[MCP] Processing request: topic='{topic}', subject='{subject}', target_count={target_count}",
        file=sys.stderr,
    )

    # 1. Fetch web pages
    pages = gather_raw_pages(topic, subject)
    print(f"[SCRAPER] Fetched {len(pages)} pages.", file=sys.stderr)

    # 2. Parse HTML content from all pages
    all_questions: list[dict[str, Any]] = []
    for page in pages:
        parsed = parse_html_to_questions(
            page["html"], page["url"], topic=topic, subject=subject
        )
        all_questions.extend(parsed)

    # 3. Deduplicate and merge richer duplicate records (preserving source order)
    before_dedup = len(all_questions)
    deduped = deduplicate_questions(all_questions)
    removed_dupes = before_dedup - len(deduped)
    print(f"[DEDUP] Removed duplicates: {removed_dupes}", file=sys.stderr)

    # 4. Categorize and format extracted questions (up to target_count)
    # 4. Filter questions by the requested topic BEFORE
    #    taking target_count.
    relevant_questions = [
        question
        for question in deduped
        if is_question_relevant(question, topic, subject)
    ]

    print(
        f"[FILTER] Relevant questions for topic '{topic}': "
        f"{len(relevant_questions)} / {len(deduped)}",
        file=sys.stderr,
    )

    # Only take target_count AFTER filtering.
    selected_questions = relevant_questions[:target_count]

    print(
        f"[SELECT] target_count={target_count}, "
        f"relevant={len(relevant_questions)}, "
        f"selected={len(selected_questions)}",
        file=sys.stderr,
    )

    processed_questions: list[dict[str, Any]] = []

    for idx, raw_item in enumerate(selected_questions, start=1):
        categorized = categorize_question_record(
            raw_item,
            idx,
            subject=subject,
            topic=topic,
        )

        processed_questions.append(categorized)

    print(
        f"[FINAL] Returning: {len(processed_questions)} questions\n",
        file=sys.stderr,
    )

    # 5. Build output payload
    output_payload = {
        "status": "success",
        "topic": topic,
        "subject": subject,
        "scraped_pages": len(pages),
        # TEMP DEBUG
        "total_returned": len(processed_questions),
        "questions": processed_questions,
    }

    if len(processed_questions) < target_count:
        output_payload["note"] = (
            f"Returned all {len(processed_questions)} relevant questions found across scraped sources. "
            "Check each question's source_type and exam fields to determine its provenance."
        )

    return json.dumps(output_payload, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
