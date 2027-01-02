"""Pydantic v2 data contracts for PaperGraph."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class NodeType(StrEnum):
    """Supported semantic node categories in a paper knowledge graph."""

    PROBLEM = "problem"
    METHODOLOGY = "methodology"
    DATASET = "dataset"
    METRIC = "metric"
    LIMITATION = "limitation"
    EQUATION = "equation"


class EdgeRelation(StrEnum):
    """Supported directed relationship types between paper nodes."""

    USES = "uses"
    SOLVES = "solves"
    OUTPERFORMS = "outperforms"
    EVALUATED_ON = "evaluated_on"
    MITIGATES = "mitigates"
    EXTENDS = "extends"


class PaperNode(BaseModel):
    """A single grounded concept extracted from a research paper."""

    id: str = Field(..., min_length=1, description="Unique snake_case identifier")
    label: str = Field(
        ..., min_length=1, description="Concise display title (2-5 words)"
    )
    type: NodeType
    summary: str = Field(..., min_length=1, description="1-2 sentence explanation")
    latex: str | None = Field(
        default=None, description="Key LaTeX equation without $$ wrappers"
    )
    source_quote: str | None = Field(
        default=None, description="Brief verbatim quote or section reference"
    )
    page_number: int | None = Field(
        default=None,
        ge=1,
        description="1-indexed PDF page where this concept appears",
    )
    quote_verified: bool = Field(
        default=False,
        description=(
            "Set server-side via normalized substring/overlap check "
            "against extracted PDF text"
        ),
    )


class PaperEdge(BaseModel):
    """A directed relationship between two PaperNode instances."""

    source: str = Field(..., min_length=1, description="Valid PaperNode.id")
    target: str = Field(..., min_length=1, description="Valid PaperNode.id")
    relation: EdgeRelation
    label: str = Field(..., min_length=1, description="Concise 1-3 word label")


class PaperGraph(BaseModel):
    """Complete knowledge graph and metadata for an analyzed research paper."""

    arxiv_id: str = Field(
        ...,
        min_length=1,
        description="Canonical arXiv ID or SHA-256 short hash for uploaded PDFs",
    )
    arxiv_version: str | None = Field(
        default=None, description="e.g. 'v7' or 'upload' for direct PDFs"
    )
    content_hash: str = Field(
        ..., min_length=1, description="SHA-256 hex digest of PDF bytes"
    )
    title: str
    authors: list[str]
    published: str
    abstract: str
    nodes: list[PaperNode]
    edges: list[PaperEdge]


class PaperHistoryItem(BaseModel):
    """Summary metadata for a cached paper entry shown in the history drawer."""

    arxiv_id: str = Field(..., min_length=1)
    arxiv_version: str | None = None
    content_hash: str = Field(..., min_length=1)
    title: str
    source_type: Literal["arxiv", "upload"]
    node_count: int = Field(..., ge=0)
    edge_count: int = Field(..., ge=0)
    created_at: str
