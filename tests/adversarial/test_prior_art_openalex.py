"""Tests for the OpenAlex-backed prior-art client.

Uses respx to mock OpenAlex HTTP responses end-to-end. Locks both behavior
and the JSON-contract field names so a future dataclass rename trips the
test rather than silently breaking the report renderer.

Docs:
- Works endpoint:    https://api.openalex.org/works
- Filter syntax:     https://developers.openalex.org/api-entities/works/filter-works
- Polite-pool/auth:  https://docs.openalex.org/how-to-use-the-api/api-overview
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
import respx

from ccaudit.adversarial.llm import LLMResponse, StaticLLMClient
from ccaudit.adversarial.prior_art import (
    OPENALEX_BASE,
    CitingPaper,
    PriorArtReport,
    PriorityEvaluation,
    _deinvert_abstract,
    _short_work_id,
    fetch_citing_papers,
    resolve_work_id,
    run_prior_art_audit,
)
from ccaudit.config import NamedPriorConfig, OriginalityClaimConfig


def _work(
    *,
    id_short: str = "W1",
    title: str = "A paper",
    authors: list[str] | None = None,
    year: int = 2025,
    cited_by: int = 7,
    abstract_idx: dict[str, list[int]] | None = None,
    venue: str | None = "Some Journal",
) -> dict:
    """Build a fake OpenAlex Work JSON object for mocking."""
    return {
        "id": f"https://openalex.org/{id_short}",
        "doi": "https://doi.org/10.1234/foo",
        "title": title,
        "publication_year": year,
        "cited_by_count": cited_by,
        "authorships": [
            {"author": {"display_name": a}} for a in (authors or ["Doe, Jane"])
        ],
        "primary_location": (
            {"source": {"display_name": venue}} if venue is not None else None
        ),
        "abstract_inverted_index": abstract_idx,
    }


# ---------------------------------------------------------------------------
# 1-3: pure helpers - no HTTP
# ---------------------------------------------------------------------------


def test_deinvert_abstract_basic() -> None:
    idx = {"AI": [0, 3], "is": [1], "powerful": [2]}
    assert _deinvert_abstract(idx) == "AI is powerful AI"


def test_deinvert_abstract_handles_none_and_empty() -> None:
    assert _deinvert_abstract(None) is None
    assert _deinvert_abstract({}) is None


def test_short_work_id_strips_url_prefix() -> None:
    assert _short_work_id("https://openalex.org/W123") == "W123"
    assert _short_work_id("W123") == "W123"  # idempotent
    assert _short_work_id(None) == ""


# ---------------------------------------------------------------------------
# 4-8: fetch_citing_papers - HTTP behavior
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_fetch_citing_papers_happy_path() -> None:
    payload = {
        "results": [
            _work(
                id_short="W42",
                title="Citing paper one",
                authors=["Smith, A.", "Jones, B."],
                year=2026,
                abstract_idx={"hello": [0], "world": [1]},
                venue="Nature",
            ),
            _work(
                id_short="W43",
                title="Citing paper two",
                authors=["Lee, C."],
                year=2025,
                abstract_idx={"foo": [0]},
                venue="Science",
            ),
        ]
    }
    route = respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(200, json=payload)
    )
    async with httpx.AsyncClient() as http:
        out = await fetch_citing_papers(
            "W123", http=http, api_key="K", mailto="m@example.com", limit=25
        )

    assert route.called
    request = route.calls.last.request
    assert "filter=cites%3AW123" in str(request.url) or "filter=cites:W123" in str(request.url)
    assert "mailto=m%40example.com" in str(request.url) or "mailto=m@example.com" in str(request.url)
    assert "api_key=K" in str(request.url)
    assert "per-page=25" in str(request.url)

    assert len(out) == 2
    p1, p2 = out
    assert p1 == CitingPaper(
        title="Citing paper one",
        authors=["Smith, A.", "Jones, B."],
        year=2026,
        paper_id="W42",
        abstract="hello world",
        venue="Nature",
    )
    assert p2.paper_id == "W43"
    assert p2.venue == "Science"
    assert p2.abstract == "foo"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_citing_papers_handles_null_abstract_and_missing_venue() -> None:
    payload = {
        "results": [
            _work(id_short="W1", abstract_idx=None, venue="Has Venue"),
            _work(id_short="W2", abstract_idx={"a": [0]}, venue=None),
        ]
    }
    respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(200, json=payload)
    )
    async with httpx.AsyncClient() as http:
        out = await fetch_citing_papers("W999", http=http)

    assert out[0].abstract is None
    assert out[0].venue == "Has Venue"
    assert out[1].abstract == "a"
    assert out[1].venue is None


@pytest.mark.asyncio
@respx.mock
async def test_fetch_citing_papers_retries_on_429_with_retry_after() -> None:
    route = respx.get(f"{OPENALEX_BASE}/works").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}, json={"error": "slow down"}),
            httpx.Response(200, json={"results": [_work(id_short="WX")]}),
        ]
    )
    async with httpx.AsyncClient() as http:
        out = await fetch_citing_papers("W1", http=http)
    assert route.call_count == 2
    assert len(out) == 1
    assert out[0].paper_id == "WX"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_citing_papers_returns_empty_on_persistent_5xx() -> None:
    route = respx.get(f"{OPENALEX_BASE}/works").mock(
        side_effect=[
            httpx.Response(502),
            httpx.Response(502),
            httpx.Response(502),
            httpx.Response(502),
        ]
    )
    async with httpx.AsyncClient() as http:
        out = await fetch_citing_papers("W1", http=http)
    assert out == []
    # 1 initial + up to 3 retries.
    assert route.call_count == 4


@pytest.mark.asyncio
@respx.mock
async def test_fetch_citing_papers_includes_select_field_to_minimize_payload() -> None:
    route = respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    async with httpx.AsyncClient() as http:
        await fetch_citing_papers("W1", http=http)
    url = str(route.calls.last.request.url)
    # Lock the field set: payload-trim guard.
    for needed in (
        "id", "title", "publication_year", "cited_by_count",
        "authorships", "primary_location", "abstract_inverted_index",
    ):
        assert needed in url, f"select must include {needed}: {url}"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_citing_papers_4xx_other_than_429_is_terminal() -> None:
    """A 400 (bad request) must NOT trigger retries — programmer error."""
    route = respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(400, json={"error": "bad filter"})
    )
    async with httpx.AsyncClient() as http:
        out = await fetch_citing_papers("W1", http=http)
    assert out == []
    assert route.call_count == 1


# ---------------------------------------------------------------------------
# 9-12: resolve_work_id - fallback chain
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_resolve_work_id_uses_openalex_id_when_present() -> None:
    prior = NamedPriorConfig(
        id="p1", citation="c", year=2025, claim_summary="cs",
        delta_against=[], openalex_id="W42",
    )
    route = respx.route().mock(return_value=httpx.Response(200, json={}))
    async with httpx.AsyncClient() as http:
        wid = await resolve_work_id(prior, http=http)
    assert wid == "W42"
    assert route.call_count == 0  # no HTTP


@pytest.mark.asyncio
@respx.mock
async def test_resolve_work_id_falls_back_to_arxiv_doi() -> None:
    prior = NamedPriorConfig(
        id="p1", citation="c", year=2026, claim_summary="cs",
        delta_against=[], arxiv_id="2601.03547",
    )
    route = respx.get(
        f"{OPENALEX_BASE}/works/doi:10.48550/arXiv.2601.03547"
    ).mock(return_value=httpx.Response(200, json={"id": "https://openalex.org/W42"}))
    async with httpx.AsyncClient() as http:
        wid = await resolve_work_id(prior, http=http)
    assert route.called
    assert wid == "W42"


@pytest.mark.asyncio
@respx.mock
async def test_resolve_work_id_falls_back_to_search_when_no_ids() -> None:
    prior = NamedPriorConfig(
        id="p1", citation="Brynjolfsson Chandar Chen 2025",
        year=2025, claim_summary="cs", delta_against=[],
    )
    route = respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(
            200,
            json={"results": [{"id": "https://openalex.org/W7"}]},
        )
    )
    async with httpx.AsyncClient() as http:
        wid = await resolve_work_id(prior, http=http)
    assert route.called
    url = str(route.calls.last.request.url)
    assert "search=" in url
    assert "per-page=1" in url
    assert wid == "W7"


@pytest.mark.asyncio
@respx.mock
async def test_resolve_work_id_returns_none_when_search_empty() -> None:
    prior = NamedPriorConfig(
        id="p1", citation="nonexistent paper", year=2025,
        claim_summary="cs", delta_against=[],
    )
    respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    async with httpx.AsyncClient() as http:
        wid = await resolve_work_id(prior, http=http)
    assert wid is None


@pytest.mark.asyncio
@respx.mock
async def test_resolve_work_id_arxiv_404_falls_through_to_search() -> None:
    """When arXiv DOI lookup 404s, search fallback should still run."""
    prior = NamedPriorConfig(
        id="p1", citation="some title", year=2025, claim_summary="cs",
        delta_against=[], arxiv_id="9999.99999",
    )
    respx.get(
        f"{OPENALEX_BASE}/works/doi:10.48550/arXiv.9999.99999"
    ).mock(return_value=httpx.Response(404, json={"error": "not found"}))
    search_route = respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(
            200, json={"results": [{"id": "https://openalex.org/W8"}]}
        )
    )
    async with httpx.AsyncClient() as http:
        wid = await resolve_work_id(prior, http=http)
    assert search_route.called
    assert wid == "W8"


# ---------------------------------------------------------------------------
# 13-14: run_prior_art_audit - end-to-end with mocked HTTP + LLM
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_run_prior_art_audit_end_to_end_mocked() -> None:
    claim = OriginalityClaimConfig(
        id="claim_x", label="Claim X", delta_summary="ds", priors=[],
    )
    prior_a = NamedPriorConfig(
        id="prior_a", citation="A", year=2024, claim_summary="cs",
        delta_against=["claim_x"], openalex_id="WA",  # bypasses resolve HTTP
    )
    prior_b = NamedPriorConfig(
        id="prior_b", citation="B", year=2025, claim_summary="cs",
        delta_against=["claim_x"], arxiv_id="2501.00001",
    )

    # arXiv resolution for prior_b
    respx.get(
        f"{OPENALEX_BASE}/works/doi:10.48550/arXiv.2501.00001"
    ).mock(return_value=httpx.Response(
        200, json={"id": "https://openalex.org/WB"},
    ))
    # Citation-list endpoint: respond with one citing paper per prior
    respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(
            200, json={"results": [_work(id_short="WC1", title="cited")]},
        )
    )

    llm = StaticLLMClient({
        "PAPER TITLE": json.dumps({"priority_strength": 0.8, "rationale": "ok"}),
    })

    async with httpx.AsyncClient() as http:
        report = await run_prior_art_audit(
            [claim], [prior_a, prior_b], llm=llm, http=http,
        )

    assert isinstance(report, PriorArtReport)
    assert report.unresolved_priors == []
    assert "prior_a" in report.candidate_papers
    assert "prior_b" in report.candidate_papers
    assert all(len(ps) == 1 for ps in report.candidate_papers.values())
    # Each prior delta_against claim_x → 2 evaluations
    assert len(report.claim_evaluations["claim_x"]) == 2
    assert all(e.priority_strength == 0.8 for e in report.claim_evaluations["claim_x"])


@pytest.mark.asyncio
@respx.mock
async def test_run_prior_art_audit_records_unresolved_priors() -> None:
    claim = OriginalityClaimConfig(
        id="claim_x", label="X", delta_summary="ds", priors=[],
    )
    resolvable = NamedPriorConfig(
        id="resolvable", citation="hit", year=2024, claim_summary="cs",
        delta_against=["claim_x"], openalex_id="WHIT",
    )
    unresolvable = NamedPriorConfig(
        id="ghost", citation="totally unknown phrase", year=2024,
        claim_summary="cs", delta_against=["claim_x"],
    )

    # Search endpoint returns empty for the ghost; cite-list returns one
    # paper for the resolvable. respx routes are matched in declaration
    # order, so the more-specific cite-list filter route comes first.
    respx.get(
        f"{OPENALEX_BASE}/works",
        params={"filter": "cites:WHIT"},
    ).mock(return_value=httpx.Response(
        200, json={"results": [_work(id_short="WC")]},
    ))
    respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(200, json={"results": []})
    )

    llm = StaticLLMClient({
        "PAPER TITLE": json.dumps({"priority_strength": 0.5, "rationale": "ok"}),
    })

    async with httpx.AsyncClient() as http:
        report = await run_prior_art_audit(
            [claim], [resolvable, unresolvable], llm=llm, http=http,
        )

    assert "ghost" in report.unresolved_priors
    assert "resolvable" not in report.unresolved_priors
    assert report.candidate_papers["ghost"] == []
    assert len(report.candidate_papers["resolvable"]) == 1
    # Only the resolvable prior produced evaluations.
    assert len(report.claim_evaluations["claim_x"]) == 1


# ---------------------------------------------------------------------------
# 15: schema round-trip - locks the contract consumed by report.py
# ---------------------------------------------------------------------------


def _round_trip(report: PriorArtReport) -> PriorArtReport:
    """Mimic the cli.py write+read paths verbatim."""
    payload = {
        "claim_evaluations": {
            cid: [ev.__dict__ for ev in evs]
            for cid, evs in report.claim_evaluations.items()
        },
        "candidate_papers": {
            pid: [p.__dict__ for p in ps]
            for pid, ps in report.candidate_papers.items()
        },
        "unresolved_priors": report.unresolved_priors,
    }
    raw = json.dumps(payload, default=str)
    loaded = json.loads(raw)
    return PriorArtReport(
        claim_evaluations={
            cid: [PriorityEvaluation(**ev) for ev in evs]
            for cid, evs in loaded.get("claim_evaluations", {}).items()
        },
        candidate_papers={},  # cli.py:report drops these on read
        unresolved_priors=list(loaded.get("unresolved_priors", [])),
    )


def test_json_schema_round_trip_preserves_existing_consumers() -> None:
    report = PriorArtReport(
        claim_evaluations={
            "claim_x": [
                PriorityEvaluation(
                    claim_id="claim_x", paper_id="W1",
                    priority_strength=0.9, rationale="strong overlap",
                )
            ]
        },
        candidate_papers={
            "prior_a": [
                CitingPaper(
                    title="t", authors=["A"], year=2025, paper_id="W1",
                    abstract="abs", venue="V",
                )
            ]
        },
        unresolved_priors=["prior_b"],
    )
    out = _round_trip(report)
    assert out.claim_evaluations["claim_x"][0].paper_id == "W1"
    assert out.claim_evaluations["claim_x"][0].priority_strength == 0.9
    assert out.unresolved_priors == ["prior_b"]


@pytest.mark.asyncio
@respx.mock
async def test_run_prior_art_audit_caps_concurrent_llm_calls() -> None:
    """Regression: with N priors x M citing papers, the audit must NOT
    fan out unbounded LLM calls. Anthropic's per-org concurrent-connection
    ceiling produces a 429 rate_limit_error otherwise. A semaphore caps
    in-flight evals at ``llm_concurrency``.
    """
    claim = OriginalityClaimConfig(
        id="claim_x", label="X", delta_summary="ds", priors=[],
    )
    # 4 priors x 5 citing papers each = 20 LLM calls.
    priors = [
        NamedPriorConfig(
            id=f"p{i}", citation=f"c{i}", year=2025, claim_summary="cs",
            delta_against=["claim_x"], openalex_id=f"WP{i}",
        )
        for i in range(4)
    ]
    respx.get(f"{OPENALEX_BASE}/works").mock(
        return_value=httpx.Response(
            200,
            json={"results": [_work(id_short=f"WC{i}") for i in range(5)]},
        )
    )

    in_flight = 0
    peak = 0

    class TrackingLLM:
        async def complete(
            self,
            *,
            model: str,
            system: str,
            user: str,
            max_tokens: int = 512,
            temperature: float = 0.0,
        ) -> LLMResponse:
            nonlocal in_flight, peak
            del system, user, max_tokens, temperature
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0.01)  # let other tasks observe high-water mark
            in_flight -= 1
            return LLMResponse(
                text='{"priority_strength": 0.5, "rationale": "ok"}',
                model=model, input_tokens=0, output_tokens=0,
            )

    async with httpx.AsyncClient() as http:
        report = await run_prior_art_audit(
            [claim], priors, llm=TrackingLLM(), http=http,
            llm_concurrency=3,  # cap below the 20 in-flight ceiling
        )

    # All 20 evaluations should still complete.
    assert len(report.claim_evaluations["claim_x"]) == 20
    # And the in-flight high-water mark must respect the cap.
    assert peak <= 3, f"llm concurrency cap not honored: peak={peak}"


def test_json_schema_back_compat_with_pre_unresolved_priors_payload() -> None:
    """Older prior_art.json snapshots predate `unresolved_priors`; the
    deserializer must default it to `[]` rather than raise."""
    legacy_payload = {
        "claim_evaluations": {
            "claim_x": [{
                "claim_id": "claim_x", "paper_id": "W1",
                "priority_strength": 0.5, "rationale": "ok",
            }]
        },
        "candidate_papers": {},
        # no "unresolved_priors" key
    }
    raw = json.dumps(legacy_payload)
    loaded = json.loads(raw)
    report = PriorArtReport(
        claim_evaluations={
            cid: [PriorityEvaluation(**ev) for ev in evs]
            for cid, evs in loaded.get("claim_evaluations", {}).items()
        },
        candidate_papers={},
        unresolved_priors=list(loaded.get("unresolved_priors", [])),
    )
    assert report.unresolved_priors == []
    assert len(report.claim_evaluations["claim_x"]) == 1
