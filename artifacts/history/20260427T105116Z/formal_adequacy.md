# Apparatus formal-adequacy report


## channel

| Probe | Severity | Detail |
|---|---|---|
| variance_functional_sensitivity | warn | variance under three functionals: [('second_moment', 0.07275000000000001), ('shannon_entropy', 1.2580481453641945), ('weighted_range', 0.85)]; spread=1.185 |
| adversarial_variance_increase | info | variance change Δ=0.000; positive falsifies the input-variance-collapse mechanism for this distribution+substitution |
| capacity_vs_promotion_consistency | info | capacity_bound=0.025, predicted promotion=0.225, baseline=0.450 |

## ecology

| Probe | Severity | Detail |
|---|---|---|
| time_scale_separation | info | |ΔW|/|ΔK| = 1.79 over 200 time units |
| hopf_threshold_well_defined | info | closed-form Hopf threshold K_W = 6.190 |
