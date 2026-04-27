"""Pydantic schemas for prediction scoring. No behavior here."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Literal  # noqa: F401  — Any kept for type-stable downstream use

from pydantic import BaseModel, ConfigDict, Field

import polars as pl


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)


class EvidenceSeries(_Frozen):
    """A single named series with its data and provenance."""

    name: str
    frame: pl.DataFrame
    sources: tuple[str, ...]
    fetched_at: datetime
    quality: Literal["complete", "partial", "unavailable"] = "complete"


class EvidenceBundle(_Frozen):
    """All evidence required to score one prediction.

    Carries the prediction's window so predicates that infer falsification
    from absence-of-event can return ``unscoreable`` while the window is
    still open.
    """

    prediction_id: str
    series: dict[str, EvidenceSeries] = Field(default_factory=dict)
    notes: tuple[str, ...] = ()
    window_start: date | None = None
    window_end: date | None = None
    as_of: date | None = None  # defaults to "today" in scorer

    def has(self, name: str) -> bool:
        return name in self.series and self.series[name].quality != "unavailable"

    def get(self, name: str) -> EvidenceSeries:
        return self.series[name]

    @property
    def window_closed(self) -> bool:
        """True iff the prediction window has finished as of ``as_of``."""
        if self.window_end is None or self.as_of is None:
            return False
        return self.as_of >= self.window_end


class PredicateResult(_Frozen):
    """Output of a single predicate evaluation."""

    name: str
    truth: bool | None  # None = unscoreable
    score: float = 0.5  # P(predicate true | data); 0.5 = uninformative
    evidence: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


PredicateParameters = Mapping[str, Any]


class ScoringResult(_Frozen):
    """Full scoring output for one prediction."""

    prediction_id: str
    falsified: bool
    p_falsified_now: float
    p_falsified_by_window_end: float
    evidence_used: tuple[str, ...]
    robustness: Literal["robust", "fragile", "unscoreable"]
    sub_results: tuple[PredicateResult, ...]
    window_start: date
    window_end: date
    scored_at: datetime
