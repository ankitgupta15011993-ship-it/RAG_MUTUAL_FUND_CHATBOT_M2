"""Shared data models. Must not import runtime-only libraries."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FactsheetType = Literal["main", "index_solutions"]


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
