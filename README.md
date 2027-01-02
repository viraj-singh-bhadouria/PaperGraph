# PaperGraph

Interactive AI research paper synthesizer that turns **arXiv PDFs** into structured, explorable knowledge graphs using **FastAPI**, **Next.js**, **React Flow**, and **Gemini**.

> **Status:** MVP Complete (End-to-End Working — Backend, Hardened Extractor, SQLite WAL Cache, History Drawer, KaTeX Equations, Mermaid/Markdown Export & 117 Passing Unit Tests)

---

## Why PaperGraph?

Reading dense 15-page ML research papers linearly makes it hard to track how problems, architectures, mathematical equations, datasets, metrics, and limitations connect. **PaperGraph** extracts a paper's core structure into a clean, interactive node-and-edge graph—and lets you link multiple papers together to visualize research lineage.

### Key Features
- **Dual Paper Ingestion:** Paste any arXiv URL (`abs`, `pdf`, or raw ID like `1706.03762`) via `POST /api/paper/arxiv`, or drag-and-drop/upload a local `.pdf` via `POST /api/paper/upload` (with smart page-1 heading title extraction and streaming byte limits).
- **Column-Safe PDF Extraction:** In-memory PyMuPDF parsing detects full-width/spanning blocks, splits gutter-merged columns, normalizes ligatures/soft hyphens, preserves `[[PAGE N]]` markers, and strips References/Bibliography/Appendix sections without cutting off Limitations or Conclusion.
- **Grounded Graph Extraction:** Uses Gemini structured outputs (`google-genai`) with XML `<paper_text>` prompt isolation, strict Pydantic v2 validation, edge sanitization (removing self-loops, duplicates, and dangling references), transient `429`/`503` exponential-backoff retries, and a `0`-node guard (`502` without caching empty graphs).
- **Verified Quotes (`quote_verified`):** Checks every node's `source_quote` against hyphen- and ligature-normalized PDF text using strict exact-substring matching and surfaces `Verified Quote` / `Unverified` badges.
- **Pre-Download SQLite WAL Caching:** Caches graphs in SQLite (`WAL` mode) keyed by `(arxiv_id, arxiv_version, content_hash)` and performs fast pre-download `(arxiv_id, arxiv_version)` lookups on `POST /api/paper/arxiv` so repeat requests skip downloading PDFs and calling Gemini (unless `force_refresh: true`).
- **Interactive Knowledge Graph & Sample Preview:** Auto-laid-out Top-to-Bottom (`TB`) and Left-to-Right (`LR`) views powered by `@xyflow/react` and `@dagrejs/dagre`, plus a built-in `sampleGraph.ts` fixture (*Attention Is All You Need*) for instant backend-free UI preview.
- **Node & Paper Inspector:** Click any node to inspect its summary, `p. N` page citation, rendered LaTeX equation, and quote verification badge—or view the paper overview when no node is selected.
- **Rendered KaTeX Equations:** Displays LaTeX equations cleanly via `katex` (`MathBlock.tsx`) with a safe monospace fallback and one-click LaTeX copy.
- **Mermaid.js & Markdown Export:** Copy color-coded `flowchart TD` Mermaid diagrams or download Notion/Obsidian-ready `.md` study notes (metadata, abstract, summary table, grouped nodes, equations, and verified quotes).
- **SQLite History Drawer:** Browse, instantly reopen, or delete previously analyzed papers via `GET /api/papers`, `GET /api/papers/{content_hash}`, and `DELETE /api/papers/{content_hash}`.
- **Smart PDF Upload Hardening:** Rejects flattened/scanned/Print-to-PDF uploads with a clear message, extracts multi-line page-1 titles, and parses standalone/inline abstracts for uploaded PDFs.
- **Multi-Paper Lineage *(Planned — Optional)*:** Compare 2–3 papers side by side to map cross-paper relationships (`extends`, `mitigates`, `outperforms`).

---

## Architecture

```text
[Next.js App Router + @xyflow/react + @dagrejs/dagre]
        │
        ├── POST /api/paper/arxiv  { "arxiv_input": "1706.03762", "force_refresh": false }
        ├── POST /api/paper/upload (multipart/form-data PDF + force_refresh)
        └── GET  /api/health
        ▼
[FastAPI Backend]
        ├── Pre-download SQLite WAL Cache Check (hit → instant response)
        ├── extractor.py     (SSRF-safe arXiv fetch, streaming caps, column-safe PyMuPDF, smart title)
        ├── graph_builder.py (Gemini structured outputs, 429/503 retries, 0-node guard, sanitizer, quote verification)
        └── cache.py         (SQLite WAL keyed by arxiv_id, arxiv_version, content_hash)
        │
        ▼
[Memoized dagre Layout Engine → Interactive Color-Coded Graph + Node Inspector]
```

### Node Types
| Type | Color | Purpose |
| :--- | :--- | :--- |
| `problem` | Amber | Core bottleneck or research gap |
| `methodology` | Blue | Proposed architecture, algorithm, or approach |
| `equation` | Violet | Key mathematical formulation (rendered via KaTeX) |
| `dataset` | Emerald | Benchmarks or training/eval datasets |
| `metric` | Cyan | Evaluation scores and results |
| `limitation` | Rose | Constraints, trade-offs, or open problems |

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `arxiv`, PyMuPDF (`import pymupdf as fitz`), `google-genai`, `httpx`, SQLite (WAL mode), `pytest`
- **Frontend:** Next.js (App Router), TypeScript (`strict: true`), Tailwind CSS, `@xyflow/react`, `@dagrejs/dagre`, `lucide-react`

---

## Project Structure

```text
papergraph/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, /api/health, /api/paper/arxiv, /api/paper/upload
│   │   ├── config.py            # Centralized environment settings & defaults
│   │   ├── schemas.py           # Pydantic v2 models (single source of truth)
│   │   ├── cache.py             # SQLite WAL cache & pre-download ID/version lookup
│   │   ├── extractor.py         # SSRF-safe arXiv fetch, smart PDF title & column-safe extraction
│   │   └── graph_builder.py     # Gemini structured output, retries, 0-node guard, sanitizer & quote verifier
│   ├── tests/                   # pytest unit & API tests
│   ├── .env.example
│   ├── pyproject.toml           # Ruff & pytest configuration
│   ├── requirements-dev.txt     # Dev-only dependencies (ruff)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                 # Next.js App Router pages & styles
│   │   ├── components/          # GraphCanvas, PaperNodeCard, NodeInspectorPanel, PaperInputBar
│   │   ├── lib/                 # api.ts, layout.ts (dagre), sampleGraph.ts
│   │   └── types/               # papergraph.ts (TypeScript mirror of backend schemas)
│   ├── .env.example
│   └── package.json
├── AGENTS.md                    # Coding agent workspace rules
├── PROJECT_PLAN.md              # Phased master blueprint
└── README.md
```

---

## Getting Started (Local Setup)

### Prerequisites
- Python 3.11+
- Node.js 20+
- A [Google Gemini API key](https://aistudio.google.com/)

### 1. Clone the repository
```bash
git clone [https://github.com/](https://github.com/)<your-username>/papergraph.git
cd papergraph
```

### 2. Backend Setup (FastAPI)

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Add your API key to `backend/.env`:
```env
GEMINI_API_KEY=your_api_key_here
# Fallback-safe default; gemini-3.5-flash or gemini-2.5-flash offer higher quote fidelity when quota allows
GEMINI_MODEL=gemini-3.5-flash-lite
MAX_CHARS=45000
MAX_UPLOAD_MB=15
HTTP_TIMEOUT_SECONDS=90
CACHE_DB_PATH=data/papergraph.db
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

Run the backend server:
```powershell
uvicorn app.main:app --reload --port 8000
```
Interactive API docs will be available at `http://localhost:8000/docs`.

### 3. Frontend Setup (Next.js)
Open a new terminal in `frontend/`:
```powershell
copy .env.example .env.local
npm install
npm run dev
```
Open `http://localhost:3000` in your browser (or click **Load Sample Graph** to preview the UI immediately without a running backend).

---

## Development

Runtime dependencies live in `backend/requirements.txt`; development tooling (`ruff`) is separated into `backend/requirements-dev.txt`:

```powershell
cd backend
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Verify the backend test suite, linter, and formatter:

```powershell
cd backend
.\.venv\Scripts\pytest -v
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
```

**Frontend:**
```powershell
cd frontend
npm run lint
npm run build
```

---

## Roadmap

- [x] Project architecture, `PROJECT_PLAN.md`, and `AGENTS.md`
- [x] **Week 1:** Backend scaffolding, hardened column-safe PDF extractor, SSRF/streaming defenses, Pydantic v2 schemas & unit tests
- [x] **Week 2:** Gemini structured outputs, edge sanitization, quote verification (`quote_verified`), SQLite WAL cache & FastAPI routes (`/api/health`, `/api/paper/arxiv`, `/api/paper/upload`)
- [x] **Week 3:** Next.js App Router frontend, `@xyflow/react` + `@dagrejs/dagre` memoized canvas, `PaperNodeCard`, `NodeInspectorPanel`, `PaperInputBar` & `sampleGraph.ts`
- [x] **End-to-End Hardening:** Pre-download SQLite cache lookup, smart page-1 PDF title & abstract extraction, flattened/Print-to-PDF guard, `0`-node guard (`502` / no caching), transient `429`/`503` retries, `MAX_CHARS=45000`, `HTTP_TIMEOUT_SECONDS=90`, inspector scroll fix & 117 passing unit tests
- [x] **Week 4–5 (Part 1 & 2):** Rendered KaTeX equations (`MathBlock.tsx`), Mermaid.js / Markdown export (`exporters.ts`) & SQLite History Drawer (`HistoryDrawer.tsx`)
- [ ] **Multi-Paper Lineage *(Optional)*:** Compare 2–3 cached papers with grounded cross-paper edges
- [ ] **Week 6:** Docker Compose setup, demo GIF & open-source release

---

## Contributing

Contributions, bug reports, and feature ideas are welcome! Feel free to open an issue or submit a pull request—check `AGENTS.md` and `PROJECT_PLAN.md` for architecture conventions and verification steps before opening a PR.

## License

Licensed under the [MIT License](LICENSE).