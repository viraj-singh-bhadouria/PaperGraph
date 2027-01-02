"""API route tests for backend/app/main.py using FastAPI TestClient."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.graph_builder import MissingApiKeyError
from app.schemas import (
    EdgeRelation,
    NodeType,
    PaperEdge,
    PaperGraph,
    PaperHistoryItem,
    PaperNode,
)


def _sample_payload() -> dict[str, Any]:
    """Return a deterministic extractor-shaped PaperPayload dictionary."""
    return {
        "arxiv_id": "1706.03762",
        "arxiv_version": "v7",
        "content_hash": "a" * 64,
        "title": "Attention Is All You Need",
        "authors": ["Ashish Vaswani"],
        "published": "2017-06-12",
        "abstract": "Transformer sequence modeling architecture.",
        "extracted_text": "[[PAGE 1]]\nWe propose the Transformer.",
    }


def _sample_graph(title: str = "Attention Is All You Need") -> PaperGraph:
    """Return a valid PaperGraph fixture."""
    return PaperGraph(
        arxiv_id="1706.03762",
        arxiv_version="v7",
        content_hash="a" * 64,
        title=title,
        authors=["Ashish Vaswani"],
        published="2017-06-12",
        abstract="Transformer sequence modeling architecture.",
        nodes=[
            PaperNode(
                id="transformer",
                label="Transformer",
                type=NodeType.METHODOLOGY,
                summary="Attention-only architecture.",
                source_quote="We propose the Transformer",
                page_number=1,
                quote_verified=True,
            ),
            PaperNode(
                id="wmt14",
                label="WMT 2014",
                type=NodeType.DATASET,
                summary="Translation benchmark.",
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
            )
        ],
    )


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Provide a TestClient with startup cache initialization stubbed out."""
    monkeypatch.setattr(main, "init_cache", lambda: None)
    return TestClient(main.app)


def test_health_check(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200  # noqa: PLR2004
    assert response.json() == {"status": "ok"}


class TestArxivEndpoint:
    def test_cache_miss_builds_and_persists_graph(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []
        built_graph = _sample_graph()

        def _fake_fetch(_raw_input: str) -> dict[str, Any]:
            calls.append("fetch")
            return _sample_payload()

        def _fake_get_cached(*_args: Any) -> PaperGraph | None:
            calls.append("get_cache")
            return None

        def _fake_build(_data: dict[str, Any]) -> PaperGraph:
            calls.append("build")
            return built_graph

        def _fake_set_cached(graph: PaperGraph) -> None:
            assert graph == built_graph
            calls.append("set_cache")

        def _fake_get_by_id(*_args: Any) -> PaperGraph | None:
            calls.append("get_by_id")
            return None

        monkeypatch.setattr(main, "get_cached_graph_by_id", _fake_get_by_id)
        monkeypatch.setattr(main, "fetch_arxiv_paper", _fake_fetch)
        monkeypatch.setattr(main, "get_cached_graph", _fake_get_cached)
        monkeypatch.setattr(main, "build_paper_graph", _fake_build)
        monkeypatch.setattr(main, "set_cached_graph", _fake_set_cached)

        response = client.post(
            "/api/paper/arxiv",
            json={"arxiv_input": "1706.03762"},
        )
        assert response.status_code == 200  # noqa: PLR2004
        assert PaperGraph.model_validate(response.json()) == built_graph
        assert calls == ["get_by_id", "fetch", "get_cache", "build", "set_cache"]

    def test_pre_download_cache_hit_skips_fetch_and_build(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cached_graph = _sample_graph(title="Cached Attention")

        monkeypatch.setattr(main, "get_cached_graph_by_id", lambda *_args: cached_graph)

        def _unexpected_fetch(_raw: str) -> dict[str, Any]:
            raise AssertionError("fetch_arxiv_paper should not run on cache hit")

        def _unexpected_build(_data: dict[str, Any]) -> PaperGraph:
            raise AssertionError("build_paper_graph should not run on cache hit")

        monkeypatch.setattr(main, "fetch_arxiv_paper", _unexpected_fetch)
        monkeypatch.setattr(main, "build_paper_graph", _unexpected_build)

        response = client.post(
            "/api/paper/arxiv",
            json={"arxiv_input": "1706.03762"},
        )
        assert response.status_code == 200  # noqa: PLR2004
        assert response.json()["title"] == "Cached Attention"

    def test_cache_hit_skips_build(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cached_graph = _sample_graph(title="Cached Attention")

        monkeypatch.setattr(main, "get_cached_graph_by_id", lambda *_args: None)
        monkeypatch.setattr(main, "fetch_arxiv_paper", lambda _raw: _sample_payload())
        monkeypatch.setattr(main, "get_cached_graph", lambda *_args: cached_graph)

        def _unexpected_build(_data: dict[str, Any]) -> PaperGraph:
            raise AssertionError("build_paper_graph should not run on cache hit")

        def _unexpected_set(_graph: PaperGraph) -> None:
            raise AssertionError("set_cached_graph should not run on cache hit")

        monkeypatch.setattr(main, "build_paper_graph", _unexpected_build)
        monkeypatch.setattr(main, "set_cached_graph", _unexpected_set)

        response = client.post(
            "/api/paper/arxiv",
            json={"arxiv_input": "1706.03762"},
        )
        assert response.status_code == 200  # noqa: PLR2004
        assert response.json()["title"] == "Cached Attention"

    def test_force_refresh_bypasses_cache(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cached_graph = _sample_graph(title="Stale Graph")
        fresh_graph = _sample_graph(title="Fresh Graph")
        cached_updates: list[PaperGraph] = []

        monkeypatch.setattr(main, "fetch_arxiv_paper", lambda _raw: _sample_payload())
        monkeypatch.setattr(main, "get_cached_graph", lambda *_args: cached_graph)
        monkeypatch.setattr(main, "build_paper_graph", lambda _data: fresh_graph)
        monkeypatch.setattr(main, "set_cached_graph", cached_updates.append)

        response = client.post(
            "/api/paper/arxiv",
            json={"arxiv_input": "1706.03762", "force_refresh": True},
        )
        assert response.status_code == 200  # noqa: PLR2004
        assert response.json()["title"] == "Fresh Graph"
        assert cached_updates == [fresh_graph]

    def test_zero_node_graph_returns_502_and_is_not_cached(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        empty_graph = _sample_graph().model_copy(update={"nodes": [], "edges": []})
        monkeypatch.setattr(main, "get_cached_graph_by_id", lambda *_args: None)
        monkeypatch.setattr(main, "fetch_arxiv_paper", lambda _raw: _sample_payload())
        monkeypatch.setattr(main, "get_cached_graph", lambda *_args: None)
        monkeypatch.setattr(main, "build_paper_graph", lambda _data: empty_graph)

        def _unexpected_set(_graph: PaperGraph) -> None:
            raise AssertionError("set_cached_graph must not persist a 0-node graph")

        monkeypatch.setattr(main, "set_cached_graph", _unexpected_set)

        response = client.post(
            "/api/paper/arxiv",
            json={"arxiv_input": "1706.03762"},
        )
        assert response.status_code == 502  # noqa: PLR2004
        assert "0 nodes" in response.json()["detail"]


class TestUploadEndpoint:
    def test_valid_pdf_upload_returns_paper_graph(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        expected_graph = _sample_graph()
        stored: list[PaperGraph] = []

        monkeypatch.setattr(
            main,
            "extract_uploaded_pdf",
            lambda _pdf_bytes, _filename: _sample_payload(),
        )
        monkeypatch.setattr(main, "get_cached_graph", lambda *_args: None)
        monkeypatch.setattr(main, "build_paper_graph", lambda _data: expected_graph)
        monkeypatch.setattr(main, "set_cached_graph", stored.append)

        response = client.post(
            "/api/paper/upload",
            files={"file": ("paper.pdf", b"%PDF-1.4\nbody", "application/pdf")},
        )
        assert response.status_code == 200  # noqa: PLR2004
        assert PaperGraph.model_validate(response.json()) == expected_graph
        assert stored == [expected_graph]

    def test_oversized_pdf_upload_returns_413(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 10)
        response = client.post(
            "/api/paper/upload",
            files={"file": ("huge.pdf", b"%PDF-1.4\n" + b"x" * 20, "application/pdf")},
        )
        assert response.status_code == 413  # noqa: PLR2004
        assert "exceeds" in response.json()["detail"].lower()


class TestErrorMappingMatrix:
    @pytest.mark.parametrize(
        ("exc", "expected_status", "forbidden_fragment"),
        [
            (ValueError("Invalid arXiv identifier"), 400, "Traceback"),
            (
                MissingApiKeyError("GEMINI_API_KEY=secret-123 missing"),
                500,
                "secret-123",
            ),
            (TimeoutError("Gemini API request timed out"), 504, "Traceback"),
            (RuntimeError("Upstream Gemini failure"), 502, "Traceback"),
        ],
    )
    def test_maps_exceptions_to_clean_http_statuses(
        self,
        client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        exc: Exception,
        expected_status: int,
        forbidden_fragment: str,
    ) -> None:
        def _raise_exc(_raw_input: str) -> dict[str, Any]:
            raise exc

        monkeypatch.setattr(main, "parse_arxiv_id", lambda raw: (raw, None))
        monkeypatch.setattr(main, "get_cached_graph_by_id", lambda *_args: None)
        monkeypatch.setattr(main, "fetch_arxiv_paper", _raise_exc)

        response = client.post(
            "/api/paper/arxiv",
            json={"arxiv_input": "1706.03762"},
        )
        assert response.status_code == expected_status
        detail = response.json()["detail"]
        assert detail
        assert forbidden_fragment not in detail
        assert "Traceback" not in detail


class TestHistoryEndpoints:
    def test_list_papers_returns_history_items(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        item = PaperHistoryItem(
            arxiv_id="1706.03762",
            arxiv_version="v7",
            content_hash="a" * 64,
            title="Attention Is All You Need",
            source_type="arxiv",
            node_count=2,
            edge_count=1,
            created_at="2027-01-02T00:00:00+00:00",
        )
        monkeypatch.setattr(main, "list_papers", lambda limit=50: [item][:limit])

        response = client.get("/api/papers")
        assert response.status_code == 200  # noqa: PLR2004
        body = response.json()
        assert len(body) == 1
        assert body[0]["title"] == "Attention Is All You Need"
        assert body[0]["source_type"] == "arxiv"

    def test_get_cached_paper_returns_graph_or_404(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sample = _sample_graph()
        monkeypatch.setattr(
            main,
            "get_cached_graph_by_hash",
            lambda h: sample if h == "a" * 64 else None,
        )

        ok_resp = client.get(f"/api/papers/{'a' * 64}")
        assert ok_resp.status_code == 200  # noqa: PLR2004
        assert PaperGraph.model_validate(ok_resp.json()) == sample

        miss_resp = client.get(f"/api/papers/{'b' * 64}")
        assert miss_resp.status_code == 404  # noqa: PLR2004

    def test_delete_cached_paper_returns_status_or_404(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            main,
            "delete_cached_graph_by_hash",
            lambda h: 1 if h == "a" * 64 else 0,
        )

        ok_resp = client.delete(f"/api/papers/{'a' * 64}")
        assert ok_resp.status_code == 200  # noqa: PLR2004
        assert ok_resp.json() == {"status": "deleted", "content_hash": "a" * 64}

        miss_resp = client.delete(f"/api/papers/{'b' * 64}")
        assert miss_resp.status_code == 404  # noqa: PLR2004
