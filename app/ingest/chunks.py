"""Build retrieval chunks from scheme facts and curated content."""

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from app.config import ROOT_DIR
from app.ingest import IngestError
from app.models import Chunk, SchemeFacts
from app.sources import Registry
from app.text import contains_url, count_sentences

CURATED_PATH = ROOT_DIR / "data" / "curated" / "official.yaml"
GENERAL = "general"
MAX_SENTENCES = 3


def _rupees(n: int) -> str:
    return f"₹{n:,}"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _sentence(text: str) -> str:
    return text if text.endswith((".", "!", "?")) else text + "."


def _fit(answer: str, short: str) -> str:
    return answer if count_sentences(answer) <= MAX_SENTENCES else short


def _minimum(name, kind, label, amount, allowed) -> str | None:
    if not allowed:
        return f"Groww currently shows that {kind} investments in {name} are not allowed."
    if amount is None:
        return None
    return f"The minimum {label} amount for {name} is {_rupees(amount)}."


def scheme_chunks(f: SchemeFacts) -> list[Chunk]:
    name = f"{f.name} Direct Growth"
    facts: list[tuple[str, str, str | None]] = []

    facts.append(("expense_ratio", "expense ratio, total expense ratio, TER, annual fee, yearly management charges, cost",
                  f"The expense ratio of {name} is {f.expense_ratio:g}%."))

    if f.exit_load == "Nil":
        exit_load = f"{name} has no exit load."
    else:
        exit_load = _fit(_sentence(f"For {name}: {f.exit_load}"),
                         f"{name} has an exit load with several conditions, listed on the source page.")
    facts.append(("exit_load", "exit load, redemption charge, withdrawal penalty", exit_load))

    facts.append(("min_sip", "minimum SIP, systematic investment plan, monthly investment",
                  _minimum(name, "SIP", "SIP", f.min_sip, f.sip_allowed)))
    facts.append(("min_lumpsum", "minimum lump sum, lumpsum, one-time investment",
                  _minimum(name, "lump sum", "lump sum investment", f.min_lumpsum, f.lumpsum_allowed)))

    lock_in = (f"{name} has a lock-in period of {f.lock_in}." if f.lock_in
               else f"Groww lists no lock-in period for {name}.")
    facts.append(("lock_in", "lock-in period, lock in, holding period", lock_in))
    facts.append(("riskometer", "riskometer, risk level, risk category",
                  f"The riskometer level of {name} is {f.riskometer}."))
    facts.append(("benchmark", "benchmark index, reference index",
                  _sentence(f"The benchmark of {name} is {f.benchmark}")))

    if f.fund_managers:
        noun = "fund manager of {} is" if len(f.fund_managers) == 1 else "fund managers of {} are"
        facts.append(("fund_manager", "fund manager, who manages the fund",
                      _sentence(f"The {noun.format(name)} {_join(f.fund_managers)}")))
    if f.aum_crore is not None:
        facts.append(("aum", "AUM, assets under management, fund size",
                      f"The fund size (AUM) of {f.name} is ₹{f.aum_crore:,.2f} crore."))
    if f.objective:
        facts.append(("objective", "investment objective, what the fund invests in, about the scheme",
                      _fit(_sentence(f"Investment objective of {f.name}: {f.objective}"),
                           f"The investment objective of {f.name} is described on the source page.")))

    return [
        Chunk(chunk_id=f"{f.scheme_id}:{topic}", scheme_id=f.scheme_id, topic=topic,
              text=f"{answer} ({keywords})", fallback_answer=answer,
              source_id=f.scheme_id, source_url=f.source_url, source_name="Groww",
              last_updated=f.fetched_on)
        for topic, keywords, answer in facts if answer
    ]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _CuratedSource(_Strict):
    url: str
    source_name: str
    verified_on: date


class _CuratedEntry(_Strict):
    id: str
    topic: str
    source: str
    keywords: str
    answer: str


class _Curated(_Strict):
    sources: dict[str, _CuratedSource]
    entries: list[_CuratedEntry]


def curated_chunks(path: Path = CURATED_PATH) -> list[Chunk]:
    try:
        curated = _Curated(**yaml.safe_load(path.read_text(encoding="utf-8")))
        chunks = []
        for e in curated.entries:
            src = curated.sources[e.source]
            answer = " ".join(e.answer.split())
            chunks.append(Chunk(
                chunk_id=f"{GENERAL}:{e.id}", scheme_id=GENERAL, topic=e.topic,
                text=f"{answer} ({e.keywords})", fallback_answer=answer,
                source_id=e.source, source_url=src.url, source_name=src.source_name,
                last_updated=src.verified_on))
    except (OSError, yaml.YAMLError, ValidationError, KeyError, TypeError) as exc:
        raise IngestError(f"Invalid curated content in {path.name}: {exc}") from exc
    if not chunks:
        raise IngestError("Curated content is empty")
    return chunks


def validate_chunks(chunks: list[Chunk], registry: Registry) -> None:
    seen: set[str] = set()
    for c in chunks:
        if c.chunk_id in seen:
            raise IngestError(f"Duplicate chunk ID {c.chunk_id}")
        seen.add(c.chunk_id)
        if not registry.is_allowed(c.source_url):
            raise IngestError(f"{c.chunk_id}: URL not allowed")
        if count_sentences(c.fallback_answer) > MAX_SENTENCES:
            raise IngestError(f"{c.chunk_id}: fallback answer exceeds {MAX_SENTENCES} sentences")
        if contains_url(c.fallback_answer) or contains_url(c.text):
            raise IngestError(f"{c.chunk_id}: text contains a URL")


def build_chunks(facts: list[SchemeFacts], registry: Registry,
                 curated_path: Path = CURATED_PATH) -> list[Chunk]:
    chunks = [c for f in facts for c in scheme_chunks(f)] + curated_chunks(curated_path)
    validate_chunks(chunks, registry)
    return chunks
