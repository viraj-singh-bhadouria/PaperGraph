\# PaperGraph — Master Project Plan (6-Week Hardened Roadmap)



\## 1. Vision \& Scope

\*\*PaperGraph\*\* is an open-source, full-stack AI research paper synthesizer built for researchers, students, and engineers. Users paste an \*\*arXiv URL/ID\*\* or \*\*upload a PDF\*\*, and PaperGraph extracts the paper's structural backbone—problems, methodologies, mathematical equations, datasets, metrics, and limitations—into a grounded, interactive knowledge graph with page citations and verified source quotes.



\### Core Reliability \& Security Principles

1\. \*\*Column-Safe Reading:\*\* Two-column academic PDFs (IEEE, ACM, NeurIPS, CVPR) are parsed with full-width block detection so titles, abstracts, and wide tables stay intact while narrow blocks read left-column before right-column.

2\. \*\*Grounded Claims:\*\* Every node carries a `page\_number` and a `quote\_verified` boolean checked against hyphen-normalized PDF text—never blindly trusting LLM-generated quotes.

3\. \*\*Version-Aware Caching:\*\* arXiv revisions (`v1` vs `v3`) and PDF SHA-256 content hashes are tracked in SQLite (WAL mode) so updated papers never serve stale graphs.

4\. \*\*Honest Lineage:\*\* Cross-paper edges (`outperforms`, `mitigates`, `extends`) are only drawn when supported by shared datasets, metrics, or explicit text references.

5\. \*\*Security by Default:\*\* Strict upload size limits (`MAX\_UPLOAD\_MB`), `%PDF-` magic header validation, server-side canonical arXiv URL construction (SSRF prevention), HTTP timeouts, and XML prompt delimiters (`<paper\_text>...</paper\_text>`) to isolate untrusted PDF content.

6\. \*\*Zero Hardcoding:\*\* All API keys, model names, limits, timeouts, DB paths, and CORS origins live strictly in `backend/app/config.py` / `.env`, and the frontend reads `NEXT\_PUBLIC\_API\_URL`.



\---



\## 2. Updated Data Contracts (`backend/app/schemas.py`)

Keep the Pydantic schema flat for reliable Gemini structured outputs:



\- \*\*`NodeType` (Enum):\*\* `problem`, `methodology`, `dataset`, `metric`, `limitation`, `equation`

\- \*\*`EdgeRelation` (Enum):\*\* `uses`, `solves`, `outperforms`, `evaluated\_on`, `mitigates`, `extends`

\- \*\*`PaperNode`:\*\*

&#x20; - `id: str` — unique `snake\_case` identifier

&#x20; - `label: str` — concise display title (2–5 words)

&#x20; - `type: NodeType`

&#x20; - `summary: str` — 1–2 sentence explanation

&#x20; - `latex: str | None` — key LaTeX equation without `$$` wrappers

&#x20; - `source\_quote: str | None` — brief verbatim quote or section reference

&#x20; - `page\_number: int | None` — 1-indexed PDF page where this concept appears

&#x20; - `quote\_verified: bool = False` — set server-side via normalized substring/overlap check against extracted PDF text

\- \*\*`PaperEdge`:\*\*

&#x20; - `source: str` — valid `PaperNode.id`

&#x20; - `target: str` — valid `PaperNode.id`

&#x20; - `relation: EdgeRelation`

&#x20; - `label: str` — concise 1–3 word label

\- \*\*`PaperGraph`:\*\*

&#x20; - `arxiv\_id: str` — canonical ID (or SHA-256 short hash for uploaded PDFs)

&#x20; - `arxiv\_version: str | None` — e.g. `"v7"` (or `"upload"` for direct PDFs)

&#x20; - `content\_hash: str` — SHA-256 of PDF bytes

&#x20; - `title: str`

&#x20; - `authors: list\[str]`

&#x20; - `published: str`

&#x20; - `abstract: str`

&#x20; - `nodes: list\[PaperNode]`

&#x20; - `edges: list\[PaperEdge]`



\---



\## 3. 6-Week Phased Execution Roadmap



\### Week 1: Backend Foundations \& Hardened Extraction (No AI Yet)

\*Goal: Pull real arXiv papers and uploaded PDFs safely, preserve column and full-width reading order, inject page markers, and pass unit tests before spending API tokens.\*



\- \*\*Sprint 1.1 — Environment, Config \& Schemas\*\*

&#x20; - Set up `backend/.venv`, install `fastapi`, `uvicorn\[standard]`, `pydantic`, `arxiv`, `pymupdf`, `google-genai`, `httpx`, `python-dotenv`, `python-multipart`, `pytest`.

&#x20; - Create `backend/.env.example` and `backend/app/config.py` (`GEMINI\_API\_KEY`, `GEMINI\_MODEL`, `MAX\_CHARS = 30000`, `MAX\_UPLOAD\_MB = 15`, `HTTP\_TIMEOUT\_SECONDS = 20`, `CACHE\_DB\_PATH`, `ALLOWED\_ORIGINS`).

&#x20; - Implement `backend/app/schemas.py` with `page\_number`, `quote\_verified`, `arxiv\_version`, and `content\_hash`.

\- \*\*Sprint 1.2 — Column-Safe \& Secure `extractor.py`\*\*

&#x20; - `parse\_arxiv\_id(raw\_input: str)`: handle `abs/`, `pdf/`, version tags (`v2`), and bare IDs (`1706.03762`). Construct download URL strictly server-side from the canonical validated ID (`https://arxiv.org/pdf/{canonical\_id}.pdf`) with `httpx` timeout (`HTTP\_TIMEOUT\_SECONDS`)—never fetch arbitrary user URLs.

&#x20; - `validate\_pdf\_bytes(pdf\_bytes: bytes)`: enforce `MAX\_UPLOAD\_MB` ceiling and verify the `%PDF-` magic header before parsing.

&#x20; - `extract\_text\_column\_safe(pdf\_bytes: bytes)`: open in memory via `fitz.open(stream=pdf\_bytes, filetype="pdf")`; detect \*\*full-width blocks\*\* (width > 60% of page width) first so titles, abstracts, and wide tables stay intact, then sort narrow blocks left-column before right-column between them. Inject explicit `\[\[PAGE N]]` markers.

&#x20; - `strip\_references\_and\_appendices(text: str)`: case-insensitive section-heading detection (`References`, `Bibliography`, `Appendix`) without cutting off `Limitations` or `Conclusion`.

&#x20; - `fetch\_arxiv\_paper()` and `extract\_uploaded\_pdf()` returning text + metadata + `content\_hash` + `arxiv\_version`.

\- \*\*Sprint 1.3 — Unit Tests (`tests/test\_extractor.py`)\*\*

&#x20; - Test URL regex variants, SSRF rejection on arbitrary URLs, version parsing, oversized/`non-PDF` header rejection, full-width-aware column sorting, heading-safe bibliography stripping, and `\[\[PAGE N]]` marker preservation.

&#x20; - \*Exit check:\* `pytest` passes 100%.



\### Week 2: AI Graph Builder, Verification \& Versioned WAL Cache

\*Goal: Produce grounded, sanitized graphs, defend against prompt injection and timeouts, and cache safely in SQLite.\*



\- \*\*Sprint 2.1 — `graph\_builder.py` (Prompt Isolation \& Structured Outputs)\*\*

&#x20; - Isolate `google-genai` client and system prompt completely inside `graph\_builder.py`.

&#x20; - Wrap extracted PDF text inside explicit `<paper\_text>...</paper\_text>` XML delimiters so untrusted document text cannot override system instructions.

&#x20; - Pass `response\_schema=PaperGraph` and instruct the model to \*"extract the core structural backbone (typically 8–12 nodes, fewer for short notes)"\* with short 1–3 word edge labels and `page\_number` read from `\[\[PAGE N]]` markers.

&#x20; - Handle Gemini timeouts and API errors cleanly, returning `504` / `502` instead of hanging.

\- \*\*Sprint 2.2 — `sanitize\_graph()` \& Hyphen-Safe `verify\_quotes()`\*\*

&#x20; - Remove self-loops (`source == target`), duplicate `(source, target, relation)` tuples, and dangling edges referencing missing node IDs.

&#x20; - Implement `verify\_quotes(graph, extracted\_text)`: normalize \*\*both\*\* PDF text and quote—strip hyphenated line breaks (`-\\s+` → `""`), collapse whitespace, lowercase, and strip punctuation—before checking substring/overlap match. Set `quote\_verified = True/False`.

&#x20; - Manually inspect outputs on 3 distinct papers (\*Attention Is All You Need\*, \*LoRA\*, and a non-math survey paper).

\- \*\*Sprint 2.3 — Versioned SQLite WAL Cache (`cache.py`) \& FastAPI (`main.py`)\*\*

&#x20; - Create `data/papergraph.db` with `PRAGMA journal\_mode=WAL;` and `timeout=10.0`, keyed by `(arxiv\_id, arxiv\_version, content\_hash)`.

&#x20; - Endpoints: `GET /health`, `POST /api/analyze`, `POST /api/analyze/upload`, `GET /api/papers`, `GET /api/papers/{id}`, `DELETE /api/papers/{id}`.

&#x20; - Read CORS origins strictly from `ALLOWED\_ORIGINS` in `config.py` (defaulting to `http://localhost:3000` and `http://127.0.0.1:3000`).

&#x20; - Write `tests/test\_sanitizer.py` covering dangling edges, duplicates, self-loops, and hyphen/ligature-normalized quote verification. Verify all routes in `/docs`.



\### Week 3: Frontend Shell, Types \& Memoized Graph Layout

\*Goal: Scaffold Next.js cleanly with SSR safety, memoized layout, and non-overlapping graphs.\*



\- \*\*Sprint 3.1 — Scaffold \& Type Parity\*\*

&#x20; - Initialize Next.js (App Router, TypeScript strict, Tailwind CSS) in `/frontend`.

&#x20; - Install `@xyflow/react`, `@dagrejs/dagre`, `@types/dagre`, `katex`, `react-katex`, `@types/react-katex`, `lucide-react`.

&#x20; - Mirror `schemas.py` exactly in `frontend/src/types/graph.ts`.

&#x20; - Create `frontend/.env.local.example` (`NEXT\_PUBLIC\_API\_URL=http://localhost:8000`) and `frontend/src/lib/api.ts` reading strictly from `process.env.NEXT\_PUBLIC\_API\_URL`.

\- \*\*Sprint 3.2 — Memoized `dagre` Layout Engine (`src/lib/layout.ts`)\*\*

&#x20; - Support \*\*Top-to-Bottom (`TB`)\*\* and \*\*Left-to-Right (`LR`)\*\* layouts with generous `nodesep` / `ranksep` spacing so edge labels and occasional cycles stay legible.

&#x20; - Memoize layout via `useMemo` keyed strictly on `paper.arxiv\_id + direction` (never on `selectedNodeId`) to avoid lag on node selection.

\- \*\*Sprint 3.3 — `CustomNode.tsx` \& `GraphCanvas.tsx`\*\*

&#x20; - Mark `GraphCanvas.tsx` with `'use client'` and ensure explicit parent height (`h-full` / `h-screen`) to avoid React Flow SSR/hydration warnings.

&#x20; - Color-coded cards per `NodeType` (Amber, Blue, Violet, Emerald, Cyan, Rose) with `lucide-react` icons; give `methodology` nodes stronger visual weight.

&#x20; - Wire `<Background/>`, `<Controls/>`, `<MiniMap/>`, `TB`/`LR` toggle, and `fitView`.



\### Week 4: Inspector Panel, Grounding Badges \& Staged UX

\*Goal: Make every claim auditable, eliminate silent failures, and give clear feedback during 6–12s runs.\*



\- \*\*Sprint 4.1 — `UrlInputBar.tsx` (URL + Drag-and-Drop PDF)\*\*

&#x20; - Paste arXiv URL/ID or drag-and-drop a local PDF (with client-side 15 MB / `.pdf` pre-check), plus 3 clickable sample chips (\*Attention Is All You Need\*, \*LoRA\*, \*ResNet\*).

\- \*\*Sprint 4.2 — `PaperSidebar.tsx` \& Safe `KaTeX`\*\*

&#x20; - Show type badge, summary, \*\*`p. N` page citation\*\*, and a subtle \*\*`Verified Quote` / `Unverified` badge\*\* beside `source\_quote`.

&#x20; - Wrap `KaTeX` with `throwOnError={false}` and a clean monospace fallback labeled `"Raw equation (render failed)"`.

&#x20; - When no node is selected, display paper title, authors, `arxiv\_version`, abstract, and node/edge counts.

\- \*\*Sprint 4.3 — Staged Loading \& Error States\*\*

&#x20; - Display a multi-step loading progression (\*"Fetching PDF → Extracting text → Building knowledge graph..."\*) instead of a static spinner.

&#x20; - Clear inline banners for missing `GEMINI\_API\_KEY`, invalid URLs, oversized/corrupted PDFs, rate limits (`429`), gateway timeouts (`504`), and backend offline states.



\### Week 5: Differentiation Features (History, Safe Exports \& Honest Lineage)

\*Goal: Ship features researchers actually use and share.\*



\- \*\*Sprint 5.1 — `PaperListDrawer.tsx` (History)\*\*

&#x20; - Slide-out drawer listing cached papers by \*\*paper title\*\* (with version tags and upload indicator—never raw hashes) for instant switching and deletion.

\- \*\*Sprint 5.2 — `ExportModal.tsx` (`src/lib/exporters.ts`)\*\*

&#x20; - \*\*Mermaid.js\*\* (`flowchart TD`) copy-to-clipboard exporter that escapes/sanitizes labels (`\["..."]`, stripping nested quotes, brackets, and newlines) so output never breaks in GitHub/Notion.

&#x20; - \*\*Markdown\*\* Obsidian/Notion study note exporter including metadata, page refs, equations, and embedded Mermaid block.

\- \*\*Sprint 5.3 — Honest Multi-Paper Lineage (`lineage\_builder.py`)\*\*

&#x20; - `POST /api/lineage` accepts 2–3 cached papers and passes their \*\*metric nodes, limitation nodes, datasets, and abstracts\*\* (not just compressed labels) to Gemini inside `<paper\_text>` delimiters.

&#x20; - Strict prompt rule: only draw `outperforms` when both papers report metrics on the same dataset or explicitly compare against each other.

&#x20; - Render each paper inside a subtle React Flow group container with dashed cross-paper edges.



\### Week 6: Packaging, Fresh-Clone Test \& Launch

\*Goal: Production polish, reproducibility, and LinkedIn release.\*



\- \*\*Sprint 6.1 — Docker \& Fresh-Clone Verification\*\*

&#x20; - Add `backend/Dockerfile`, `frontend/Dockerfile`, and root `docker-compose.yml`.

&#x20; - Clone into a fresh folder on Windows and verify every step in `README.md` works end-to-end with zero manual edits.

\- \*\*Sprint 6.2 — README \& Demo Media\*\*

&#x20; - Add real screenshots, a 30–45s 1080p/60fps demo video/GIF, and a "Good First Issues" section.

\- \*\*Sprint 6.3 — LinkedIn Launch\*\*

&#x20; - Share the engineering story behind PaperGraph: full-width-aware column-safe PDF extraction, quote verification, prompt isolation, structured outputs, edge sanitization, and memoized `dagre` layout.

