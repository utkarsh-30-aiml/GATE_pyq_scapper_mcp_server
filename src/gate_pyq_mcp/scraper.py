"""
scraper.py — Targeted web scraper for GATE PYQ content.

Responsibilities:
  1. Topic & Subject normalisation.
  2. Curated mapping of known high-yield GFG quiz URLs by (subject, topic).
  3. Search engine discovery fallback (Serper API) querying quiz/question banks
     while strictly filtering out syllabus, guide, and hub pages.
  4. Robust page fetching using requests with Playwright headless fallback for
     dynamically rendered or protected pages.
"""

import os
import re
import time

import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

SERPER_API_KEY = os.getenv("SERPER_API_KEY")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# ---------------------------------------------------------------------------
# 1. Subject & Topic Normalisation
# ---------------------------------------------------------------------------

_SUBJECT_ALIASES: dict[str, str] = {
    "os": "os",
    "operating systems": "os",
    "operating system": "os",
    "cn": "cn",
    "computer networks": "cn",
    "networking": "cn",
    "network": "cn",
    "dbms": "dbms",
    "database": "dbms",
    "database management systems": "dbms",
    "coa": "coa",
    "computer organization": "coa",
    "computer architecture": "coa",
    "toc": "toc",
    "theory of computation": "toc",
    "automata": "toc",
    "dsa": "algo",
    "data structures": "algo",
    "algorithms": "algo",
    "algo": "algo",
    "compiler": "compiler",
    "compiler design": "compiler",
    "digital": "digital",
    "digital logic": "digital",
    "dld": "digital",
    "oop": "oop",
    "o o p": "oop",
    "object oriented programming": "oop",
    "object oriented": "oop",
}


def normalize_token(text: str) -> str:
    """Normalize a text string for fuzzy lookup."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def resolve_subject(subject_raw: str) -> str:
    """Resolve raw subject text to standard short code."""
    norm = normalize_token(subject_raw)
    return _SUBJECT_ALIASES.get(norm, norm)


# ---------------------------------------------------------------------------
# 2. Known High-Yield Topic Quiz URLs
# ---------------------------------------------------------------------------

GFG_TOPIC_URLS: dict[tuple[str, str], list[str]] = {
    ("os", "paging"): [
        "https://www.geeksforgeeks.org/quizzes/paging-fundamentals/",
        "https://www.geeksforgeeks.org/quizzes/memory-management-gate-cs-pyq-quiz/",
        "https://www.geeksforgeeks.org/quizzes/gate-memory-management-and-virtual-memory-io-and-file-systems-pyq-2010-to-2025/",
        "https://www.geeksforgeeks.org/quizzes/gate-2026-os-pyqs-memory-management-and-virtual-memory/",
        "https://www.geeksforgeeks.org/quizzes/gate-os-memory/",
    ],
    ("os", "virtual memory"): [
        "https://www.geeksforgeeks.org/quizzes/gate-memory-management-and-virtual-memory-io-and-file-systems-pyq-2010-to-2025/",
        "https://www.geeksforgeeks.org/quizzes/gate-2026-os-pyqs-memory-management-and-virtual-memory/",
        "https://www.geeksforgeeks.org/quizzes/memory-management-gate-cs-pyq-quiz/",
    ],
    ("os", "cpu scheduling"): [
        "https://www.geeksforgeeks.org/quizzes/cpu-scheduling-gq/",
        "https://www.geeksforgeeks.org/quizzes/gate-cpu-scheduling/",
        "https://www.geeksforgeeks.org/quizzes/process-management-and-cpu-scheduling-gate-cs-pyq-quiz/",
    ],
    ("os", "deadlock"): [
        "https://www.geeksforgeeks.org/quizzes/deadlock-gq/",
        "https://www.geeksforgeeks.org/quizzes/gate-deadlocks/",
    ],
    ("os", "process synchronization"): [
        "https://www.geeksforgeeks.org/quizzes/process-synchronization-gq/",
        "https://www.geeksforgeeks.org/quizzes/gate-process-synchronization/",
    ],
    ("os", "disk scheduling"): [
        "https://www.geeksforgeeks.org/quizzes/disk-scheduling-gq/",
    ],
    ("cn", "ip addressing"): [
        "https://www.geeksforgeeks.org/quizzes/ip-addressing-gq/",
    ],
    ("cn", "routing"): [
        "https://www.geeksforgeeks.org/quizzes/routing-algorithms-gq/",
    ],
    ("dbms", "normalization"): [
        "https://www.geeksforgeeks.org/quizzes/dbms-normal-forms-gq/",
    ],
    ("dbms", "transactions"): [
        "https://www.geeksforgeeks.org/quizzes/transactions-and-concurrency-control-gq/",
    ],
    ("algo", "sorting"): [
        "https://www.geeksforgeeks.org/quizzes/sorting-gq/",
    ],
    ("algo", "binary search tree"): [
        "https://www.geeksforgeeks.org/quizzes/binary-search-trees-gq/",
    ],
}


def get_curated_urls(subject: str, topic: str) -> list[str]:
    """Retrieve known quiz URLs for normalized subject and topic."""
    norm_subj = resolve_subject(subject)
    norm_topic = normalize_token(topic)

    # 1. Exact match
    if (norm_subj, norm_topic) in GFG_TOPIC_URLS:
        return list(GFG_TOPIC_URLS[(norm_subj, norm_topic)])

    # 2. Substring match
    for (s_key, t_key), urls in GFG_TOPIC_URLS.items():
        if s_key == norm_subj and (t_key in norm_topic or norm_topic in t_key):
            return list(urls)

    return []


# ---------------------------------------------------------------------------
# 3. URL Filtering
# ---------------------------------------------------------------------------

_BLOCKLIST_TOKENS = [
    "syllabus",
    "preparation-strategy",
    "preparation-tips",
    "how-to-prepare",
    "exam-pattern",
    "best-books",
    "study-plan",
    "eligibility",
    "admit-card",
    "notification",
    "cut-off",
    "result",
    "login",
    "operating-systems-gate-questions",  # Hub index article
    "gate-questions-answers",
    "previous-year-question-papers",
]


def _is_blocked_url(url: str, title: str = "") -> bool:
    """Check if URL or title corresponds to non-question filler or index."""
    combined = (url + " " + title).lower()
    return any(tok in combined for tok in _BLOCKLIST_TOKENS)


# ---------------------------------------------------------------------------
# 4. Serper Search Engine Discovery Fallback
# ---------------------------------------------------------------------------


def search_serper(query: str, num_results: int = 10) -> list[dict[str, str]]:
    """Search Google via Serper API."""
    if not SERPER_API_KEY:
        return []

    url = "https://google.serper.dev/search"
    payload = {"q": query, "num": num_results}
    headers = {
        "X-API-KEY": SERPER_API_KEY,
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=8)
        if response.status_code == 200:
            data = response.json()
            results = []
            for item in data.get("organic", []):
                results.append(
                    {
                        "title": item.get("title", ""),
                        "link": item.get("link", ""),
                        "snippet": item.get("snippet", ""),
                    }
                )
            return results
    except Exception as e:  # noqa: BLE001
        import sys

        print(f"[SCRAPER] Serper search failed: {e}", file=sys.stderr)

    return []


def search_gate_urls(
    topic: str, subject: str = "Computer Science", max_urls: int = 10
) -> list[str]:
    """
    Discover high-yield GATE question URLs. Combines curated quiz URLs
    with search engine fallback.
    """
    discovered_urls: list[str] = []
    seen: set[str] = set()

    # 1. Curated known URLs
    curated = get_curated_urls(subject, topic)
    for u in curated:
        if u not in seen:
            seen.add(u)
            discovered_urls.append(u)

    # 2. Search engine queries to find additional quizzes and individual questions
    queries = [
        f'site:geeksforgeeks.org/quizzes/ GATE "{topic}"',
        f'site:geeksforgeeks.org/questions/ GATE "{topic}"',
        f'site:geeksforgeeks.org GATE "{subject}" "{topic}" PYQ quiz -syllabus',
    ]

    for q in queries:
        if len(discovered_urls) >= max_urls:
            break
        results = search_serper(q, num_results=5)
        for res in results:
            link = res.get("link", "")
            title = res.get("title", "")
            if link and link not in seen and not _is_blocked_url(link, title):
                seen.add(link)
                discovered_urls.append(link)
                if len(discovered_urls) >= max_urls:
                    break

    return discovered_urls


# ---------------------------------------------------------------------------
# 5. Robust Page Fetcher with Playwright Fallback
# ---------------------------------------------------------------------------


def _fetch_with_playwright(url: str, timeout: int = 15) -> str:
    """Fetch rendered page HTML using Playwright headless Chromium."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=DEFAULT_HEADERS["User-Agent"])
            page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            # Wait briefly for quiz components to hydrate if present
            try:
                page.wait_for_selector(
                    ".quiz-question, #__NEXT_DATA__, body", timeout=3000
                )
            except Exception:  # noqa: BLE001, S110
                pass
            content = page.content()
            browser.close()
            return content
    except Exception as exc:  # noqa: BLE001
        import sys

        print(f"[SCRAPER] Playwright fetch failed for {url}: {exc}", file=sys.stderr)
        return ""


def fetch_page_html(url: str, timeout: int = 8) -> str:
    """
    Fetch HTML content from URL. Uses requests first for speed,
    falls back to Playwright if blocked (403/429) or empty.
    """
    import sys

    print(f"[SCRAPER] Fetching: {url}", file=sys.stderr)
    try:
        response = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
        if response.status_code == 200 and len(response.text) > 500:
            return response.text
        if response.status_code in {403, 429}:
            print(
                f"[SCRAPER] Status {response.status_code} for {url}. Attempting Playwright fallback...",
                file=sys.stderr,
            )
            return _fetch_with_playwright(url)
    except requests.RequestException:
        print(
            f"[SCRAPER] Requests failed for {url}. Attempting Playwright fallback...",
            file=sys.stderr,
        )
        return _fetch_with_playwright(url)

    return ""


# ---------------------------------------------------------------------------
# 6. Main Scraping Orchestrator
# ---------------------------------------------------------------------------


def gather_raw_pages(
    topic: str, subject: str = "Computer Science"
) -> list[dict[str, str]]:
    """
    Discover target URLs and gather HTML payloads.

    Returns:
        List of dicts: [{"url": str, "html": str}]
    """
    urls = search_gate_urls(topic, subject)
    pages: list[dict[str, str]] = []

    for url in urls:
        html = fetch_page_html(url)
        if html:
            pages.append({"url": url, "html": html})
        time.sleep(0.2)

    return pages


if __name__ == "__main__":
    test_subj = "OS"
    test_top = "Paging"
    print(f"Testing scraper for {test_subj} -> {test_top}...")
    pages = gather_raw_pages(test_top, test_subj)
    print(f"Total pages fetched: {len(pages)}")
    for p in pages:
        print(f"  - {p['url']} ({len(p['html'])} bytes)")
