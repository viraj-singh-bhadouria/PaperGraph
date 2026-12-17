# PaperGraph

Interactive AI research paper synthesizer that turns **arXiv PDFs** into structured, explorable knowledge graphs using **FastAPI**, **Next.js**, **React Flow**, and **Gemini**.

> **Status:** Active Development (Phase 1 — Backend Core)

---

## Why PaperGraph?

Reading dense 15-page ML research papers linearly makes it hard to track how problems, architectures, mathematical equations, datasets, metrics, and limitations connect. **PaperGraph** extracts a paper's core structure into a clean, interactive node-and-edge graph—and lets you link multiple papers together to visualize research lineage.

### Key Features
- **One-Click arXiv Ingestion:** Paste any arXiv URL (`abs`, `pdf`, or raw ID like `1706.03762`) to fetch metadata and extract clean text in memory via PyMuPDF.
- **Structured Graph Extraction:** Uses Gemini structured outputs with strict Pydantic v2 validation and automatic edge sanitization (removing self-loops, duplicates, and dangling references).
- **Interactive Knowledge Graph:** Auto-laid-out Top-to-Bottom (`TB`) and Left-to-Right (`LR`) views powered by `@xyflow/react` and `@dagrejs/dagre`.
- **Math & Source Inspector:** Click any node to read a plain-English summary, view cleanly rendered **KaTeX** equations, and inspect the exact source quote/section.
- **Instant Local Caching:** SQLite cache keyed by canonical `arxiv_id` so re-opening analyzed papers is instant and saves API quota.
- **Export Ready *(Planned — Phase 3)*:** Export graphs as **Mermaid.js** diagrams or Notion/Obsidian-ready **Markdown** study notes.
- **Multi-Paper Lineage *(Planned — Phase 3)*:** Compare 2–3 papers side by side to map cross-paper relationships (`extends`, `mitigates`, `outperforms`).

---

## Architecture

```text
[Next.js App Router + React Flow + KaTeX]
        │
        │  POST /api/analyze { "input": "1706.03762" }
        ▼
[FastAPI Backend]
        ├── SQLite Cache Check (hit → < 50ms)
        ├── extractor.py     (arXiv ID regex + in-memory PyMuPDF + bibliography stripping)
        └── graph_builder.py (Gemini structured outputs + edge sanitization)
        │
        ▼
[dagre Auto-Layout Engine → Interactive Color-Coded Graph]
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

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `arxiv`, PyMuPDF (`fitz`), `google-genai`, SQLite, `pytest`
- **Frontend:** Next.js (App Router), TypeScript, Tailwind CSS, `@xyflow/react`, `@dagrejs/dagre`, `katex`, `lucide-react`

---

## Project Structure

```text
papergraph/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, routes
│   │   ├── config.py            # Environment settings
│   │   ├── schemas.py           # Pydantic v2 models (single source of truth)
│   │   ├── cache.py             # SQLite cache keyed by arxiv_id
│   │   ├── extractor.py         # arXiv fetch & in-memory PDF extraction
│   │   └── graph_builder.py     # Gemini structured output & edge sanitizer
│   ├── tests/                   # pytest unit tests
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                 # Next.js App Router pages & styles
│   │   ├── components/          # GraphCanvas, CustomNode, PaperSidebar, UrlInputBar
│   │   ├── lib/                 # API client, dagre layout, Mermaid/Markdown exporters
│   │   └── types/               # TypeScript mirror of backend schemas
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
GEMINI_MODEL=gemini-2.5-flash
```

Run the backend server:
```powershell
uvicorn app.main:app --reload --port 8000
```
Interactive API docs will be available at `http://localhost:8000/docs`.

### 3. Frontend Setup (Next.js)
Open a new terminal in `frontend/`:
```powershell
npm install
npm run dev
```
Open `http://localhost:3000` in your browser.

---

## Running Tests

**Backend:**
```powershell
cd backend
pytest
```

**Frontend:**
```powershell
cd frontend
npx tsc --noEmit
npm run build
```

---

## Roadmap

- [x] Project architecture, `PROJECT_PLAN.md`, and `AGENTS.md`
- [ ] **Phase 1:** FastAPI backend, in-memory PDF extraction, Gemini structured outputs, SQLite cache & unit tests
- [ ] **Phase 2:** Next.js frontend, React Flow canvas, `dagre` auto-layout, custom nodes & KaTeX inspector
- [ ] **Phase 3:** Mermaid.js / Markdown export, history drawer & Multi-Paper Lineage comparison
- [ ] **Phase 4:** Docker Compose setup, demo GIF & open-source release

---

## Contributing

Contributions, bug reports, and feature ideas are welcome! Feel free to open an issue or submit a pull request—check `AGENTS.md` and `PROJECT_PLAN.md` for architecture conventions and verification steps before opening a PR.

## License

Licensed under the [MIT License](LICENSE).