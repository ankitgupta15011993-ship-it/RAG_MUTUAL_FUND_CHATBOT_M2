class IngestError(Exception):
    """Ingestion failed; the active snapshot must stay untouched."""
