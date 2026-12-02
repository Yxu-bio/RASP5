# Conditional-null calibration harness: 2026-10-20

## Change set

Added a developer-only outer known-Q simulation harness and versioned saved
results. The production conditional-null calculation was extracted to a shared
prepared-source method without changing its algorithm. No Mk/BSM engine, GUI
significance policy, project source data or installer was changed.
See [design and usage](phyloweave-calibration-developer.md).

## Executable checks

Application Python 3.6, bundled R/phytools, and saved native R/Rust BSM were
used. Tests exercise real subprocesses rather than mocked successful outputs.
Mocks are used only to inject named failures or forbid execution on reopening.

| Suite | Groups | Evidence directory under E:/RASP/_weave_evidence |
| --- | ---: | --- |
| Calibration native and contract | 9 | calibration-checks-20261020-04 |
| Existing conditional-null regression | 16 | calibration-null-regression-20261020 |
| Qt/project lifecycle, 150% scale | 10 | calibration-gui-regression-20261020 |

All listed processes exited 0. GUI errors and unhandled-exception lists are
empty; the result screenshot was inspected. The calibration checks include
serial/parallel equality, independently counted tails, CP95 versus native R
qbeta (endpoints/interior, n=1..1000), source/inner fit failures, zero accepted
datasets at the attempt limit, cancellation, relocation without engines and
tampered-companion rejection. The existing regression additionally exercises
R/Rust geographic sources, v1 compatibility and cancellation of running native
refits. Four modified/new Python files passed application-runtime compilation.
The final 9-group run was repeated after the reviewer-driven Windows name
validation repair and passed; the earlier 03 run is also retained.
The actual developer CLI additionally exhausted a two-attempt outer budget
with zero accepted datasets, retained both rejected attempts, saved
finished_with_unavailable and returned exit code 2. Evidence is
calibration-cli-cap-20261020-02; PowerShell explicitly propagated LASTEXITCODE.
The preceding invocation saved the same valid unavailable result but its shell
wrapper mapped the nonzero native exit to 1, so it was not used to verify the
native exit-code contract. CLI help also exited 0.

## Review and corrections

One fresh independent reviewer examined only this change set, comparing the
production service with its pre-turn snapshot. It found a Windows directory
collision when scenario names differed only in case. Validation now rejects
case-insensitive duplicates and reserved device names; regression inputs cover
SMOKE/smoke, CON, Nul, COM1 and lpt9. The reviewer found no other confirmed bug,
independently compiled the Python files, and cross-checked 22 CP95 cases against
R with maximum absolute difference approximately 3.55e-15. No repeat review
was requested for the minor validation fix.

The initial run failed because the application runtime does not include SciPy.
That dependency was removed: the interval uses explicit binomial-tail
inversion, checked against R. Initial failed evidence is retained and is not
counted as a passing suite.

## Scientific pilot

The predeclared design is tools/weave_calibration_pilot.json: regular symmetric
rates 1/1, low symmetric rates .02/.02, asymmetric rates 1/.1; ER/ER/ARD fits;
six accepted outer datasets per scenario, B=19, K=8, six workers, equal roots,
upper tail, alpha=.05, seed 20261020, attempt caps 1000. The eight-tip tree and
geographic BSM sample are fixed. The source observed trait Q is not outer truth.

Pilot output: E:/RASP/_weave_evidence/calibration-pilot-20261020-01.
The real CLI finished with exit code 0 and status finished. All 18 outer
datasets were evaluable, with 342 complete inner datasets and no computation
failures or attempt-limit shortfalls. Scenario outcomes were not pooled:
Fresh-process reopening with subprocess execution forbidden exited 0. An
independent count from each saved inner audit reproduced all 18 tail scores
and rejection decisions and confirmed 342 inner datasets. This final read
used the final reader including the reviewer-driven Windows validation fix.

| Scenario | Candidate rejections at .05 | Fraction | CP95 Monte Carlo interval |
| --- | ---: | ---: | --- |
| symmetric_regular | 0/6 | 0% | 0%-45.93% |
| symmetric_low | 0/6 | 0% | 0%-45.93% |
| asymmetric | 1/6 | 16.67% | 0.42%-64.12% |

The low-rate generator attempted 21 datasets, retaining 15 monomorphic
rejections and six accepted datasets. This is the intended condition, not a
fit-success filter. The asymmetric generator attempted 17 datasets and retained
11 monomorphic rejections. The asymmetric candidate rejection is retained without changing
the seed, tail or model. Its very wide interval includes 5%; it neither proves
excess rejection nor demonstrates acceptable error control. Six trials per
scenario cannot establish nominal 5% error control. This run is not power or
multi-tree/geography calibration. Larger predeclared experiments are required
before enabling formal GUI significance conclusions.
