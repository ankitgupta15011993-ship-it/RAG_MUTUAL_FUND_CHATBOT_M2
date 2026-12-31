"""Build the vector index: python -m app.index [--force]"""

import argparse
import sys

from app.index.store import load_or_build
from app.ingest.snapshot import SnapshotError


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the index for the active snapshot")
    parser.add_argument("--force", action="store_true", help="rebuild even if present")
    args = parser.parse_args()
    try:
        store = load_or_build(force=args.force)
    except SnapshotError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Index ready for snapshot {store.snapshot.meta.snapshot_id} ({store.count()} chunks)")
    store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
