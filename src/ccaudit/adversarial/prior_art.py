"""Prior-art audit: citation-graph search + LLM evaluation per claim.

Backed by OpenAlex (https://api.openalex.org/) — open citation graph, no
signup required. Replaces an earlier Semantic Scholar Graph integration
that required institutional email for API keys.

The functions are async + stateless. Network access is wrapped behind an
``httpx.AsyncClient`` parameter so tests can mock with respx.

Auth model:
- ``api_key`` (env ``OPENALEX_API_KEY``) is optional; raises quotas.
- ``mailto`` (env ``OPENALEX_MAILTO``) is recommended; routes through the
  polite pool. Either can be omitted with no functional impact on small
  runs.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from dataclasses import dataclass, field
from typing import Any

import httpx

from ccaudit.adversarial.llm import LLMClient
from ccaudit.config import NamedPriorConfig, OriginalityClaimConfig


@dataclass(frozen=True)
class CitingPaper:
    title: str
    authors: list[str]
    year: int
    paper_id: str
    abstract: str | None = None
    venue: str | None = None


@dataclass(frozen=True)
class PriorityEvaluation:
    claim_id: str
    paper_id: str
    priority_strength: float  # 0=irrelevant, 1=preempts
    rationale: str


@dataclass(frozen=True)
class PriorArtReport:
    claim_evaluations: dict[str, list[PriorityEvaluation]]
    candidate_papers: dict[str, list[CitingPaper]]
    unresolved_priors: list[str] = field(default_factory=list)


OPENALEX_BASE = "https://api.openalex.org"

# Restricting `select` to the fields we map cuts payloads ~10x and is the
# single biggest perf win for citing-paper lists.
_SELECT = (
    "id,doi,title,publication_year,cited_by_count,authorships,"
    "primary_location,abstract_inverted_index"
)

# Retry budget for transient OpenAlex failures (429, 5xx). The pipeline is
# fail-soft: if all attempts miss, we return [] and the audit keeps moving.
_MAX_RETRIES = 3
_BACKOFF_BASE_SECONDS = 1.0

# Concurrency caps. The audit fans out N priors x M citing papers x K claims
# of LLM calls; without bounding, that easily exceeds Anthropic's per-org
# concurrent-connection ceiling and trips a 429 rate_limit_error. Defaults
# are conservative; callers can override per-run.
_DEFAULT_LLM_CONCURRENCY = 4
_DEFAULT_HTTP_CONCURRENCY = 8


def _deinvert_abstract(idx: dict[str, list[int]] | None) -> str | None:
    """Rebuild plaintext from OpenAlex's ``abstract_inverted_index``.

    Returns ``None`` for missing or empty input so callers can pass through
    directly. Reconstructed text has spaces before punctuation (OpenAlex
    quirk) — fine for embeddings/search, not for display.
    """
    if not idx:
        return None
    pairs: list[tuple[int, str]] = [(p, w) for w, ps in idx.items() for p in ps]
    pairs.sort()
    return " ".join(w for _, w in pairs)


def _short_work_id(value: str | None) -> str:
    """Strip the ``https://openalex.org/`` prefix off a Work id.

    Idempotent: short ids pass through unchanged. Returns empty string on
    ``None``/empty input.
    """
    if not value:
        return ""
    prefix = "https://openalex.org/"
    return value[len(prefix):] if value.startswith(prefix) else value


def _build_params(
    extra: dict[str, Any], *, api_key: str | None, mailto: str | None
) -> dict[str, Any]:
    """Merge auth/polite-pool params onto a base param dict."""
    params: dict[str, Any] = dict(extra)
    if api_key:
        params["api_key"] = api_key
    if mailto:
        params["mailto"] = mailto
    return params


async def _request_with_retry(
    http: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any],
    timeout: float = 30.0,
) -> dict[str, Any] | None:
    """GET ``url`` with retry on 429 (Retry-After honored) and 5xx.

    Returns parsed JSON on success, ``None`` after all retries fail or on
    any unexpected ``httpx.HTTPError``. 4xx other than 429 are terminal.
    """
    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRIES + 1):
        try:
            resp = await http.get(url, params=params, timeout=timeout)
        except httpx.HTTPError as exc:
            last_exc = exc
            break  # connection-level failure; don't retry blindly
        if resp.status_code == 200:
            return resp.json()  # type: ignore[no-any-return]
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", _BACKOFF_BASE_SECONDS))
            if attempt < _MAX_RETRIES:
                await asyncio.sleep(retry_after)
                continue
            break
        if 500 <= resp.status_code < 600:
            if attempt < _MAX_RETRIES:
                await asyncio.sleep(_BACKOFF_BASE_SECONDS * (2 ** attempt))
                continue
            break
        # 4xx other than 429 — terminal, do not retry.
        break
    if last_exc is not None:
        print(f"openalex: request failed: {last_exc}", file=sys.stderr)
    return None


def _parse_work(raw: dict[str, Any]) -> CitingPaper:
    """Map an OpenAlex ``Work`` JSON object onto a ``CitingPaper``."""
    authorships = raw.get("authorships") or []
    authors = [
        (a.get("author") or {}).get("display_name", "")
        for a in authorships
    ]
    primary_location = raw.get("primary_location") or {}
    source = primary_location.get("source") or {}
    return CitingPaper(
        title=raw.get("title") or "",
        authors=[a for a in authors if a],
        year=int(raw.get("publication_year") or 0),
        paper_id=_short_work_id(raw.get("id")),
        abstract=_deinvert_abstract(raw.get("abstract_inverted_index")),
        venue=source.get("display_name"),
    )


async def fetch_citing_papers(
    work_id: str,
    *,
    http: httpx.AsyncClient,
    api_key: str | None = None,
    mailto: str | None = None,
    limit: int = 100,
) -> list[CitingPaper]:
    """Pull works that cite ``work_id`` from OpenAlex.

    ``work_id`` may be the short form (``W123…``) or the canonical full URL;
    the OpenAlex filter accepts either. Returns ``[]`` on transient failure
    so callers can keep marching.
    """
    short_id = _short_work_id(work_id) or work_id
    per_page = max(1, min(int(limit), 200))  # OpenAlex caps per-page at 200
    params = _build_params(
        {
            "filter": f"cites:{short_id}",
            "per-page": per_page,
            "select": _SELECT,
            "sort": "cited_by_count:desc",
        },
        api_key=api_key,
        mailto=mailto,
    )
    payload = await _request_with_retry(http, f"{OPENALEX_BASE}/works", params=params)
    if payload is None:
        return []
    results = payload.get("results") or []
    return [_parse_work(w) for w in results]


async def resolve_work_id(
    prior: NamedPriorConfig,
    *,
    http: httpx.AsyncClient,
    api_key: str | None = None,
    mailto: str | None = None,
) -> str | None:
    """Resolve a configured prior to an OpenAlex Work id (short ``W…`` form).

    Fallback chain:
      1. ``prior.openalex_id`` (explicit, no HTTP call).
      2. ``prior.arxiv_id`` → arXiv DOI lookup
         ``GET /works/doi:10.48550/arXiv.<id>`` (arXiv DOIs are deterministic).
      3. Free-text search by ``prior.citation`` →
         ``GET /works?search=...&per-page=1``, take top hit.
      4. Failure → ``None``; caller records under ``unresolved_priors``.
    """
    explicit = getattr(prior, "openalex_id", None)
    if explicit:
        return _short_work_id(explicit) or explicit

    if prior.arxiv_id:
        doi = f"10.48550/arXiv.{prior.arxiv_id}"
        url = f"{OPENALEX_BASE}/works/doi:{doi}"
        params = _build_params({}, api_key=api_key, mailto=mailto)
        payload = await _request_with_retry(http, url, params=params)
        if payload and payload.get("id"):
            return _short_work_id(payload["id"])

    if prior.citation:
        params = _build_params(
            {"search": prior.citation, "per-page": 1, "select": "id"},
            api_key=api_key,
            mailto=mailto,
        )
        payload = await _request_with_retry(http, f"{OPENALEX_BASE}/works", params=params)
        if payload:
            results = payload.get("results") or []
            if results and results[0].get("id"):
                return _short_work_id(results[0]["id"])

    return None


async def evaluate_priority_against_claim(
    claim: OriginalityClaimConfig,
    paper: CitingPaper,
    llm: LLMClient,
    *,
    model: str = "claude-haiku-4-5-20251001",
) -> PriorityEvaluation:
    system = (
        "You are a citation-graph specialist evaluating whether a paper preempts "
        "a stated original claim. Return a single JSON object with keys "
        "'priority_strength' (float 0..1) and 'rationale' (string)."
    )
    user = (
        f"CLAIM_ID: {claim.id}\n"
        f"CLAIM: {claim.label}\n"
        f"DELTA SUMMARY: {claim.delta_summary}\n\n"
        f"PAPER TITLE: {paper.title}\n"
        f"PAPER AUTHORS: {', '.join(paper.authors)}\n"
        f"PAPER YEAR: {paper.year}\n"
        f"PAPER ABSTRACT: {paper.abstract or '(none)'}\n\n"
        "Return JSON ONLY. No prose."
    )
    resp = await llm.complete(
        model=model, system=system, user=user, max_tokens=512, temperature=0.0
    )
    strength, rationale = _parse_priority_json(resp.text)
    return PriorityEvaluation(
        claim_id=claim.id,
        paper_id=paper.paper_id,
        priority_strength=strength,
        rationale=rationale,
    )


def _parse_priority_json(text: str) -> tuple[float, str]:
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return 0.0, text.strip()
    try:
        payload = json.loads(m.group(0))
        return float(payload.get("priority_strength", 0.0)), str(
            payload.get("rationale", "")
        )
    except (ValueError, TypeError):
        return 0.0, text.strip()


async def _bounded(sem: asyncio.Semaphore, coro: Any) -> Any:
    """Run an awaitable behind a semaphore so in-flight count is bounded."""
    async with sem:
        return await coro


async def run_prior_art_audit(
    claims: list[OriginalityClaimConfig],
    priors: list[NamedPriorConfig],
    *,
    llm: LLMClient,
    http: httpx.AsyncClient,
    api_key: str | None = None,
    mailto: str | None = None,
    citing_per_prior: int = 25,
    llm_concurrency: int = _DEFAULT_LLM_CONCURRENCY,
    http_concurrency: int = _DEFAULT_HTTP_CONCURRENCY,
) -> PriorArtReport:
    """For each named prior, resolve to an OpenAlex Work id, pull citing
    papers, and evaluate each against the claims the prior was registered
    against. Priors that cannot be resolved are recorded in
    ``unresolved_priors`` rather than silently dropped.

    Concurrency is bounded by two semaphores:
      - ``http_concurrency`` caps in-flight OpenAlex requests (resolve +
        cite-list); OpenAlex itself rate-limits around 10 req/s per key.
      - ``llm_concurrency`` caps in-flight Anthropic requests; the per-org
        concurrent-connection ceiling is the practical bottleneck and
        unbounded fan-out trips 429 rate_limit_error.
    """
    candidate_papers: dict[str, list[CitingPaper]] = {}
    unresolved_priors: list[str] = []

    claim_lookup = {c.id: c for c in claims}
    http_sem = asyncio.Semaphore(max(1, http_concurrency))
    llm_sem = asyncio.Semaphore(max(1, llm_concurrency))

    resolved_ids = await asyncio.gather(*[
        _bounded(http_sem, resolve_work_id(p, http=http, api_key=api_key, mailto=mailto))
        for p in priors
    ])

    fetch_pairs: list[tuple[NamedPriorConfig, str]] = []
    for prior, work_id in zip(priors, resolved_ids, strict=True):
        if not work_id:
            unresolved_priors.append(prior.id)
            candidate_papers[prior.id] = []
            continue
        fetch_pairs.append((prior, work_id))

    fetched = (
        await asyncio.gather(*[
            _bounded(http_sem, fetch_citing_papers(
                work_id, http=http, api_key=api_key,
                mailto=mailto, limit=citing_per_prior,
            ))
            for _, work_id in fetch_pairs
        ])
        if fetch_pairs else []
    )

    eval_tasks: list[asyncio.Future[PriorityEvaluation]] = []
    for (prior, _), papers in zip(fetch_pairs, fetched, strict=True):
        candidate_papers[prior.id] = papers
        for claim_id in prior.delta_against:
            claim = claim_lookup.get(claim_id)
            if claim is None:
                continue
            for paper in papers:
                eval_tasks.append(
                    asyncio.ensure_future(
                        _bounded(
                            llm_sem,
                            evaluate_priority_against_claim(claim, paper, llm),
                        )
                    )
                )

    evaluations = await asyncio.gather(*eval_tasks) if eval_tasks else []
    by_claim: dict[str, list[PriorityEvaluation]] = {}
    for ev in evaluations:
        by_claim.setdefault(ev.claim_id, []).append(ev)
    return PriorArtReport(
        claim_evaluations=by_claim,
        candidate_papers=candidate_papers,
        unresolved_priors=unresolved_priors,
    )
