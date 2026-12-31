"""Read and publish snapshots. Imported at runtime, so no ingestion-only imports."""

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.ingest.diff import content_hash
from app.models import Chunk, SchemeFacts, SnapshotMeta


class SnapshotError(Exception):
    pass


@dataclass(frozen=True)
class Snapshot:
    meta: SnapshotMeta
    chunks: list[Chunk]


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def _json(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def _replace(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    _write(tmp, text)
    os.replace(tmp, path)


def _new_id(snapshot_dir: Path, now: datetime) -> str:
    base = now.strftime("%Y%m%d-%H%M")
    candidate, n = base, 1
    while (snapshot_dir / candidate).exists():
        n += 1
        candidate = f"{base}-{n}"
    return candidate


def load_processed(path: Path) -> list[SchemeFacts]:
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
        return [SchemeFacts(**r) for r in records]
    except (OSError, ValueError, TypeError) as exc:
        raise SnapshotError(f"Cannot load processed schemes: {exc}") from exc


def prune(snapshot_dir: Path, keep: set[str]) -> None:
    """Delete snapshot folders that are not in `keep`. `CURRENT` is updated first."""
    if not snapshot_dir.exists():
        return
    for path in snapshot_dir.iterdir():
        if path.is_dir() and not path.name.startswith(".") and path.name not in keep:
            shutil.rmtree(path)


def publish(facts: list[SchemeFacts], chunks: list[Chunk], *, snapshot_dir: Path,
            processed_path: Path, embedding_model: str, now: datetime) -> SnapshotMeta:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    meta = SnapshotMeta(snapshot_id=_new_id(snapshot_dir, now), created_at=now,
                        embedding_model=embedding_model, chunk_count=len(chunks),
                        content_hash=content_hash(facts, chunks))
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=snapshot_dir))
    try:
        _write(tmp / "chunks.json", _json([c.model_dump(mode="json") for c in chunks]))
        _write(tmp / "metadata.json", _json(meta.model_dump(mode="json")))
        os.chmod(tmp, 0o755)
        os.replace(tmp, snapshot_dir / meta.snapshot_id)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    _replace(processed_path, _json([f.model_dump(mode="json") for f in facts]))
    _replace(snapshot_dir / "CURRENT", meta.snapshot_id + "\n")
    return meta


def load_active(snapshot_dir: Path) -> Snapshot:
    try:
        snapshot_id = (snapshot_dir / "CURRENT").read_text(encoding="utf-8").strip()
        folder = snapshot_dir / snapshot_id
        if not snapshot_id or folder.parent != snapshot_dir:
            raise SnapshotError("Invalid snapshot ID in CURRENT")
        meta = SnapshotMeta(**json.loads((folder / "metadata.json").read_text(encoding="utf-8")))
        chunks = [Chunk(**c) for c in json.loads((folder / "chunks.json").read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError) as exc:
        raise SnapshotError(f"Cannot load active snapshot: {exc}") from exc
    if meta.snapshot_id != snapshot_id or meta.chunk_count != len(chunks) or not chunks:
        raise SnapshotError(f"Snapshot {snapshot_id} is inconsistent")
    return Snapshot(meta, chunks)
