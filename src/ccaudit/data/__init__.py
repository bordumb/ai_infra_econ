"""Data ingestion, parsing, and storage."""

from __future__ import annotations

# Force-import side modules so their decorator-based registries populate.
from ccaudit.data import parsers as _parsers  # noqa: F401
from ccaudit.data import seeds as _seeds  # noqa: F401
