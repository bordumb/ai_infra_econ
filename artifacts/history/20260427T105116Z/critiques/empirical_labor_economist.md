# Pass empirical_labor_economist

Model: claude-opus-4-7

## Response

# Hostile Review: Empirical Identification & Measurement Failures

## Failure 1 — NY Fed underemployment measure does not isolate AI; it conflates with the macro cycle

**(a) Location:** Prediction 2, section_2_1 (Apparatus 1 application).

**(b) Quote:** "Recent-graduate underemployment (workers aged 22–27 in jobs not requiring a college degree, NY Fed measure) will exceed 45% for at least two consecutive quarters... up from 42.5% in Q4 2025 (the highest since 2020)."

**(c) Severity: CRITICAL.**

**(d) Critique & falsification:** The NY Fed recent-graduate underemployment series has been *structurally* in the 40–44% band for the entire period 1990–2024. It is not a level that responds primarily to AI — it tracks the business cycle, the college wage premium, and credential inflation. The 42.5% Q4 2025 print is *within* the historical band (it was 44% in 2013, with no AI). A 45% threshold for two quarters is roughly a 0.5-sigma move that has happened repeatedly in non-AI periods. The cleanest natural experiment that falsifies the AI-attribution: compare the 2026–2027 print conditional on (i) NBER recession indicator, (ii) the gap between the 22–27 underemployment rate and the 28–34 underemployment rate. If 45%+ co-occurs with NBER recession or with parallel deterioration in the 28–34 cohort, AI is doing none of the identifying work — the cycle is. The essay's own falsification condition ("falls below 40%") is laughably weak because 40% is roughly the 25th percentile of the historical distribution; the prediction is nearly tautologically confirmed.

## Failure 2 — Brynjolfsson-Chandar-Chen "Canaries" finding is contested and confounded with remote-work reversal

**(a) Location:** §2.3 (Claim 3 falsification condition b) and §3.1 anchoring.

**(b) Quote:** "the Brynjolfsson-Chandar-Chen 22–25 cohort employment decline reverses to within 5% of pre-2022 trend by Q2 2028."

**(c) Severity: HIGH.**

**(d) Critique & falsification:** The B-C-C paper identifies the AI shock using ADP payroll micro-data with an exposure-by-cohort DiD. Three measurement problems the essay does not acknowledge: (i) the "late-2022 peak" baseline coincides exactly with peak ZIRP-era tech overhiring — the decline is partly a mean-reversion artifact, not AI substitution; (ii) ADP coverage is non-random in tech (under-represents FAANG, over-represents mid-market) so the cohort signal is composition-shifted by sectoral hiring freezes; (iii) the same 22–25 decline appears in occupations with *low* AI exposure scores in the paper's own robustness tables. The cleanest natural experiment: compare 22–25 employment trajectories in occupations matched on remote-work intensity and 2021–2022 hiring growth but differing in AI exposure. If the gap collapses, AI is not identified. The essay treats one working paper as a settled fact.

## Failure 3 — SOC 13/15 concentration claim contradicts the BLS occupational data the essay invokes

**(a) Location:** Prediction 2 falsification condition.

**(b) Quote:** "concentrated in computer/mathematical (SOC 15) and business/financial (SOC 13) occupations, with senior-tier employment in the same occupations (workers aged 35+) remaining stable or growing."

**(c) Severity: HIGH.**

**(d) Critique & falsification:** SOC 13 (business/financial operations) covers ~7M workers including financial analysts, HR specialists, compliance officers, logisticians, market research analysts — most of which have *low* current AI substitution. SOC 15 covers software developers AND statisticians AND actuaries AND mathematicians. The "concentration in SOC 13/15" condition is so broad that virtually any white-collar weakness will satisfy it. The cleanest falsification would require a *much* narrower SOC 6-digit specification (15-1252 software developers; 13-2051 financial analysts) with a parallel-trends test against a control occupation matched on education and 2019 wage. As specified, Prediction 2 is *unfalsifiable in the direction the author cares about* — a generic white-collar slowdown driven by rate hikes confirms it.

## Failure 4 — "Senior tier (35+) stable" prediction is mechanically guaranteed by demographic stocks

**(a) Location:** Prediction 2 cohort pattern.

**(b) Quote:** "with senior tier (35+) stable."

**(c) Severity: HIGH.**

**(d) Critique & falsification:** Senior-tier employment is dominated by *stocks* (existing employed workers aging in place). Even under aggressive AI substitution, the 35+ employment level can only move via separations or non-replacement hiring; the 24-month window is far too short for stock-level changes to register. The "entry collapses, senior stable" pattern is the *mechanical default* in any white-collar slowdown — it occurred in 2001, 2008, and 2020 with no AI involvement. The essay treats a near-certain demographic identity as a diagnostic test of Apparatus 1. Cleanest falsification: require the prediction to specify *flow* measures (hiring rate, promotion rate from associate to senior associate) at 35+, not stocks. The author gestures at this for BigLaw partner-track but explicitly concedes the lag is 7–10 years (§3.1) — which means *the falsification window cannot test the actual mechanism.*

## Failure 5 — Pipeline-collapse mechanism has no within-firm or within-occupation control

**(a) Location:** §2.1 Claim 1 falsification (a).

**(b) Quote:** "the apprentice-to-senior-track promotion rate in the most AI-exposed cognitive professions (junior associates in M&A practice at top-30 BigLaw firms; new-graduate software engineers at the FAANG-equivalent group) recovers to ≥90% of 2019–2022 baseline by Q2 2028."

**(c) Severity: CRITICAL.**

**(d) Critique & falsification:** The cleanest natural experiment for the pipeline-collapse mechanism is a within-firm, within-cohort design that exploits *differential AI rollout*. Specifically: (i) BigLaw firms that adopted Harvey/CoCounsel in 2023 vs. firms that adopted in 2025 — compare junior-associate task variance and 2-year retention/promotion using an event-study with firm fixed effects; (ii) GitHub Copilot rollout at scale within Microsoft/Google had staggered enablement — measure junior engineer promotion rates pre/post within the same firm and team. The essay specifies neither. Without a control group, "promotion rate at 90% of 2019–2022 baseline" is confounded with: COVID hiring distortions, ZIRP retrenchment, partner-track elongation that began pre-AI (NALP data show this trend from 2015), and the post-2022 BigLaw associate over-hiring correction. The author's own concession — "NALP data through Class of 2024 do not yet show this prediction confirmed at the partner-track horizon (the lag is 7–10 years from associate hire)" — is fatal: **the mechanism cannot be tested in the falsification window the essay commits to.**

## Failure 6 — Variance-collapse formalism is non-operationalized; "V[T](α)" has no measurement protocol

**(a) Location:** §3.1.

**(b) Quote:** "Empirically, V[T](α) is monotonically decreasing in α. The functional form depends on the specific profession and on which tasks AI substitutes first."

**(c) Severity: HIGH.**

**(d) Critique & falsification:** No proposed estimator. To falsify Apparatus 1, we would need: (i) a task-level taxonomy with measurable complexity/variance scores (O*NET task statements with variance imputation, or the Eloundou et al. 2023 task-exposure scores), (ii) a panel of apprentice task-mix shares pre- and post-AI, (iii) a measurement of "integrative skill" in the channel-output that is not itself promotion outcome (which would be circular). The essay provides none. The Susskind comparison the author invokes for priority does not require this — but the originality claim ("the formalization") is voided if the formalization cannot be calibrated. Cleanest falsification: any peer-reviewed empirical paper that measures apprentice task-variance pre/post AI deployment and finds *no* monotone decline in a major cognitive profession would falsify the mechanism. The essay's listed condition (c) — "a published empirical study with valid identification strategy shows that AI deployment increases the variance" — is asymmetric: it accepts only studies showing the *opposite* sign, not studies showing null or noisy effects.

## Failure 7 — The Pave "6.8% Gen Z" anchor is a denominator artifact

**(a) Location:** §3.1 BigLaw paragraph.

**(b) Quote:** "Pave's measurement of Gen Z share of public tech workforce — falling from 15% in January 2023 to 6.8% in August 2025 — is the cleanest current empirical anchor."

**(c) Severity: MEDIUM.**

**(d) Critique:** Pave's panel is small, non-representative (over-weights startups using Pave's compensation tooling), and the Gen Z *share* falls mechanically as the cohort ages out of the Gen Z bracket and millennials retain positions. Using a share rather than a level confounds aging, hiring freezes, and turnover. Cleanest fix: use BLS CES employment counts for SOC 15-1252 by age bracket, not a private-vendor share statistic. Citing it as "cleanest empirical anchor" is overclaim.

---

## Ranking by Informativeness of Falsification

**Most informative to falsify (highest Bayesian update against the model):**

1. **Failure 5 (pipeline-collapse natural experiment with staggered AI rollout)** — directly identifies the causal mechanism Apparatus 1 claims. A null result in a clean within-firm DiD on Copilot/Harvey rollout would invalidate Claim 1 in a way no aggregate underemployment series can.

2. **Failure 1 (cycle-conditional underemployment test)** — separates AI from macro. If 45%+ underemployment occurs *only* in NBER-recession quarters, the entire labor-channel of the model collapses into a generic cyclical claim.

3. **Failure 6 (variance-collapse measurement)** — tests Apparatus 1 directly rather than via downstream proxies.

4. **Failure 2 (B-C-C robustness)** — tests whether the canonical empirical anchor survives identification challenges.

5. **Failures 3, 4, 7** — measurement-level fixes that would tighten predictions but not by themselves overturn the model.

## Single Cleanest Natural Experiment Against the Pipeline-Collapse Mechanism

**Staggered Copilot/Harvey/CoCounsel adoption across matched firms, 2023–2027, with junior-cohort task-mix and 24-month retention/internal-mobility outcomes as the dependent variables, firm × cohort fixed effects, and the Eloundou task-exposure score as the treatment intensity.** If the differential between high-treatment and low-treatment junior cohorts is statistically indistinguishable from zero on integrative-task assignment and senior-track progression at 24 months, Claim 1's mechanism is falsified — *regardless* of what the NY Fed aggregate does. The essay's prediction structure does not commit to this design, which is the central identification failure.

## Note on Prompt Softness

The prompt was *not* too soft. Multiple critical failures were findable. However, the prompt could have demanded I propose a pre-registered specification (estimator, sample,
