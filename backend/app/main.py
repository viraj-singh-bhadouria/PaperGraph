"""FastAPI application entrypoint and routes for PaperGraph."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, TypeVar

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import config
from app.cache import (
    delete_cached_graph_by_hash,
    get_cached_graph,
    get_cached_graph_by_hash,
    get_cached_graph_by_id,
    init_cache,
    list_papers,
    set_cached_graph,
)
from app.extractor import (
    PaperPayload,
    extract_uploaded_pdf,
    fetch_arxiv_paper,
    parse_arxiv_id,
)
from app.graph_builder import MissingApiKeyError, build_paper_graph
from app.schemas import PaperGraph, PaperHistoryItem

logger = logging.getLogger(__name__)

_UPLOAD_CHUNK_SIZE = 64 * 1024
_T = TypeVar("_T")


class _PayloadTooLargeError(Exception):
    """Raised when an uploaded PDF exceeds MAX_UPLOAD_BYTES."""


class HealthResponse(BaseModel):
    """Response payload for the service health endpoint."""

    status: str


class DeletePaperResponse(BaseModel):
    """Response payload returned after deleting a cached paper entry."""

    status: str
    content_hash: str


class ArxivAnalyzeRequest(BaseModel):
    """Request payload for synthesizing an arXiv paper by URL or identifier."""

    arxiv_input: str = Field(..., min_length=1, description="arXiv URL or paper ID")
    force_refresh: bool = Field(
        default=False,
        description="Bypass the local cache and regenerate the knowledge graph",
    )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite WAL cache on application startup."""
    init_cache()
    yield


app = FastAPI(
    title="PaperGraph API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _run_with_http_errors(fn: Callable[[], _T]) -> _T:
    """Execute a synchronous pipeline call and map domain errors to HTTP statuses."""
    try:
        return fn()
    except _PayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except MissingApiKeyError as exc:
        logger.error("Gemini API key is missing in server configuration.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server AI configuration is missing.",
        ) from exc
    except TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


def _resolve_or_build_graph(
    paper_data: PaperPayload,
    *,
    force_refresh: bool,
    started_at: float | None = None,
) -> PaperGraph:
    """Return a cached graph when available, otherwise build and cache a new one."""
    t0 = started_at if started_at is not None else time.perf_counter()
    if not force_refresh:
        cached = get_cached_graph(
            paper_data["arxiv_id"],
            paper_data["arxiv_version"],
            paper_data["content_hash"],
        )
        if cached is not None:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "CACHE HIT arxiv_id=%s elapsed_ms=%.1f",
                cached.arxiv_id,
                elapsed_ms,
            )
            return cached

    graph = build_paper_graph(dict(paper_data))
    if not graph.nodes:
        raise RuntimeError(
            "Knowledge graph generation returned 0 nodes; refusing to cache "
            "an empty graph."
        )
    set_cached_graph(graph)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    logger.info(
        "CACHE MISS arxiv_id=%s elapsed_ms=%.1f",
        graph.arxiv_id,
        elapsed_ms,
    )
    return graph


async def _read_upload_bounded(file: UploadFile, max_bytes: int) -> bytes:
    """Stream an uploaded file in chunks while enforcing a hard byte ceiling."""
    buffer = bytearray()
    try:
        while True:
            chunk = await file.read(_UPLOAD_CHUNK_SIZE)
            if not chunk:
                break
            buffer.extend(chunk)
            if len(buffer) > max_bytes:
                raise _PayloadTooLargeError(
                    f"Uploaded PDF exceeds maximum allowed size of "
                    f"{config.MAX_UPLOAD_MB} MB."
                )
        return bytes(buffer)
    finally:
        await file.close()


@app.get("/api/health")
def health_check() -> HealthResponse:
    """Return service liveness status."""
    return HealthResponse(status="ok")


@app.get("/api/papers")
def get_paper_history(
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[PaperHistoryItem]:
    """List recent cached papers ordered newest first."""
    return list_papers(limit=limit)


@app.get("/api/papers/{content_hash}")
def get_cached_paper(content_hash: str) -> PaperGraph:
    """Fetch a full cached PaperGraph directly by its content hash."""
    cleaned_hash = content_hash.strip()
    if not cleaned_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Content hash cannot be empty.",
        )
    graph = get_cached_graph_by_hash(cleaned_hash)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cached paper not found.",
        )
    return graph


@app.delete("/api/papers/{content_hash}")
def delete_cached_paper(content_hash: str) -> DeletePaperResponse:
    """Delete a cached PaperGraph entry by its content hash."""
    cleaned_hash = content_hash.strip()
    if not cleaned_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Content hash cannot be empty.",
        )
    deleted_count = delete_cached_graph_by_hash(cleaned_hash)
    if deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cached paper not found.",
        )
    return DeletePaperResponse(status="deleted", content_hash=cleaned_hash)


@app.post("/api/paper/arxiv")
def analyze_arxiv_paper(payload: ArxivAnalyzeRequest) -> PaperGraph:
    """Fetch, extract, and synthesize a PaperGraph from an arXiv URL or ID."""

    def _process() -> PaperGraph:
        started_at = time.perf_counter()
        canonical_id, requested_version = parse_arxiv_id(payload.arxiv_input)

        if not payload.force_refresh:
            cached = get_cached_graph_by_id(canonical_id, requested_version)
            if cached is not None:
                elapsed_ms = (time.perf_counter() - started_at) * 1000.0
                logger.info(
                    "CACHE HIT arxiv_id=%s elapsed_ms=%.1f",
                    cached.arxiv_id,
                    elapsed_ms,
                )
                return cached

        paper_data = fetch_arxiv_paper(payload.arxiv_input)
        return _resolve_or_build_graph(
            paper_data,
            force_refresh=payload.force_refresh,
            started_at=started_at,
        )

    return _run_with_http_errors(_process)


@app.post("/api/paper/upload")
async def analyze_uploaded_pdf(
    file: Annotated[UploadFile, File(description="PDF file to analyze")],
    force_refresh: Annotated[bool, Form()] = False,
) -> PaperGraph:
    """Validate, extract, and synthesize a PaperGraph from an uploaded PDF."""
    try:
        pdf_bytes = await _read_upload_bounded(file, config.MAX_UPLOAD_BYTES)
    except _PayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc

    def _process() -> PaperGraph:
        paper_data = extract_uploaded_pdf(pdf_bytes, file.filename or "")
        return _resolve_or_build_graph(paper_data, force_refresh=force_refresh)

    return await asyncio.to_thread(_run_with_http_errors, _process)
