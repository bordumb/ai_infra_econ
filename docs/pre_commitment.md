# Pre-commitment document — Ten Predictions

This document fixes the predictions under test. The codebase scores against
these as time progresses. The conditions transcribed here mirror
`config/predictions.yaml`; if the YAML and this document diverge, the YAML
wins (it is what the scorer evaluates).

Falsification window: **April 2026 – April 2028**, with Prediction 9 noted
as Tier 3 outside the window.

## Prediction 1 — Hyperscaler capex contraction (Tier 1, 60%)

At least one of {Microsoft, Alphabet, Meta, Amazon} announces a QoQ capex
reduction >10% during Apr 2026 – Apr 2027, framed as efficiency, with negative
equity-market reaction (>5% multiple compression) within 10 trading days.

Falsified if: no such reduction occurs, OR the first such announcement
produces positive multiple expansion >5% (NPV-discipline regime reasserted).

## Prediction 2 — Entry-cohort underemployment (Tier 1, 65%)

NY Fed recent-graduate underemployment exceeds 45% for ≥2 consecutive quarters
during Apr 2026 – Apr 2027, concentrated in SOC 13 and SOC 15, with senior
tier (35+) stable.

Falsified if: rate falls below 40%, OR the cohort pattern is inverted, OR the
pattern is uniform across occupations rather than concentrated in SOC 13/15.

## Prediction 3 — Pension Mag-7 trim cascade (Tier 2, 55%)

During Apr 2027 – Apr 2028 ≥3 major OECD pension funds beyond NBIM publicly
announce reduction of mega-cap-tech concentration to below benchmark, framed
as risk management; ≥1 announcement coincident with a hyperscaler capex
revision.

Falsified if: no major fund beyond NBIM announces, OR announcements framed as
routine rebalancing rather than AI-concentration risk management.

## Prediction 4 — Geopolitical asymmetry, US first (Tier 2, 50%)

US AI capex regime ruptures >6 months before comparable Chinese rupture
during Apr 2026 – Apr 2028.

Falsified if: Chinese capex contracts before US by any margin >3 months, OR
both rupture within a 3-month window, OR neither ruptures (in which case
unfalsified rather than falsified).

## Prediction 5 — Energy realization-rate gap (Tier 1–2, 70%)

Realized 2027 datacenter load in Dominion territory <50% of mid-2025 ~47 GW
contracted; ERCOT energized large-load <40% of >233 GW queue.

Falsified if: Dominion realized >25 GW, OR ERCOT energized >95 GW.

## Prediction 6 — Reskilling visible failure (Tier 2, 60%)

During Apr 2027 – Apr 2028 ≥1 major OECD reskilling program publicly
identified as failing: <25% transition rate to comparable-wage employment
within 18 months for cognitive-displacement participants.

Falsified if: a major program reports >40% transition rate with measured
outcomes, OR no program produces a public outcome evaluation.

## Prediction 7 — Credentialing tightening (Tier 1–2, 70%)

During Apr 2026 – Apr 2028 ≥3 major US credentialing bodies (state bars,
medical licensing boards, CFA, AICPA) adopt formal rule changes that tighten
gatekeeping.

Falsified if: bodies *loosen*, OR aggregate license issuance grows >5%
annualized 2026–2028 with admission requirements unchanged or relaxed.

## Prediction 8 — Periphery capital-flow reversal (Tier 2, 50%)

During Apr 2027 – Apr 2028 ≥1 named periphery jurisdiction (UAE, Saudi,
Vietnam, India) shows visible AI-attributed capital-flow reversal,
preceding comparable center indicators.

Falsified if: all four jurisdictions show stable/growing AI-related FDI, OR
the reversal occurs in non-AI-related contexts.

## Prediction 9 — Political form targeting (Tier 3, 40%)

Post-April 2028: political mobilization around AI displacement targets
recognition-granting institutions (universities, professional associations,
mainstream media) over capital regulation or state redistribution.

Falsified if: mobilization clearly targets capital regulation or state
redistribution as primary, OR no AI-displacement political formation
crystallizes.

## Prediction 10 — PE in credentialed services (Tier 1–2, 70% / 50%)

PE acquisition activity in credentialed-services sectors (healthcare,
dental, accounting, legal where applicable) continues at >2024–2025 baseline
through Apr 2026 – Apr 2028, with realized IRRs in the 14–18% range.

Falsified if: acquisition activity contracts >30% from baseline, OR
regulatory action breaks the corporate-practice separation in a major
jurisdiction with material divestitures.

## Cross-prediction sequence

The model expects: periphery FDI reversal (P8) → US hyperscaler capex
revision (P1) → entry-cohort underemployment (P2) → pension trim (P3) →
reskilling failure (P6) → credentialing tightening (P7) → energy realization
gap (P5) → PE positioning (P10) → political form (P9).

Inconsistency that invalidates the cross-domain structure: P3 precedes P1
(institutional-investor de-risking precedes corporate-finance discipline),
OR China ruptures before US (P4 inverted), OR P7 loosens (renomination
fails). Single highest-leverage falsifier: energy realization >75% of
contracted (P5 inverted).
