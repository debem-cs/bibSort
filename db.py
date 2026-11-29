"""Backwards-compatible facade re-exporting BibSort's modular database package."""

from __future__ import annotations

from database import (
    COUNTRY_NAME_TO_ISO,
    SCHEMA_SQL,
    Database,
    classify_role,
    clean_track_title,
    extract_year,
    normalize_country_code,
    normalize_text,
)

__all__ = [
    "COUNTRY_NAME_TO_ISO",
    "Database",
    "SCHEMA_SQL",
    "classify_role",
    "clean_track_title",
    "extract_year",
    "normalize_country_code",
    "normalize_text",
]
