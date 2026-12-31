"""Shared data models. Must not import runtime-only libraries."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FactsheetType = Literal["main", "index_solutions"]
Intent = Literal["advisory", "performance", "factual", "out_of_scope"]
ResponseType = Literal[
    "answer", "refusal", "performance", "pii_blocked",
    "clarification", "out_of_scope", "not_found",
]


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Scheme(_Config):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=1)
    url: str
    factsheet: FactsheetType
    aliases: tuple[str, ...] = Field(min_length=1)


class SourceLink(_Config):
    name: str
    source_name: str
    url: str
    verified_on: date


class Sources(_Config):
    allowed_domains: tuple[str, ...] = Field(min_length=1)
    factsheets: dict[FactsheetType, SourceLink]
    links: dict[str, SourceLink]


class SchemeFacts(_Config):
    scheme_id: str
    name: str
    source_url: str
    expense_ratio: float
    exit_load: str
    min_sip: int | None
    sip_allowed: bool
    min_lumpsum: int | None
    lumpsum_allowed: bool
    lock_in: str | None
    riskometer: str
    benchmark: str
    fund_managers: list[str]
    aum_crore: float | None
    objective: str | None
    fetched_on: date


class Chunk(_Config):
    chunk_id: str
    scheme_id: str
    topic: str
    text: str = Field(min_length=1)
    fallback_answer: str = Field(min_length=1)
    source_id: str
    source_url: str
    source_name: str
    last_updated: date


class SnapshotMeta(_Config):
    snapshot_id: str
    created_at: datetime
    embedding_model: str
    chunk_count: int
    content_hash: str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=300)


class AskResponse(_Config):
    type: ResponseType
    answer: str = Field(min_length=1)
    source_url: str
    source_name: str
    last_updated: date
    footer: str
