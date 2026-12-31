"""Run ingestion: python -m app.ingest"""

import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import Settings, get_settings
from app.ingest import IngestError, groww
from app.ingest.chunks import CURATED_PATH, build_chunks
from app.ingest.diff import change_report, should_publish
from app.ingest.normalize import normalize
from app.ingest.snapshot import SnapshotError, load_active, load_processed, prune, publish
from app.models import Chunk, SchemeFacts, SnapshotMeta
from app.sources import Registry, get_registry

IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class IngestOutcome:
    meta: SnapshotMeta
    published: bool
    report: str


def _previous(settings: Settings) -> tuple[SnapshotMeta, list[SchemeFacts], list[Chunk]] | None:
    current = settings.snapshot_dir / "CURRENT"
    if not current.exists():
        return None
    try:
        snap = load_active(settings.snapshot_dir)
        facts = load_processed(settings.processed_data_path)
    except SnapshotError as exc:
        raise IngestError(str(exc)) from exc
    return snap.meta, facts, snap.chunks


def refresh(fetch: Callable[[str], str], settings: Settings, registry: Registry, *,
            now: datetime | None = None, curated_path: Path = CURATED_PATH,
            delay: float = 0.0) -> IngestOutcome:
    now = (now or datetime.now(IST)).astimezone(IST).replace(microsecond=0)
    facts = []
    for i, scheme in enumerate(registry.schemes):
        if i and delay:
            time.sleep(delay)
        data = groww.parse_page(fetch(scheme.url), scheme)
        facts.append(normalize(data, scheme, now.date()))
    chunks = build_chunks(facts, registry, curated_path)
    previous = _previous(settings)
    previous_meta = previous[0] if previous else None
    if previous is not None and not should_publish(previous_meta, facts, chunks):
        report = (f"No content changes. Active snapshot remains `{previous[0].snapshot_id}`.\n")
        return IngestOutcome(previous[0], False, report)

    previous_id = previous_meta.snapshot_id if previous_meta else None
    meta = publish(facts, chunks, snapshot_dir=settings.snapshot_dir,
                   processed_path=settings.processed_data_path,
                   embedding_model=settings.embedding_model, now=now)
    keep = {meta.snapshot_id}
    if previous_id:
        keep.add(previous_id)
    prune(settings.snapshot_dir, keep)
    report = change_report(previous[1] if previous else None,
                           previous[2] if previous else None,
                           facts, chunks, previous_id=previous_id, snapshot_id=meta.snapshot_id)
    return IngestOutcome(meta, True, report)


def run(fetch: Callable[[str], str], settings: Settings, registry: Registry, *,
        now: datetime | None = None, curated_path: Path = CURATED_PATH,
        delay: float = 0.0) -> SnapshotMeta:
    return refresh(fetch, settings, registry, now=now, curated_path=curated_path,
                   delay=delay).meta


def _write_summary(text: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(text if text.endswith("\n") else text + "\n")


def main() -> int:
    try:
        with groww.make_client() as client:
            outcome = refresh(lambda url: groww.fetch_page(client, url), get_settings(),
                              get_registry(), delay=groww.DELAY_SECONDS)
    except IngestError as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        return 1
    if outcome.published:
        print(f"Published snapshot {outcome.meta.snapshot_id} with {outcome.meta.chunk_count} chunks")
        print(outcome.report, end="")
        _write_summary(outcome.report)
    else:
        print(outcome.report, end="")
        _write_summary(f"## Ingestion\n\n{outcome.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
