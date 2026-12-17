# AGENTS.md — PaperGraph Workspace Rules

## 1. Project Overview
**PaperGraph** is an open-source, full-stack AI research paper synthesizer. Users paste an **arXiv URL/ID** or **upload a PDF**, the FastAPI backend performs column-safe extraction (`PyMuPDF`), generates a grounded knowledge graph via Gemini structured outputs, verifies quotes against the source text, caches results by version/hash in SQLite (WAL mode), and the Next.js frontend renders an interactive graph using React Flow (`@xyflow/react`) and `@dagrejs/dagre`.

## 2. Tech Stack & Environment
- **OS:** Windows (always use PowerShell-compatible commands; never assume bash-only syntax like `rm -rf`, `export`, or `source`).
- **Backend (`/backend`):** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `arxiv`, `pymupdf` (`fitz`), `google-genai`, `httpx`, `python-dotenv`, `python-multipart`, `sqlite3` (stdlib), `pytest`.
- **Frontend (`/frontend`):** Next.js (App Router), TypeScript (`strict: true`), Tailwind CSS, `@xyflow/react`, `@dagrejs/dagre`, `katex` / `react-katex`, `lucide-react`.

## 3. Repository Structure
```text
papergraph/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app, CORS, routes, error handlers
│   │   ├── config.py            # Single source of truth for env vars & constants
│   │   ├── schemas.py           # Pydantic v2 models (single source of truth)
│   │   ├── cache.py             # SQLite WAL cache keyed by (arxiv_id, version, content_hash)
│   │   ├── extractor.py         # Canonical ID regex, full-width-aware column-safe PyMuPDF
│   │   ├── graph_builder.py     # google-genai structured output, sanitize_graph, verify_quotes
│   │   └── lineage_builder.py   # Phase 3: Grounded cross-paper edge generator
│   ├── tests/
│   │   ├── test_extractor.py    # Regex, version, column-sort, PDF header/size tests
│   │   └── test_sanitizer.py    # Dangling edge, self-loop, dedup, quote-norm tests
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                 # layout.tsx, globals.css, page.tsx
│   │   ├── components/          # UrlInputBar, GraphCanvas ('use client'), CustomNode, PaperSidebar, PaperListDrawer, ExportModal
│   │   ├── lib/                 # api.ts, layout.ts (dagre), exporters.ts (Mermaid/Markdown)
│   │   └── types/
│   │       └── graph.ts         # Exact TypeScript mirror of backend/app/schemas.py
│   ├── .env.local.example
│   └── package.json
├── docker-compose.yml
├── .gitignore
├── AGENTS.md
├── PROJECT_PLAN.md
└── README.md

