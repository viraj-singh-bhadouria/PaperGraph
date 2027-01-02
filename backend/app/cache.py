"""SQLite WAL-mode cache keyed by (arxiv_id, arxiv_version, content_hash)."""

import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from app import config
from app.schemas import PaperGraph, PaperHistoryItem

logger = logging.getLogger(__name__)

_SQLITE_TIMEOUT_SECONDS = 10.0

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS paper_graphs (
    arxiv_id TEXT NOT NULL,
    arxiv_version TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    graph_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (arxiv_id, arxiv_version, content_hash)
)
"""

_SELECT_GRAPH_SQL = """
SELECT graph_json
FROM paper_graphs
WHERE arxiv_id = ? AND arxiv_version = ? AND content_hash = ?
"""

_SELECT_BY_ID_VERSION_SQL = """
SELECT graph_json
FROM paper_graphs
WHERE arxiv_id = ? AND arxiv_version = ?
ORDER BY created_at DESC
LIMIT 1
"""

_SELECT_LATEST_BY_ID_SQL = """
SELECT graph_json
FROM paper_graphs
WHERE arxiv_id = ?
ORDER BY created_at DESC
LIMIT 1
"""

_SELECT_BY_HASH_SQL = """
SELECT graph_json
FROM paper_graphs
WHERE content_hash = ?
ORDER BY created_at DESC
LIMIT 1
"""

_SELECT_HISTORY_SQL = """
SELECT arxiv_id, arxiv_version, content_hash, graph_json, created_at
FROM paper_graphs
ORDER BY created_at DESC
LIMIT ?
"""

_DELETE_BY_HASH_SQL = """
DELETE FROM paper_graphs
WHERE content_hash = ?
"""

_UPSERT_GRAPH_SQL = """
INSERT OR REPLACE INTO paper_graphs (
    arxiv_id,
    arxiv_version,
    content_hash,
    graph_json,
    created_at
)
VALUES (?, ?, ?, ?, ?)
"""

_DELETE_BY_ID_SQL = """
DELETE FROM paper_graphs
WHERE arxiv_id = ?
"""

_COUNT_GRAPHS_SQL = "SELECT COUNT(*) FROM paper_graphs"


def _resolve_db_path(db_path: Path | str | None) -> Path:
    """Resolve the configured SQLite database path and ensure its parent exists."""
    target = Path(db_path if db_path is not None else config.CACHE_DB_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _normalize_version(arxiv_version: str | None) -> str:
    """Normalize nullable version tags so composite primary keys stay unique."""
    return (arxiv_version or "").strip()


def _connect(db_path: Path | str | None) -> sqlite3.Connection:
    """Open a SQLite connection configured with WAL mode and NORMAL sync."""
    resolved = _resolve_db_path(db_path)
    conn = sqlite3.connect(resolved, timeout=_SQLITE_TIMEOUT_SECONDS)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_cache(db_path: Path | str | None = None) -> None:
    """Initialize the SQLite WAL cache database and schema."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)


def _parse_cached_row(
    row: tuple[str] | None,
    cache_label: str,
) -> PaperGraph | None:
    """Validate serialized cached JSON row, returning None on miss or corruption."""
    if row is None:
        return None
    try:
        return PaperGraph.model_validate_json(row[0])
    except (ValidationError, ValueError) as exc:
        logger.warning("Corrupt cached JSON for %s: %s", cache_label, exc)
        return None


def get_cached_graph(
    arxiv_id: str,
    arxiv_version: str | None,
    content_hash: str,
    db_path: Path | str | None = None,
) -> PaperGraph | None:
    """Fetch a cached PaperGraph by versioned key, or None on miss/corrupt JSON."""
    version_key = _normalize_version(arxiv_version)
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        row = conn.execute(
            _SELECT_GRAPH_SQL,
            (arxiv_id, version_key, content_hash),
        ).fetchone()

    return _parse_cached_row(row, f"({arxiv_id}, {version_key}, {content_hash[:12]})")


def get_cached_graph_by_id(
    arxiv_id: str,
    arxiv_version: str | None = None,
    db_path: Path | str | None = None,
) -> PaperGraph | None:
    """Fetch cached PaperGraph by (arxiv_id, arxiv_version) before PDF download."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        if arxiv_version is not None:
            version_key = _normalize_version(arxiv_version)
            row = conn.execute(
                _SELECT_BY_ID_VERSION_SQL,
                (arxiv_id, version_key),
            ).fetchone()
            label = f"({arxiv_id}, {version_key})"
        else:
            row = conn.execute(_SELECT_LATEST_BY_ID_SQL, (arxiv_id,)).fetchone()
            label = f"({arxiv_id}, latest)"

    return _parse_cached_row(row, label)


def set_cached_graph(
    graph: PaperGraph,
    db_path: Path | str | None = None,
) -> None:
    """Insert or replace a PaperGraph entry keyed by ID, version, and hash."""
    version_key = _normalize_version(graph.arxiv_version)
    created_at = datetime.now(UTC).isoformat()
    serialized = graph.model_dump_json()

    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        conn.execute(
            _UPSERT_GRAPH_SQL,
            (
                graph.arxiv_id,
                version_key,
                graph.content_hash,
                serialized,
                created_at,
            ),
        )


def get_cached_graph_by_hash(
    content_hash: str,
    db_path: Path | str | None = None,
) -> PaperGraph | None:
    """Fetch a cached PaperGraph directly by its SHA-256 content hash."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        row = conn.execute(_SELECT_BY_HASH_SQL, (content_hash,)).fetchone()
    return _parse_cached_row(row, f"(hash={content_hash[:12]})")


def list_papers(
    limit: int = 50,
    db_path: Path | str | None = None,
) -> list[PaperHistoryItem]:
    """Return summary metadata for recent cached papers, newest first."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        rows = conn.execute(_SELECT_HISTORY_SQL, (limit,)).fetchall()

    items: list[PaperHistoryItem] = []
    for arxiv_id, arxiv_version, content_hash, raw_json, created_at in rows:
        try:
            graph = PaperGraph.model_validate_json(raw_json)
        except (ValidationError, ValueError) as exc:
            logger.warning(
                "Skipping corrupt cached paper %s in history: %s",
                str(content_hash)[:12],
                exc,
            )
            continue

        version_value = arxiv_version or None
        source_type = "upload" if version_value == "upload" else "arxiv"
        items.append(
            PaperHistoryItem(
                arxiv_id=arxiv_id,
                arxiv_version=version_value,
                content_hash=content_hash,
                title=graph.title or arxiv_id,
                source_type=source_type,
                node_count=len(graph.nodes),
                edge_count=len(graph.edges),
                created_at=created_at,
            )
        )
    return items


def delete_cached_graph_by_hash(
    content_hash: str,
    db_path: Path | str | None = None,
) -> int:
    """Delete cached entries matching content_hash and return deleted row count."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        cursor = conn.execute(_DELETE_BY_HASH_SQL, (content_hash,))
        return cursor.rowcount


def delete_cached_graph(
    arxiv_id: str,
    db_path: Path | str | None = None,
) -> int:
    """Delete all cached entries matching arxiv_id and return deleted row count."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        cursor = conn.execute(_DELETE_BY_ID_SQL, (arxiv_id,))
        return cursor.rowcount


def count_cached_graphs(db_path: Path | str | None = None) -> int:
    """Return total number of cached PaperGraph entries."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(_CREATE_TABLE_SQL)
        row = conn.execute(_COUNT_GRAPHS_SQL).fetchone()
        return int(row[0]) if row is not None else 0
