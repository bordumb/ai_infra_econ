"""Parser primitives. Each parser is registered by name in the parser registry
and dispatched from ``data_sources.yaml`` ``parser`` field.

Parsers are pure: ``(raw bytes, ParserSpec) -> list[Record]``. They do not
perform I/O. Network and disk are confined to ``ingest.py``.

Parsers here are minimal scaffolds — the full implementations grow as live
sources are wired up. Each parser has at least one path that returns an empty
list rather than crashing, because degraded operation is required by the
data-discipline rules in the prompt.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

import polars as pl

from ccaudit.data import schema as sch


ParserSpec = dict[str, Any]
Parser = Callable[[bytes, ParserSpec, "ParseContext"], list[sch._Record]]


class ParseContext:
    """Provenance carried through parsing."""

    def __init__(
        self,
        *,
        source_id: str,
        fetch_url: str,
        parser_name: str,
        parser_version: str = "0.1.0",
    ) -> None:
        self.source_id = source_id
        self.fetch_url = fetch_url
        self.parser_name = parser_name
        self.parser_version = parser_version
        self.fetched_at = datetime.now(timezone.utc)

    def provenance(self, raw: bytes) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "fetch_url": self.fetch_url,
            "fetched_at": self.fetched_at,
            "parser_name": self.parser_name,
            "parser_version": self.parser_version,
            "content_hash": hashlib.sha256(raw).hexdigest()[:32],
        }


PARSER_REGISTRY: dict[str, Parser] = {}


def register_parser(name: str) -> Callable[[Parser], Parser]:
    def decorator(fn: Parser) -> Parser:
        if name in PARSER_REGISTRY:
            raise ValueError(f"parser {name!r} already registered")
        PARSER_REGISTRY[name] = fn
        return fn

    return decorator


def get_parser(name: str) -> Parser:
    if name not in PARSER_REGISTRY:
        raise KeyError(
            f"unknown parser {name!r}; registered: {sorted(PARSER_REGISTRY)}"
        )
    return PARSER_REGISTRY[name]


# ---------------------------------------------------------------------------
# Lightweight reference parsers
# ---------------------------------------------------------------------------


@register_parser("sec_edgar_capex")
def parse_sec_edgar_capex(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.CapexRecord]:
    """Parse SEC EDGAR XBRL company-concept JSON.

    Expected payload shape (real EDGAR Company Concept API)::

        {
          "cik": 789019,
          "entityName": "MICROSOFT CORP",
          "units": {
            "USD": [
              {"end": "2024-09-30", "val": 22500000000, "accn": "...",
               "fy": 2025, "fp": "Q1", "form": "10-Q", "filed": "2024-10-30"}
            ]
          }
        }

    spec keys:
        forms_keep: list of form types to retain (e.g. ["10-Q", "10-K"]).
        entity_id: the ccaudit entity id (passed via FetchTarget metadata).
        entity_tags: ccaudit entity tags (same).

    Restatements: when the same period_end appears under multiple accessions,
    we keep the most recently *filed* one. QoQ pct change is computed within
    the resulting unique-period series, sorted by period_end ascending.
    """
    if not raw:
        return []
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, dict) or "units" not in payload:
        # Not a valid company-concept response (e.g., 404 page or HTML).
        return []
    units = payload.get("units", {})
    facts = units.get("USD") or []
    if not isinstance(facts, list) or not facts:
        return []

    forms_keep = set(spec.get("forms_keep", ["10-Q", "10-K"]))
    entity_id = spec.get("entity_id") or _slug(payload.get("entityName", ""))
    entity_tags = list(spec.get("entity_tags") or [])

    # Cash-flow concepts in XBRL ship as either standalone-quarter or
    # year-to-date-cumulative. The (start, end) period-length distinguishes
    # them. Strategy: dedupe by (start, end) keeping latest filed; group by
    # fiscal year, sort end-ascending; walk a running cumulative and either
    # emit a standalone fact directly or derive (val − cumulative).
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for f in facts:
        if f.get("form") not in forms_keep:
            continue
        start = f.get("start")
        end = f.get("end")
        filed = f.get("filed", "")
        if end is None or start is None:
            continue
        key = (start, end)
        prior = deduped.get(key)
        if prior is None or filed > prior.get("filed", ""):
            deduped[key] = f

    if not deduped:
        return []

    standalone: dict[str, dict[str, Any]] = {}  # end → 3-month standalone fact
    ytd_facts: list[dict[str, Any]] = []
    annual: dict[str, dict[str, Any]] = {}
    for f in deduped.values():
        try:
            period_days = (_parse_date(f["end"]) - _parse_date(f["start"])).days + 1
        except (ValueError, TypeError):
            continue
        if 330 <= period_days <= 380 and f.get("form") == "10-K":
            annual[f["end"]] = f
        elif 75 <= period_days <= 100:
            standalone[f["end"]] = {**f, "_derived_from_ytd": False}
        else:
            ytd_facts.append(f)

    # Standalone wins by default; YTD-derive only the gaps.
    # The right "fiscal-year" grouping is the fact's ``start`` date — all
    # facts that share a start belong to one YTD-cumulative sequence.
    # EDGAR's ``fy`` field is unreliable: a fact for the prior calendar year
    # filed in the current fiscal-year filing carries the *current* fy, so
    # grouping by fy mixes facts across different YTD timelines.
    quarterly: dict[str, dict[str, Any]] = dict(standalone)

    by_start: dict[str, list[dict[str, Any]]] = {}
    for f in ytd_facts:
        by_start.setdefault(f["start"], []).append(f)

    for start_date, group in by_start.items():
        group.sort(key=lambda x: x["end"])
        for ytd_f in group:
            end = ytd_f["end"]
            if end in quarterly:
                continue  # standalone exists; trust it
            prior_in_sequence = [
                float(quarterly[e]["val"])
                for e in quarterly
                if quarterly[e].get("start") == start_date and e < end
            ]
            quarterly[end] = {
                **ytd_f,
                "val": float(ytd_f["val"]) - sum(prior_in_sequence),
                "_derived_from_ytd": True,
            }

    # Q4-from-10K derivation: when an annual (10-K) fact exists and a Q4
    # fact for the same fiscal-year-end is missing, derive Q4 = FY − Σ(other
    # standalone quarters whose period falls within the annual span).
    for ann_end, ann_f in list(annual.items()):
        if ann_end in quarterly:
            continue
        ann_start = ann_f.get("start")
        if not ann_start:
            continue
        prior_qs_in_fy = [
            float(quarterly[e]["val"])
            for e in quarterly
            if ann_start <= quarterly[e].get("start", "") and e < ann_end
        ]
        if len(prior_qs_in_fy) >= 3:
            derived = float(ann_f["val"]) - sum(prior_qs_in_fy)
            quarterly[ann_end] = {
                **ann_f,
                "val": derived,
                "_derived_from_annual": True,
                "form": "10-K",
            }

    if not quarterly and not annual:
        return []

    out: list[sch.CapexRecord] = []
    prov = ctx.provenance(raw)

    sorted_quarters = sorted(quarterly.values(), key=lambda f: f["end"])
    prev_val: float | None = None
    for f in sorted_quarters:
        val = float(f["val"])
        qoq = None
        if prev_val is not None and prev_val > 0:
            qoq = (val - prev_val) / prev_val
        out.append(
            sch.CapexRecord(
                entity_id=entity_id,
                entity_tags=entity_tags,
                period_end=_parse_date(f["end"]),
                period_kind="fiscal_quarter",
                capex=val,
                capex_usd=val,
                qoq_pct_change=qoq,
                yoy_pct_change=None,
                framing="unknown",
                announced_at=_parse_date(f["filed"]) if f.get("filed") else None,
                filing_type=f.get("form", "10-Q"),
                **prov,
            )
        )
        prev_val = val

    for end_str, f in sorted(annual.items()):
        out.append(
            sch.CapexRecord(
                entity_id=entity_id,
                entity_tags=entity_tags,
                period_end=_parse_date(end_str),
                period_kind="fiscal_year",
                capex=float(f["val"]),
                capex_usd=float(f["val"]),
                qoq_pct_change=None,
                yoy_pct_change=None,
                framing="unknown",
                announced_at=_parse_date(f["filed"]) if f.get("filed") else None,
                filing_type=f.get("form", "10-K"),
                **prov,
            )
        )
    return out


def _slug(s: str) -> str:
    return "".join(c.lower() if c.isalnum() else "_" for c in s).strip("_")[:32] or "unknown"


@register_parser("hkex_filing_capex")
def parse_hkex_filing_capex(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.CapexRecord]:
    return parse_sec_edgar_capex(raw, spec, ctx)


@register_parser("yahoo_equity_multiples")
@register_parser("yfinance_quotes")
def parse_yahoo_equity_multiples(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.EquityMultiple]:
    """Parse equity quotes.

    Live Yahoo `/v7/quote` endpoint is now crumb-gated; if `raw` is the
    `yfinance://<TICKER>` sentinel, we use the `yfinance` library to fetch
    quote info (handles crumb + cookies). Otherwise fall back to JSON
    parsing of pre-fetched payloads (test fixtures).
    """
    if not raw:
        return []
    text = raw.decode("utf-8", errors="replace")
    prov = ctx.provenance(raw)
    today = datetime.now(timezone.utc).date()
    entity_id = spec.get("entity_id")

    if text.startswith("yfinance://"):
        try:
            import yfinance as yf
        except ImportError:
            return []
        ticker_str = text.removeprefix("yfinance://").strip()
        try:
            t = yf.Ticker(ticker_str)
            info = t.info or {}
        except Exception:  # noqa: BLE001
            return []
        return [sch.EquityMultiple(
            entity_id=(entity_id or ticker_str.lower()),
            date=today,
            forward_pe=info.get("forwardPE"),
            spot_price=info.get("regularMarketPrice") or info.get("currentPrice"),
            market_cap_usd=info.get("marketCap"),
            **prov,
        )]

    # JSON fallback
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    rows = payload.get("quoteResponse", {}).get("result", []) if isinstance(payload, dict) else payload
    out: list[sch.EquityMultiple] = []
    for row in rows:
        out.append(sch.EquityMultiple(
            entity_id=row.get("entity_id") or row.get("symbol", "unknown").lower(),
            date=today,
            forward_pe=row.get("forwardPE"),
            spot_price=row.get("regularMarketPrice"),
            market_cap_usd=row.get("marketCap"),
            **prov,
        ))
    return out


@register_parser("ny_fed_labor_csv")
@register_parser("ny_fed_labor_json")
def parse_ny_fed_labor(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch._Record]:
    """Parse NY Fed College Labor Market data (JSON or CSV).

    The live URL serves a JSON payload behind the dashboard:
    https://www.newyorkfed.org/medialibrary/Research/Interactives/Data/college-labor-market/College-labor-data
    """
    if not raw:
        return []
    text = raw.decode("utf-8", errors="replace")
    out: list[sch._Record] = []
    prov = ctx.provenance(raw)
    if text.lstrip().startswith(("[", "{")):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return []
        # NY Fed dashboard JSON: usually {underemployment: [{date, value}, ...], ...}
        for series_name, rows in (data.items() if isinstance(data, dict) else []):
            if not isinstance(rows, list):
                continue
            for r in rows:
                if not isinstance(r, dict):
                    continue
                d = r.get("date") or r.get("period")
                v = r.get("value")
                if d is None or v is None:
                    continue
                # Use GenericRecord because the schema is heterogeneous
                # across NY Fed series; the predicate logic just needs a
                # date+value frame.
                out.append(sch.GenericRecord(
                    payload={
                        "series_name": series_name,
                        "date": d,
                        "value": float(v),
                    },
                    **prov,
                ))
        return out
    # CSV fallback
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        out.append(sch.GenericRecord(
            payload={"series_name": row.get("series", "unknown"),
                     "date": row.get("date"), "value": float(row.get("value", 0))},
            **prov,
        ))
    return out


# bls_oes_csv now handled by parse_bls (registered below).
# Old alias retained as a no-op import shim for any downstream code.
def parse_bls_oes_csv(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch._Record]:
    """Deprecated shim — use bls_qcew/bls_oes_csv via parse_bls."""
    return parse_ny_fed_labor(raw, spec, ctx)


@register_parser("nbim_csv")
@register_parser("nbim_annual_report")
def parse_nbim(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.HoldingsSnapshot]:
    """Parse NBIM holdings.

    NBIM publishes the holdings spreadsheet as an XLSX attachment to its
    annual report; URL pattern varies year-to-year. For now we accept either:
      - CSV with columns (as_of, issuer_id, issuer_name, market_value_usd, weight)
      - JSON list of the same shape

    Production XLSX scraping is a separate task; manual seed at
    data/seeds/nbim_holdings/ is the realistic path.
    """
    if not raw:
        return []
    out: list[sch.HoldingsSnapshot] = []
    prov = ctx.provenance(raw)
    # XLSX detection
    if raw[:4] == b"PK\x03\x04":
        return _parse_xlsx_nbim(raw, prov)
    text = raw.decode("utf-8", errors="replace")
    rows: list[dict]
    if text.lstrip().startswith(("[", "{")):
        try:
            data = json.loads(text)
            rows = data if isinstance(data, list) else data.get("holdings", [])
        except json.JSONDecodeError:
            return []
    else:
        rows = list(csv.DictReader(io.StringIO(text)))
    for row in rows:
        try:
            out.append(sch.HoldingsSnapshot(
                fund_id=row.get("fund_id", "nbim"),
                as_of=_parse_date(row["as_of"]),
                issuer_id=row["issuer_id"],
                issuer_name=row["issuer_name"],
                market_value_usd=float(row["market_value_usd"]),
                weight=float(row["weight"]),
                benchmark_weight=float(row["benchmark_weight"]) if row.get("benchmark_weight") else None,
                **prov,
            ))
        except (KeyError, ValueError):
            continue
    return out


def _parse_xlsx_nbim(raw: bytes, prov: dict[str, Any]) -> list[sch.HoldingsSnapshot]:
    """NBIM annual-report XLSX: find sheet with Issuer + Market Value + Holding columns."""
    try:
        import openpyxl
        from io import BytesIO
        from datetime import date as _date
    except ImportError:
        return []
    out: list[sch.HoldingsSnapshot] = []
    try:
        wb = openpyxl.load_workbook(BytesIO(raw), data_only=True, read_only=True)
    except Exception:  # noqa: BLE001
        return []
    for sheet in wb.worksheets:
        header_row = None
        header_idx = 0
        for i, r in enumerate(sheet.iter_rows(values_only=True, max_row=15)):
            if r and any(isinstance(c, str) and ("issuer" in c.lower() or "company" in c.lower()) for c in r if c):
                header_row = r
                header_idx = i + 1
                break
        if header_row is None:
            continue
        def find(needles):  # noqa: ANN001
            for j, c in enumerate(header_row):
                if isinstance(c, str) and any(n in c.lower() for n in needles):
                    return j
            return None
        issuer_idx = find(["issuer", "company", "name"])
        value_idx = find(["market value", "value usd", "value (usd)"])
        weight_idx = find(["weight", "% of fund", "% of equity"])
        if issuer_idx is None or value_idx is None:
            continue
        as_of = _date.today()  # NBIM reports as of year-end; could parse from filename
        for r in sheet.iter_rows(min_row=header_idx + 1, values_only=True):
            try:
                issuer = str(r[issuer_idx]).strip() if r[issuer_idx] else None
                mv = float(r[value_idx]) if r[value_idx] is not None else None
            except (TypeError, ValueError, IndexError):
                continue
            if not issuer or mv is None:
                continue
            weight = 0.0
            if weight_idx is not None:
                try:
                    weight = float(r[weight_idx]) / 100.0 if r[weight_idx] is not None else 0.0
                except (TypeError, ValueError, IndexError):
                    pass
            out.append(sch.HoldingsSnapshot(
                fund_id="nbim", as_of=as_of,
                issuer_id=issuer.replace(" ", "_").lower()[:64],
                issuer_name=issuer,
                market_value_usd=mv, weight=min(max(weight, 0.0), 1.0),
                benchmark_weight=None,
                **prov,
            ))
        if out:
            return out
    return out


@register_parser("imf_cdis")
@register_parser("imf_cdis_sdmx")
def parse_imf_cdis(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.FDIFlow]:
    """Parse IMF SDMX-JSON CDIS response. Falls back to plain JSON when shape
    doesn't match SDMX (so manual seeded payloads still work)."""
    if not raw:
        return []
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return []
    out: list[sch.FDIFlow] = []
    prov = ctx.provenance(raw)
    jurisdiction = spec.get("jurisdiction_id", "unknown")

    # SDMX-JSON shape: {dataSets: [{series: {key: {observations: {idx: [val,...]}}}}], structure: {dimensions: {observation: [{values: [{id: "2024"}, ...]}]}}}
    if isinstance(payload, dict) and "dataSets" in payload:
        ds = payload["dataSets"][0] if payload["dataSets"] else {}
        struct = payload.get("structure", {})
        obs_dims = struct.get("dimensions", {}).get("observation", [])
        time_values = obs_dims[0]["values"] if obs_dims else []
        for series_key, series in ds.get("series", {}).items():
            del series_key
            obs = series.get("observations", {})
            for idx_str, vals in obs.items():
                idx = int(idx_str)
                if idx >= len(time_values):
                    continue
                year = int(time_values[idx]["id"])
                if not vals:
                    continue
                value = vals[0]
                if value is None:
                    continue
                out.append(sch.FDIFlow(
                    jurisdiction=jurisdiction,
                    period_end=date(year, 12, 31),
                    flow_usd=float(value) * 1e6,  # IMF reports in $M
                    sector=None,
                    ai_attribution_share=None,
                    **prov,
                ))
        return out

    # Plain JSON fallback (manual seed shape)
    rows = payload if isinstance(payload, list) else payload.get("data", [])
    for row in rows:
        out.append(sch.FDIFlow(
            jurisdiction=row.get("jurisdiction", jurisdiction),
            period_end=_parse_date(row["period_end"]),
            flow_usd=float(row["flow_usd"]),
            sector=row.get("sector"),
            ai_attribution_share=row.get("ai_attribution_share"),
            **prov,
        ))
    return out


@register_parser("pjm_load_forecast")
@register_parser("pjm_load_xlsx")
@register_parser("ercot_load_csv")
@register_parser("dominion_irp")
@register_parser("dominion_irp_pdf")
def parse_grid_load(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.GridRealizedLoad]:
    """Parse grid-load reports — XLSX, PDF, JSON, or CSV."""
    if not raw:
        return []
    out: list[sch.GridRealizedLoad] = []
    prov = ctx.provenance(raw)
    region_default = spec.get("region", "unknown")

    # XLSX detection — ZIP magic
    if raw[:4] == b"PK\x03\x04":
        return _parse_xlsx_grid(raw, region_default, prov)
    # PDF detection
    if raw[:5] == b"%PDF-":
        return _parse_pdf_grid(raw, region_default, prov)

    text = raw.decode("utf-8", errors="replace")
    rows: list[dict[str, Any]]
    if text.lstrip().startswith(("[", "{")):
        try:
            data = json.loads(text)
            rows = data if isinstance(data, list) else data.get("rows", [])
        except json.JSONDecodeError:
            return []
    else:
        rows = list(csv.DictReader(io.StringIO(text)))
    for row in rows:
        try:
            out.append(sch.GridRealizedLoad(
                region=row.get("region", region_default),
                period_end=_parse_date(row["period_end"]),
                load_gw=float(row["load_gw"]),
                **prov,
            ))
        except (KeyError, ValueError):
            continue
    return out


def _parse_xlsx_grid(raw: bytes, region: str, prov: dict[str, Any]) -> list[sch.GridRealizedLoad]:
    """PJM-style XLSX: find a sheet with Year + peak-load columns."""
    try:
        import openpyxl
        from io import BytesIO
    except ImportError:
        return []
    out: list[sch.GridRealizedLoad] = []
    try:
        wb = openpyxl.load_workbook(BytesIO(raw), data_only=True, read_only=True)
    except Exception:  # noqa: BLE001
        return []
    for sheet in wb.worksheets:
        header_row = None
        for r in sheet.iter_rows(values_only=True, max_row=10):
            if r and any(isinstance(c, str) and "year" in c.lower() for c in r if c):
                header_row = r
                break
        if header_row is None:
            continue
        year_idx = next((i for i, c in enumerate(header_row)
                         if isinstance(c, str) and "year" in c.lower()), None)
        load_idx = next((i for i, c in enumerate(header_row)
                         if isinstance(c, str) and any(k in c.lower() for k in ("peak", "summer", "load", "mw"))), None)
        if year_idx is None or load_idx is None:
            continue
        for r in sheet.iter_rows(min_row=2, values_only=True):
            try:
                year = int(r[year_idx]) if r[year_idx] is not None else None
                load_val = float(r[load_idx]) if r[load_idx] is not None else None
            except (TypeError, ValueError, IndexError):
                continue
            if year is None or load_val is None or year < 1990 or year > 2100:
                continue
            load_gw = load_val / 1000.0 if load_val > 1000 else load_val
            out.append(sch.GridRealizedLoad(
                region=region,
                period_end=_parse_date(f"{year}-12-31"),
                load_gw=load_gw,
                **prov,
            ))
        if out:
            return out
    return out


def _parse_pdf_grid(raw: bytes, region: str, prov: dict[str, Any]) -> list[sch.GridRealizedLoad]:
    """Dominion-style PDF: extract tables containing Year + GW/peak columns."""
    try:
        import pdfplumber
        from io import BytesIO
    except ImportError:
        return []
    out: list[sch.GridRealizedLoad] = []
    try:
        with pdfplumber.open(BytesIO(raw)) as pdf:
            for page in pdf.pages[:50]:
                tables = page.extract_tables() or []
                for table in tables:
                    if not table or len(table) < 2:
                        continue
                    header = [str(c).strip().lower() if c else "" for c in table[0]]
                    year_idx = next((i for i, h in enumerate(header) if "year" in h), None)
                    load_idx = next((i for i, h in enumerate(header)
                                     if any(k in h for k in ("gw", "peak", "load"))), None)
                    if year_idx is None or load_idx is None:
                        continue
                    for row in table[1:]:
                        try:
                            year = int(str(row[year_idx]).strip())
                            load_str = str(row[load_idx]).replace(",", "").strip()
                            load_gw = float(load_str)
                        except (ValueError, TypeError, IndexError, AttributeError):
                            continue
                        if not (1990 <= year <= 2100):
                            continue
                        if load_gw > 1000:
                            load_gw /= 1000
                        out.append(sch.GridRealizedLoad(
                            region=region,
                            period_end=_parse_date(f"{year}-12-31"),
                            load_gw=load_gw,
                            **prov,
                        ))
    except Exception:  # noqa: BLE001
        return []
    return out


@register_parser("bls_qcew")
@register_parser("bls_oes_csv")
def parse_bls(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch._Record]:
    """Parse BLS QCEW / OEWS.

    BLS API returns JSON `{Results: {series: [{seriesID, data: [...]}]}}`.
    Each data row has `year`, `period` (e.g., 'Q01'), `value`.
    """
    if not raw:
        return []
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return []
    out: list[sch._Record] = []
    prov = ctx.provenance(raw)
    series_list = payload.get("Results", {}).get("series", [])
    for s in series_list:
        sid = s.get("seriesID", "unknown")
        for d in s.get("data", []):
            try:
                year = int(d["year"])
                period = d.get("period", "Q01")
                # Map quarterly period to month-end
                if period.startswith("Q"):
                    q = int(period[1:])
                    month = q * 3
                    month_end = {3: 31, 6: 30, 9: 30, 12: 31}[month]
                    period_end = date(year, month, month_end)
                else:
                    period_end = date(year, 12, 31)
                value = float(d["value"])
            except (KeyError, ValueError, TypeError):
                continue
            out.append(sch.GenericRecord(
                payload={"series_id": sid, "period_end": period_end.isoformat(),
                         "value": value},
                **prov,
            ))
    return out


@register_parser("sec_form_d")
def parse_sec_form_d(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.PEDealCount]:
    """Parse SEC Form D filings (free PE-deal substitute).

    Accepts either:
      - SEC EDGAR EFTS response: {hits: {hits: [{_source: {...}, ...}], total: ...}}
        which we group by (sector, year) on the SIC code → year filed
      - Pre-aggregated JSON: list of {sector, year, deal_count, ...}
    """
    if not raw:
        return []
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return []
    out: list[sch.PEDealCount] = []
    prov = ctx.provenance(raw)

    # Pre-aggregated JSON list shape
    if isinstance(payload, list):
        for row in payload:
            try:
                out.append(sch.PEDealCount(
                    sector=row.get("sector", "unknown"),
                    year=int(row.get("year", 0)),
                    deal_count=int(row.get("deal_count", 0)),
                    deal_value_usd_b=row.get("deal_value_usd_b"),
                    pooled_irr=None,
                    **prov,
                ))
            except (KeyError, ValueError, TypeError):
                continue
        return out

    # Real EFTS shape: aggregate hits by (sic_code → sector mapping, year)
    sic_to_sector = spec.get("sic_to_sector", {
        "8000": "healthcare_services", "8011": "healthcare_services",
        "6411": "insurance_services", "8742": "consulting_services",
        "8721": "accounting_services", "8050": "dental_services",
        "5812": "restaurant_services",
    })
    hits = payload.get("hits", {}).get("hits", [])
    counts: dict[tuple[str, int], int] = {}
    for hit in hits:
        src = hit.get("_source", hit)
        sic = str(src.get("sic", "")).strip()
        sector = sic_to_sector.get(sic, "other")
        filed = src.get("file_date") or src.get("filed", "")
        try:
            year = int(str(filed)[:4])
        except (ValueError, TypeError):
            continue
        counts[(sector, year)] = counts.get((sector, year), 0) + 1
    for (sector, year), cnt in counts.items():
        out.append(sch.PEDealCount(
            sector=sector, year=year, deal_count=cnt,
            deal_value_usd_b=None, pooled_irr=None, **prov,
        ))
    return out


@register_parser("pitchbook_csv")
def parse_pitchbook_csv(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.PEDealCount]:
    if not raw:
        return []
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    out: list[sch.PEDealCount] = []
    for row in reader:
        out.append(
            sch.PEDealCount(
                sector=row["sector"],
                year=int(row["year"]),
                deal_count=int(row["deal_count"]),
                deal_value_usd_b=float(row["deal_value_usd_b"])
                if row.get("deal_value_usd_b")
                else None,
                pooled_irr=float(row["pooled_irr"]) if row.get("pooled_irr") else None,
                **ctx.provenance(raw),
            )
        )
    return out


@register_parser("aba_state_bar_aggregator")
def parse_aba_state_bar_aggregator(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.CredentialingRuleChange]:
    if not raw:
        return []
    payload = json.loads(raw)
    out: list[sch.CredentialingRuleChange] = []
    for row in payload:
        out.append(
            sch.CredentialingRuleChange(
                body_id=row["body_id"],
                date=_parse_date(row["date"]),
                direction=row["direction"],
                domain=row["domain"],
                summary=row.get("summary", ""),
                **ctx.provenance(raw),
            )
        )
    return out


@register_parser("hyperscaler_press")
def parse_hyperscaler_press(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.HyperscalerCapexRevision]:
    if not raw:
        return []
    payload = json.loads(raw)
    out: list[sch.HyperscalerCapexRevision] = []
    for row in payload:
        out.append(
            sch.HyperscalerCapexRevision(
                entity_id=row["entity_id"],
                date=_parse_date(row["date"]),
                delta_pct=float(row["delta_pct"]),
                framing=row.get("framing", "unknown"),
                source_url=row["source_url"],
                **ctx.provenance(raw),
            )
        )
    return out


@register_parser("pension_press")
def parse_pension_press(
    raw: bytes, spec: ParserSpec, ctx: ParseContext
) -> list[sch.PensionUnderweightAnnouncement]:
    if not raw:
        return []
    payload = json.loads(raw)
    out: list[sch.PensionUnderweightAnnouncement] = []
    for row in payload:
        out.append(
            sch.PensionUnderweightAnnouncement(
                fund_id=row["fund_id"],
                fund_tags=row.get("fund_tags", []),
                date=_parse_date(row["date"]),
                framing=row.get("framing", "risk_management"),
                underweight_bps=float(row["underweight_bps"]),
                notes=row.get("notes"),
                **ctx.provenance(raw),
            )
        )
    return out


# ---------------------------------------------------------------------------


def records_to_frame(records: list[sch._Record]) -> pl.DataFrame:
    if not records:
        return pl.DataFrame()
    return pl.from_dicts([r.model_dump(mode="json") for r in records])


def _parse_date(s: str | datetime) -> Any:
    if isinstance(s, datetime):
        return s.date()
    if isinstance(s, str):
        return datetime.fromisoformat(s.split("T")[0]).date()
    return s
