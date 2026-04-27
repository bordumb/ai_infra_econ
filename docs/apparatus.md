# Formal apparatuses

The codebase implements the essay's two named apparatuses plus a joint coupling.

## Apparatus 1 — Shannon channel-capacity (`ccaudit.apparatus.channel`)

Pure-function module. Capacity bound `C ≤ κ · ½ · log₂(1 + V/N) + c₀`.
Variance functional swappable via configuration (`second_moment`,
`shannon_entropy`, `weighted_range`) so adversarial sweeps can stress
sensitivity to the functional form. Adversarial helper
`adversarial_variance_increase` finds substitution patterns under which
variance *rises* — falsifying the apparatus.

## Apparatus 2 — Rosenzweig-MacArthur (`ccaudit.apparatus.ecology`)

Six RHS variants share the same simulator and goodness-of-fit machinery:

- `rosenzweig_macarthur` (essay default)
- `lotka_volterra`
- `ratio_dependent` (Arditi-Ginzburg)
- `macarthur_consumer_resource`
- `goodwin`
- `wang_hu` (predation direction inverted, named in the essay's prior-art audit)

Hopf threshold has both a closed-form (`rm_hopf_threshold`) and a numeric
detector (`find_hopf_threshold_numeric`) that operates on any RHS variant.

## Apparatus 3 — Coupling (`ccaudit.apparatus.coupling`)

Joint state-space dynamics over (W, K, α). The coupling-is-qualitative test
compares against the additive composition of the two apparatuses run
independently.

## Stress

`ccaudit.stress.atlas.build_atlas` produces a tidy table of
(parameters, dynamical class, breakage indicator) per apparatus, written to
`artifacts/atlases/<name>.html` by the CLI.
