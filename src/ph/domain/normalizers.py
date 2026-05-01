def normalize_tag(name: str) -> str:
    """Normalize a tag name for case-insensitive matching/storage."""
    normalized = (name or "").strip().lower()
    return " ".join(normalized.split())
