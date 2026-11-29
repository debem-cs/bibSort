"""BibSort SQLite data layer — modularized by domain (core, catalog, playlists, insights)."""

from __future__ import annotations

from database.catalog import CatalogMixin
from database.core import DatabaseCore
from database.insights import InsightsMixin
from database.playlists import PlaylistsMixin
from database.schema import SCHEMA_SQL
from database.utils import (
    COUNTRY_NAME_TO_ISO,
    classify_role,
    clean_track_title,
    extract_year,
    normalize_country_code,
    normalize_text,
)


class Database(DatabaseCore, CatalogMixin, PlaylistsMixin, InsightsMixin):
    """Unified SQLite data access facade combining core upserts, catalog, playlists, and insights."""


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
