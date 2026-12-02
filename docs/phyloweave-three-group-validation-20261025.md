# Three-group complete validation

The user explicitly selected 100 outer datasets per group instead of 300 per group,
prioritizing a full false-positive/power comparison. The earlier 30-dataset null
results had already been inspected. This amendment is user-directed resource
allocation, not stopping because of a favorable significance count. The original
300-dataset null plan is archived byte-for-byte in its campaign directory.

## Fixed experimental cells

| Group | Trait dispersal multiplier | Target | Prespecified tail |
| --- | --- | --- | --- |
| Null | 1 | False-positive frequency | Upper and lower separately |
| Promotion | 3 | Detection probability | Upper |
| Suppression | 0.3 | Detection probability | Lower |

Each group has 100 independently generated datasets on the same balanced eight-tip
tree of age 3. Each dataset is processed with known Q/d/e and refitted Q/d/e.
Known/refit share identical input data; the three multipliers have distinct RNG
streams. The native algorithms and measurement pipeline remain frozen. B=19
accepted inner datasets and K=8 conditional histories are used throughout. The
maximum rejection-attempt count is 1000. Work uses at most eight native workers.

All groups use constant binary Q with q01=q10=0.5, DEC d=0.2/e=0.1/j=0, three
areas, maximum range size 3, no null range, unit off-diagonal dispersal weights,
and independent equal trait/range root priors. Both observed tip states are
required. Monomorphic outer datasets are retained as ineligible, never replaced.
Failed and incomplete analyses are retained as unavailable, never non-rejections.

The primary route is both histories reconstructed. All four routes (truth/truth,
reconstructed trait/true geography, true trait/reconstructed geography, both
reconstructed) are retained for diagnosis. S is mean U, RR is descriptive. Rank
scores use inclusive ties and (r+1)/(B+1), with rejection at <=0.05. Opposite-tail
power is not selected retrospectively. Null tails are separate directional tests,
not a combined two-sided test.

Under alternatives the generating geography depends on trait, while the independent
DEC reconstruction intentionally does not. Power therefore measures the actual
separate-reconstruction method, including this deliberate model mismatch. It does
not require recovered RR to equal the multiplier or maps to reproduce a true path.

## Execution and final interpretation

The existing coordinator supplies subprocess launch, bounded parallelism,
cancellation, persistent logs, immutable verified outputs and interruption replay.
The power adapter changes scientific plans/commands/verification in its own process;
it does not introduce a second task system or mutate frozen null source files.
All evidence and temporary runtime files stay on D:.

Complete the three groups before the main comparison. Report k/n with exact marginal
95% intervals, eligible/unavailable counts, native convergence, paired disagreements,
and all four routes. Distinguish poor power from inflated false-positive frequency.
Report observed RR and N0/N1/E0/E1 distributions to describe how the routes differ,
without interpreting conditional history draws as repeated true observations.

This is a complete baseline comparison on one small fixed tree, not a claim of
performance over every tree size or evolutionary environment. Further experiments
should be chosen from specific weaknesses in this comparison rather than merely
adding more repetitions of a single cell.
