"""Unit tests for backend/app/cache.py using pytest tmp_path."""

import sqlite3
from contextlib import closing
from pathlib import Path

from app.cache import (
    count_cached_graphs,
    delete_cached_graph,
    delete_cached_graph_by_hash,
    get_cached_graph,
    get_cached_graph_by_hash,
    get_cached_graph_by_id,
    init_cache,
    list_papers,
    set_cached_graph,
)
from app.schemas import EdgeRelation, NodeType, PaperEdge, PaperGraph, PaperNode


def _make_graph(
    *,
    arxiv_id: str = "1706.03762",
    arxiv_version: str | None = "v7",
    content_hash: str = "a" * 64,
) -> PaperGraph:
    """Create a sample PaperGraph for SQLite cache tests."""
    return PaperGraph(
        arxiv_id=arxiv_id,
        arxiv_version=arxiv_version,
        content_hash=content_hash,
        title="Attention Is All You Need",
        authors=["Ashish Vaswani"],
        published="2017-06-12",
        abstract="Transformer architecture paper.",
        nodes=[
            PaperNode(
                id="transformer",
                label="Transformer",
                type=NodeType.METHODOLOGY,
                summary="Attention-only sequence model.",
                source_quote="We propose the Transformer",
                page_number=1,
                quote_verified=True,
            ),
            PaperNode(
                id="wmt14",
                label="WMT 2014",
                type=NodeType.DATASET,
                summary="Machine translation dataset.",
                page_number=7,
                quote_verified=False,
            ),
        ],
        edges=[
            PaperEdge(
                source="transformer",
                target="wmt14",
                relation=EdgeRelation.EVALUATED_ON,
                label="evaluated on",
            ),
        ],
    )


def test_init_enables_wal_and_round_trips_graph(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "papergraph.db"
    init_cache(db_path)

    with closing(sqlite3.connect(db_path)) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert mode.lower() == "wal"

    graph = _make_graph()
    assert get_cached_graph("1706.03762", "v7", "a" * 64, db_path) is None

    set_cached_graph(graph, db_path)
    loaded = get_cached_graph("1706.03762", "v7", "a" * 64, db_path)
    assert loaded == graph
    assert count_cached_graphs(db_path) == 1


def test_version_and_hash_invalidation(tmp_path: Path) -> None:
    db_path = tmp_path / "papergraph.db"
    graph = _make_graph(arxiv_version="v1", content_hash="a" * 64)
    set_cached_graph(graph, db_path)

    assert get_cached_graph("1706.03762", "v2", "a" * 64, db_path) is None
    assert get_cached_graph("1706.03762", "v1", "b" * 64, db_path) is None
    assert get_cached_graph("1706.03762", "v1", "a" * 64, db_path) == graph

    deleted = delete_cached_graph("1706.03762", db_path)
    assert deleted == 1
    assert count_cached_graphs(db_path) == 0


def test_corrupt_cached_json_returns_none(tmp_path: Path) -> None:
    db_path = tmp_path / "papergraph.db"
    init_cache(db_path)

    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(
            """
            INSERT INTO paper_graphs (
                arxiv_id, arxiv_version, content_hash, graph_json, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            ("1706.03762", "v7", "c" * 64, "{not-valid-json", "2027-01-01T00:00:00Z"),
        )

    assert get_cached_graph("1706.03762", "v7", "c" * 64, db_path) is None


def test_get_cached_graph_by_id_lookup(tmp_path: Path) -> None:
    db_path = tmp_path / "papergraph.db"
    graph = _make_graph(
        arxiv_id="1706.03762", arxiv_version="v7", content_hash="d" * 64
    )
    set_cached_graph(graph, db_path)

    assert get_cached_graph_by_id("1706.03762", "v7", db_path) == graph
    assert get_cached_graph_by_id("1706.03762", None, db_path) == graph
    assert get_cached_graph_by_id("1706.03762", "v1", db_path) is None
    assert get_cached_graph_by_id("9999.99999", None, db_path) is None


def test_list_get_and_delete_by_hash(tmp_path: Path) -> None:
    db_path = tmp_path / "papergraph.db"
    arxiv_graph = _make_graph(
        arxiv_id="1706.03762", arxiv_version="v7", content_hash="e" * 64
    )
    upload_graph = _make_graph(
        arxiv_id="deadbeef1234", arxiv_version="upload", content_hash="f" * 64
    ).model_copy(update={"title": "Uploaded Paper"})

    set_cached_graph(arxiv_graph, db_path)
    set_cached_graph(upload_graph, db_path)

    # Inject a corrupt row that list_papers must skip safely
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(
            """
            INSERT INTO paper_graphs (
                arxiv_id, arxiv_version, content_hash, graph_json, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            ("bad_id", "v1", "1" * 64, "{broken", "2027-01-02T00:00:00+00:00"),
        )

    items = list_papers(limit=10, db_path=db_path)
    assert len(items) == 2  # noqa: PLR2004
    assert items[0].content_hash == "f" * 64
    assert items[0].source_type == "upload"
    assert items[0].title == "Uploaded Paper"
    assert items[0].node_count == 2  # noqa: PLR2004
    assert items[0].edge_count == 1
    assert items[1].content_hash == "e" * 64
    assert items[1].source_type == "arxiv"

    assert get_cached_graph_by_hash("f" * 64, db_path) == upload_graph
    assert get_cached_graph_by_hash("0" * 64, db_path) is None

    assert delete_cached_graph_by_hash("f" * 64, db_path) == 1
    assert delete_cached_graph_by_hash("f" * 64, db_path) == 0
    assert get_cached_graph_by_hash("f" * 64, db_path) is None
