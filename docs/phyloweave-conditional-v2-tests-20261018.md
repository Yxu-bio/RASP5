# Conditional trait-null v2: implementation and checks

New runs condition on both binary trait states occurring at tips. Only
monomorphic attempts are redrawn; accepted datasets with computation failures
are not replaced. This changes the research target, not the Mk fitting engine.
It does NOT establish false-positive control or provide a formal p value.

## Delivered

- Versioned v2 generation and audit records, with read-only v1 compatibility.
- Separate attempt IDs and accepted dataset IDs; deterministic labelled seeds.
- Configurable total attempt limit, default 10000, maximum 100000, at least B.
- Every attempt retains CSV tips, native RDS history, seed and rejection decision.
- GUI/CLI expose the limit. Saved tables show attempts, acceptance rate,
  rejection counts by actual state, accepted IDs and computation status.
- Attempt-limit exhaustion saves an explicitly incomplete audit, including
  the zero-accepted case. Accepted-data computation failures remain failures.
- Fixed a GUI selection regression: after completing a second Weave analysis,
  the final task refresh could restore the previous result. Completion now
  synchronizes explorer selection with the displayed result.
- No installer or scientific engine was rebuilt. No Mk likelihood, Q fit,
  BSM history or existing source project was changed.

## Executable Evidence

Actual application Python: bundled Python 3.6; native R/phytools and Rust BSM.

| Suite | Groups | Final evidence |
| --- | ---: | --- |
| Conditional simulation, native and contract | 16 | E:/RASP/_weave_evidence/conditional-v2-checks-03/report.json |
| GUI/project lifecycle at 150% DPI | 10 | E:/RASP/_weave_evidence/conditional-v2-gui-03-dpi150/report.json |
| Existing descriptive Weave regression | 17 | D:/RASP5_Weave_ConditionalV2_Regression_20261018/report.json |
| Total | 43 | All three processes exited 0 |

Seven modified Python files passed py_compile with the application runtime.
The corrected public CLI smoke run (seed 29, B=4, K=8, cap=4, two workers)
saved E:/RASP/_weave_evidence/conditional-v2-cli-limit/null-audit.json with
attempt_limit_reached, attempts=4, accepted=3, rejected=1, and returned the
documented incomplete-run exit code 2. This was not an argument/parser failure.
GUI screenshots were inspected. Native tests include R and Rust geographic
sources, exact serial/two-worker equality of attempts and reconstructed
statistics, saved-statistic replay, cancellation of native child processes,
project relocation/reopening, package export and final-save rollback.

The standard seed-29 fixture attempts five datasets: attempt 3 is monomorphic
and retained as rejected, while attempts 1, 2, 4 and 5 supply accepted datasets
1-4. A total cap of four yields three accepted datasets, status
attempt_limit_reached. Injecting a refit failure into the first accepted
dataset leaves the same five attempts and four accepted datasets, with only
three usable statistics; no replacement is generated.

A separate native seed fixture verifies cap=1 with zero accepted datasets:
the audit saves the observed calculation, rejection record and incomplete
status, with zero null refit workers. The seed search is test-only and saved
under zero-accepted-seed-fixture; production sampling never searches seeds
or conditions on successful fitting.

## Review and Verification History

One fresh independent reviewer compared the nine changed files against this
turn's baseline, found no confirmed defect, independently checked Python 3.6
syntax and reopened five v2 and one v1 saved audits without allowing engine
execution. The reviewer inspected the result-selection repair. Native final
zero-accepted and GUI identity checks finished after that review and passed.

Initial verification exposed the real GUI selection bug described above.
An initial 16-seed test-only search did not encounter a monomorphic first
attempt; the fixture now batches 1024 explicit first-attempt seeds through
the native simulator once, then runs the selected seed through the unchanged
production path. Earlier evidence is retained, not overwritten. The first
manual CLI smoke command used in-memory object keys instead of manifest keys
and failed argument parsing; that invocation is not counted as a passed check.

## Remaining Scientific Work

Outer simulation must apply the same both-tip-states condition and run the
entire inner workflow. Calibrate false-positive rates, power, low/asymmetric
rates, rare states, tree sizes, model misspecification and computation failures.
Ordinary Mk refitting is unchanged and has NOT become an ascertainment-corrected
likelihood. The 1200 existing known-history direction controls are implementation
checks, not this outer calibration. The interface remains research-only.
