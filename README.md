# GATE PYQ MCP Server (`gate_pyq_mcp`)

A high-performance **Model Context Protocol (MCP)** server built in Python that dynamically scrapes, parses, deduplicates, categorizes, and serves **GATE (Graduate Aptitude Test in Engineering)** Previous Year Questions (PYQs) and practice items directly to LLM agents and MCP client applications.

---

## 🌟 Key Features

- **Live Web Scraping (Zero Database Dependency):** No local database, vector store, or static mock dataset. The server executes on-demand web queries when requested.
- **Curated High-Yield Topic Mapping:** Direct mapping for key GATE disciplines and topics (Paging, Virtual Memory, CPU Scheduling, Deadlocks, etc.) targeting authentic question banks.
- **Search Engine Discovery Fallback:** Integrated with Google Serper API to locate supplementary quiz pages and direct question threads dynamically.
- **Next.js `__NEXT_DATA__` & DOM Parser:** Extracts questions directly from embedded application JSON when available, guaranteeing clean text, options, explanations, and LaTeX formatting. Falls back to a boundary-preserving DOM block parser (`Question 1 ... Question 2 ...`) for static pages.
- **Strict Anti-Junk Filtering:** Discards syllabus summaries, preparation guides, hub index tables, navigation fragments, and course advertisements.
- **Multi-Format Option Separation:** Accurately separates multiple-choice options (`A`, `B`, `C`, `D`) from the problem statement across various styling formats (inline buttons, list tags, delimited markers).
- **Metadata Extraction:** Extracts Exam Year, Marks (1 or 2), Set (Set 1 or Set 2), and Question Type (`MCQ`, `MSQ`, `NAT`). Retains authentic questions even if year or marks are missing (`null`).
- **Normalized Deduplication & Merging:** Compares questions using normalized alphanumeric keys and merges richer records (e.g., combining options from one source with explanations from another) while maintaining natural source ordering.
- **MCP Stdio Transport:** Standard JSON-RPC communication over `stdio` with all debugging telemetry cleanly routed to `stderr`.

---

## 📂 Project Structure

```text
pyq_server/
├── .env                                # Environment variables (API keys)
├── .gitignore                          # Git ignore rules
├── client.py                           # Example MCP stdio client
├── main.py                             # Project entry script
├── pyproject.toml                      # Project metadata, dependencies, build configuration
├── questions.json                      # Sample/cached JSON output from client runs
├── README.md                           # Documentation
├── uv.lock                             # Pinned dependency lockfile
└── src/
    └── gate_pyq_mcp/
        ├── __init__.py                 # Package initialization
        ├── __main__.py                 # CLI entry point (`python -m gate_pyq_mcp`)
        ├── server.py                   # FastMCP server & `get_gate_pyqs` tool definition
        ├── scraper.py                  # Web scraper, Serper API search & Playwright fallback
        ├── parser.py                   # HTML/JSON question parser & deduplicator
        └── categorizer.py              # MCQ/MSQ/NAT detector & difficulty categorizer
```

---

## ⚙️ Architecture & Data Flow

When an MCP client invokes `get_gate_pyqs`:

```text
MCP Client (e.g. Claude Desktop, Custom Client, Agent)
        │
        │ stdio JSON-RPC Tool Call: get_gate_pyqs(topic, subject, target_count)
        ▼
server.py: FastMCP Server
        │
        ▼
scraper.py: gather_raw_pages(topic, subject)
  ├── 1. Subject & Topic Normalization
  ├── 2. Curated Topic URL Lookup (GFG_TOPIC_URLS)
  ├── 3. Serper Search Engine Discovery Fallback
  └── 4. HTTP Fetch (requests + Playwright headless fallback for dynamic/protected pages)
        │
        ▼
parser.py: parse_html_to_questions(...)
  ├── 1. Embedded JSON Extraction (__NEXT_DATA__)
  ├── 2. Boundary-preserving DOM Question-block Parser
  ├── 3. Option Separation (inline, list items, delimited)
  ├── 4. LaTeX Math Normalization (<sup>, <sub> -> ^{}, _{})
  ├── 5. Metadata Extraction (Year, Marks, Set, Type)
  └── 6. Anti-Junk Validation (is_valid_question)
        │
        ▼
parser.py: deduplicate_questions(...)
  └── Normalized deduplication & richest-record merging
        │
        ▼
categorizer.py: categorize_question_record(...)
  ├── Type detection (MCQ / MSQ / NAT)
  ├── Category assignment (tricky / frequent / standard)
  └── Format output dictionary to standard schema
        │
        ▼
server.py: Returns JSON Payload
```

---

## 🚀 Getting Started

### Prerequisites

- **Python:** 3.10+ (Recommended: Python 3.11, 3.12, or 3.13)
- **uv** (Optional but recommended for fast package management) or standard `pip`
- **Serper API Key:** Sign up at [serper.dev](https://serper.dev) (free tier includes 2,500 queries).

### 1. Clone & Set Up the Repository

```bash
# Navigate to the project root
cd pyq_server

# Create and activate a virtual environment
python -m venv .venv

# On Windows (PowerShell):
.venv\Scripts\Activate.ps1

# On macOS/Linux:
source .venv/bin/activate
```

### 2. Install Dependencies

Using `uv`:
```bash
uv sync
```

Or using `pip`:
```bash
pip install -e .
```

If you plan to use dynamic rendering for pages that require headless browser support, install Playwright browsers:
```bash
playwright install chromium
```

### 3. Configure Environment Variables

Create or update the `.env` file in the root directory:

```env
SERPER_API_KEY=your_serper_api_key_here
```

---

## 🖥️ Running the Server

### Option A: Run via MCP Module

To launch the MCP server over standard input/output (`stdio`):

```bash
python -m gate_pyq_mcp
```
or with `uv`:
```bash
uv run python -m gate_pyq_mcp
```

### Option B: Test with the Provided Client (`client.py`)

The repository includes a ready-to-use asynchronous MCP client (`client.py`) that initializes a stdio session, discovers tools, calls `get_gate_pyqs`, and saves the structured response to `questions.json`:

```bash
python client.py
```

Console Output:
```text
Connected! Tools: ['get_gate_pyqs']
[MCP] Processing request: topic='Paging', subject='OS', target_count=100
[SCRAPER] Fetched 10 pages.
[PARSER] Candidate question blocks: 10
...
[DEDUP] Removed duplicates: 8
[FINAL] Returning: 36 questions

Successfully received JSON with 36 questions!
Saved JSON data to 'questions.json'.
```

---

## 🛠️ MCP Tool Reference

### `get_gate_pyqs`

Retrieves structured GATE Previous Year Questions and technical practice problems for a given discipline and topic.

#### Parameters

| Argument | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `topic` | `str` | Yes | — | Technical topic name (e.g., `"Paging"`, `"Virtual Memory"`, `"Dijkstra"`, `"B+ Trees"`). |
| `subject` | `str` | No | `"Computer Science"` | GATE stream/subject (e.g., `"OS"`, `"Operating Systems"`, `"CN"`, `"DBMS"`, `"Algorithms"`). |
| `target_count`| `int` | No | `100` | Target maximum number of questions to retrieve. |

#### Output Schema

The tool returns a formatted JSON string with the following structure:

```json
{
  "status": "success",
  "topic": "Paging",
  "subject": "OS",
  "scraped_pages": 10,
  "total_returned": 36,
  "questions": [
    {
      "id": 1,
      "exam": "GATE",
      "subject": "OS",
      "topic": "Paging",
      "year": 2021,
      "set": 1,
      "marks": 1,
      "question": "In the context of operating system, which of the following statements is/are correct with respect to paging?",
      "type": "MSQ",
      "category": "frequent",
      "options": {
        "A": "Paging helps solve the issue of external fragmentation.",
        "B": "Page size has no impact on internal fragmentation.",
        "C": "Multi-level paging is necessary to support pages of different sizes.",
        "D": "Paging incurs memory overheads."
      },
      "correct_answer": "D",
      "explanation": "Paging helps us to solve the issue of external fragmentation. Paging incurs memory overheads.",
      "source_url": "https://www.geeksforgeeks.org/quizzes/paging-fundamentals/"
    }
  ],
  "note": "Returned all 36 genuine questions found across scraped sources."
}
```

#### Field Details

- `id` (`int`): 1-based sequential index.
- `exam` (`str`): Always `"GATE"`.
- `subject` (`str`): Target subject area.
- `topic` (`str`): Requested topic.
- `year` (`int | null`): Examination year if stated (e.g. `2024`, `2021`, `2006`). `null` if unspecified.
- `set` (`int | null`): Paper set number if applicable (`1`, `2`).
- `marks` (`int | null`): Question marks weightage (`1`, `2`).
- `question` (`str`): Clean problem description, stripped of navigation tags and option labels.
- `type` (`str | null`): `"MCQ"` (Multiple Choice), `"MSQ"` (Multiple Select), or `"NAT"` (Numerical Answer Type).
- `category` (`str`): Classification heuristic (`"tricky"`, `"frequent"`, `"standard"`).
- `options` (`dict`): Mapping of options (`"A"`, `"B"`, `"C"`, `"D"`). Empty `{}` for NAT questions.
- `correct_answer` (`str | null`): Verified correct option key (e.g. `"C"`), or `null` if unverified.
- `explanation` (`str | null`): Mathematical derivation or reasoning, or `null`.
- `source_url` (`str`): Web source origin.

---

## 🔌 Connecting to MCP Clients

### 1. Claude Desktop Configuration

Add the server to your `claude_desktop_config.json` (`%APPDATA%\Claude\claude_desktop_config.json` on Windows, `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "gate-pyq-server": {
      "command": "python",
      "args": ["-m", "gate_pyq_mcp"],
      "cwd": "E:/Final year/edai/pyq_server",
      "env": {
        "PYTHONPATH": "src",
        "SERPER_API_KEY": "your_serper_api_key_here"
      }
    }
  }
}
```

*(Note: If you use `uv`, you can set `"command": "uv"` and `"args": ["run", "python", "-m", "gate_pyq_mcp"]`.)*

### 2. Custom Python Client Example

```python
import asyncio
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "gate_pyq_mcp"],
        env={"PYTHONPATH": "src"}
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Execute tool call
            result = await session.call_tool(
                "get_gate_pyqs",
                arguments={
                    "topic": "Paging",
                    "subject": "OS",
                    "target_count": 50
                }
            )

            # Parse returned JSON
            data = json.loads(result.content[0].text)
            print(f"Retrieved {data['total_returned']} questions.")

            for q in data["questions"][:3]:
                print(f"\n[Q{q['id']}] ({q['type']}, {q['marks']} Mark) {q['question']}")
                for opt_k, opt_v in q["options"].items():
                    print(f"  {opt_k}. {opt_v}")

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 🔍 Troubleshooting & FAQs

### 1. Why are questions without years accepted?
GATE practice questions, topic-wise quizzes, and model test problems frequently do not append the specific paper year in their text. The primary objective of this server is **question coverage and technical authenticity**; rejecting questions because `"year"` is missing would discard over 70% of genuine questions.

### 2. Why is terminal logging directed to `stderr`?
In MCP `stdio` transport, `stdout` is strictly reserved for JSON-RPC messages between client and server. Printing debugging text to `stdout` breaks the communication protocol. All status and telemetry lines are sent to `stderr`.

### 3. How do I add more curated URLs for a new subject?
Open [`src/gate_pyq_mcp/scraper.py`](file:///e:/Final%20year/edai/pyq_server/src/gate_pyq_mcp/scraper.py) and append your topic mapping to `GFG_TOPIC_URLS`:
```python
GFG_TOPIC_URLS[("cn", "subnetting")] = [
    "https://www.geeksforgeeks.org/quizzes/ip-addressing-gq/",
]
```

---

## 📄 License

This project is licensed under the MIT License.
