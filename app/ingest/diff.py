"""Content hashing, skip logic, and the snapshot change report."""

import hashlib
import json

from app.models import Chunk, SchemeFacts, SnapshotMeta

_FACT_SKIP = {"fetched_on"}
_CHUNK_SKIP = {"last_updated"}


def content_hash(facts: list[SchemeFacts], chunks: list[Chunk]) -> str:
    """Hash facts and chunks, ignoring dates so unchanged data hashes the same."""
    payload = {
        "facts": sorted((f.model_dump(mode="json", exclude={"fetched_on"}) for f in facts),
                        key=lambda d: d["scheme_id"]),
        "chunks": sorted((c.model_dump(mode="json", exclude={"last_updated"}) for c in chunks),
                         key=lambda d: d["chunk_id"]),
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def should_publish(previous: SnapshotMeta | None, facts: list[SchemeFacts],
                   chunks: list[Chunk]) -> bool:
    """Publish on the first snapshot, or when facts or chunks differ."""
    return previous is None or previous.content_hash != content_hash(facts, chunks)


def change_report(previous_facts: list[SchemeFacts] | None, previous_chunks: list[Chunk] | None,
                  facts: list[SchemeFacts], chunks: list[Chunk], *,
                  previous_id: str | None, snapshot_id: str) -> str:
    """Markdown report of values that differ from the previous snapshot."""
    lines = ["## Snapshot change report", ""]
    if previous_id is None:
        lines += [
            f"Initial snapshot `{snapshot_id}` with {len(chunks)} chunks.",
            "There was no previous snapshot to compare.",
        ]
        return "\n".join(lines) + "\n"

    lines += [f"- Previous snapshot: `{previous_id}`",
              f"- New snapshot: `{snapshot_id}`", ""]
    fact_lines = _record_changes(
        {f.scheme_id: f.model_dump(mode="json") for f in previous_facts or []},
        {f.scheme_id: f.model_dump(mode="json") for f in facts},
        _FACT_SKIP, "Scheme facts", _fact_warning)
    chunk_lines = _record_changes(
        {c.chunk_id: c.model_dump(mode="json") for c in previous_chunks or []},
        {c.chunk_id: c.model_dump(mode="json") for c in chunks},
        _CHUNK_SKIP, "Chunks", None)
    if not fact_lines and not chunk_lines:
        lines.append("The content hash changed, but no comparable fields differed.")
    else:
        lines += fact_lines + chunk_lines
    return "\n".join(lines).rstrip() + "\n"


def _fmt(value) -> str:
    if value is None:
        return "(none)"
    if isinstance(value, list):
        return ", ".join(_fmt(v) for v in value) if value else "(none)"
    return str(value)


def _record_changes(old: dict[str, dict], new: dict[str, dict], skip: set[str],
                    heading: str, warn) -> list[str]:
    body: list[str] = []
    for key in sorted(set(old) | set(new)):
        if key not in old:
            body.append(f"- `{key}`: added")
            continue
        if key not in new:
            body.append(f"- `{key}`: removed")
            continue
        fields = sorted((set(old[key]) | set(new[key])) - skip)
        for field in fields:
            before, after = old[key].get(field), new[key].get(field)
            if before == after:
                continue
            body.append(f"- `{key}.{field}`: `{_fmt(before)}` → `{_fmt(after)}`")
            if warn:
                note = warn(key, field, before, after)
                if note:
                    body.append(f"  - {note}")
    return [f"### {heading}", ""] + body + [""] if body else []


def _fact_warning(scheme_id: str, field: str, before, after) -> str | None:
    if field != "expense_ratio" or not isinstance(before, (int, float)) or not isinstance(after, (int, float)):
        return None
    if before > 0 and (after >= 2 * before or after <= 0.5 * before):
        return f"WARNING: `{scheme_id}.expense_ratio` changed by at least 2x"
    return None
