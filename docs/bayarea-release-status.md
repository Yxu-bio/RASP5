# BayArea Release Status

Engine and feature audit: 2026-09-14. Additional [same-seed convergence check, 2026-12-03](empirical-reconstruction-audit-20261130.md): on Psychotria, the November four-chain run missed the minimum at five million cycles and passed it at ten million; it did not meet the stricter target. The September result below uses a different seed.

## Release classification

- `DISTANCE NORM`: supported for release.
- `INDEPENDENCE`: retained for legacy compatibility, but not recommended for new analyses.

DISTANCE NORM requires meaningful coordinates with at least two distinct locations. RASP rejects an all-zero or identical-coordinate dataset before launching the engine. As with every MCMC analysis, a completed process is not proof of convergence; users must inspect the parameter traces, approximate ESS, and split-Rhat.

INDEPENDENCE can mix extremely slowly and can generate very large stochastic histories. RASP marks it as not recommended in the model list, shows a red explanation, requires an explicit confirmation with `No` as the default, and preserves the warning in the result. Its output should not be treated as a final inference unless independent chains demonstrate acceptable convergence.

## Engine provenance

- Upstream repository: `https://github.com/mlandis/bayarea`
- Upstream commit: `e6918143cb9a79c3fedf55eed72e6a73961d131a`
- RASP engine banner: `BayArea v1.0.3 (RASP patched)`
- Windows executable: `engines/bayarea/bin/bayarea.exe`
- SHA256: `4D786A145BBEA1473258DAE40F719CDC530E73511FC383E658A900CC8C784B32`
- Build command from `engines/bayarea/src/code`: `g++ -O3 *.cpp -o ../../bin/bayarea.exe`
- Reproducible patch: `docs/patches/bayarea-v1.0.3-rasp.patch`

The patch contains five changes:

1. Add the modern compiler `<ctime>` include.
2. Avoid repeatedly restarting the branch-history erase loop.
3. Connect `distancePowerPrior` to the distance-power prior scale instead of the upstream hard-coded value `1.0`.
4. When `Guess Initial Rates=F`, initialize gain/loss rates from the documented half-Cauchy priors rather than an exponential distribution.
5. When heuristic initial rates are zero, non-finite or outside the existing sampler support, keep the already sampled prior-based starting values. Report this explicitly in the log and RASP result warnings. Valid heuristic estimates are unchanged.

## RASP integration

The supported execution path includes:

- Structured configuration for chain length, sample frequency, model, priors, proposal tuners, seed, coordinates, auxiliary sampling, and original-output export.
- One to eight independent chains, with a separate parallel-chain limit.
- Deterministic per-chain seeds when a base seed is supplied.
- Separate raw-output directories for every chain.
- Posterior pooling only after each chain has been parsed.
- Burn-in re-parsing for every chain followed by a fresh pooled result.
- Multi-chain trace display, per-chain approximate ESS, within-chain drift, and split-Rhat.
- Progress reporting and cooperative cancellation with partial logs retained.
- Legacy `analysis_result.log` generation and NHX taxon-name restoration.
- Python-native Savage-Dickey distance-effect comparison for supported DISTANCE NORM results: automatic calculation, saved-burn-in recalculation, per-chain and bandwidth checks, project persistence, and JSON/CSV export. See the [comparison tutorial](tutorials/BayArea_distance_effect_comparison.md).

The convergence diagnostics are lightweight application diagnostics. They are not rank-normalized Stan diagnostics and should not be described as such. The within-chain drift heuristic compares the first- and second-half means in units of the retained trace standard deviation. The older mean-relative value remains in metadata for compatibility, but is not used for warnings because it is misleading for broad posteriors near zero.

The distance-effect report compares the fitted model against beta = 0 with the same gain/loss priors, not against the GUI's INDEPENDENCE preset. It requires original repaired-engine provenance and excludes truncated distances and raw-option variants. Positive-only runs use a half-Cauchy prior with boundary reflection; signed runs use a Cauchy prior. This addition does not change engine defaults, MCMC, or ancestral probabilities. The prior four-chain Psychotria result gives BF about 1.184, which is not strong evidence for a distance effect.

## Initialization stall resolved

The synthetic four-taxon/two-area stall reported during comparison testing was traced to heuristic gain/loss estimates of zero when the sampled sister-tip contrasts were identical. The old code overwrote valid starting rates with zero, yielding invalid transition probabilities and a history-rejection loop that could not reach its endpoint. The 2026-09-14 engine fix retains the already sampled starting rates only when the heuristic is unusable. The original two 500,000-cycle chains now finish, and the result retains an initialization warning. This is an initialization repair, not evidence of convergence or a fix for the existing INDEPENDENCE mixing limitation. See [initialization fix and tests](bayarea_initialization_fix.md).

## Verification evidence

Final checks used the bundled Psychotria data and the rebuilt Windows executable.

- DISTANCE NORM 100,000-cycle smoke test: 18 internal nodes parsed; every tested node support sum was 100%.
- Prior-wiring probe with scales `0.1` and `1.0`: initial gain, loss, and distance-power values each changed by exactly 10x under the same seed.
- DISTANCE NORM systematic long-chain case: four independent 5,000,000-cycle chains, sample frequency 1,000, burn-in 500,000, and fixed base seed 20260829. The 1M checkpoint failed the operational convergence screen; the 2.5M checkpoint passed it; the final 5M checkpoint had split-Rhat `1.002-1.004`, minimum per-chain ESS `276.6`, and maximum standardized half-mean shift `0.249` posterior SD.
- Final four-chain node posterior comparison: all 18 internal nodes had the same highest-probability range; median node-level maximum pairwise total-variation distance was `0.059` and the maximum was `0.109`.
- Multi-chain fixed-seed repeat: sampled-history files were byte-for-byte reproducible.
- Burn-in reparse: two 100,000-cycle chains changed the pooled per-node sample count from 200 at burn-in 0 to 102 at burn-in 50,000.
- Cancellation test: two active 50,000,000-cycle chains stopped in about 0.8 seconds and left no BayArea process running.
- INDEPENDENCE 5,000,000-cycle two-chain diagnostic: after burn-in 500,000, split-Rhat was approximately `1.130` for lnL, `1.633` for gain, and `3.122` for loss; gain/loss ESS remained around 5-6. This is why the model is not recommended.

The fixed specification is `data/benchmarks/psychotria/bayarea_convergence_spec.json`, the executable benchmark is `tools/run_bayarea_convergence_benchmark.py`, the current summary is `docs/bayarea_convergence_latest.md`, and the GUI tutorial is `docs/tutorials/BayArea_distance_norm_convergence.md`. Raw chain outputs stay under ignored `runs/` directories and are not source-controlled.

## Packaging requirement

The root `.gitignore` intentionally excludes `engines/*`. A normal source commit therefore does not contain the patched source tree or Windows executable. A distributable RASP package must separately include:

1. The executable whose hash is listed above.
2. The BayArea license and upstream attribution.
3. This status document or equivalent release notes.

Do not treat a GitHub source checkout without the separately packaged engine bundle as a complete Windows distribution.
