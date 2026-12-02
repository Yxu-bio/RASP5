# Forward simulator validation, 2026-10-23

## Scope

Developer-only joint forward generation and four-route descriptive integration.
No existing production statistic, GUI, installed package or installer changed.
This report does not estimate power or establish a calibrated significance test.
See [protocol and limitations](phyloweave-forward-validation.md).

## Final executable checks

Post-review evidence: `E:/RASP/_weave_evidence/forward-20261023/checks-reviewed/report.json`.
Exit code 0; **19 check groups passed**, approximately 62 seconds locally.

- Strict design validation and explicit rejection of null-range inclusion.
- Actual bundled R exports for all six presets, including directional weights,
  linked parameters and ordered daughter-range inheritance.
- Invalid/conditional kernel, Q, COO normalization and tree-age rejection.
- Range-size limits 1 and 2; no illegal expansion or empty-range leakage.
- Continuous branch paths, parent/daughter inheritance, tips and total-time
  conservation across whole trees.
- Shared-environment two-period model; exact boundary belongs to younger period.
- Zero-rate and monomorphic outcomes retained rather than redrawn.
- Event-budget failure and non-overwriting output directories.
- Real cancelled/native-launch-failed run statuses, with no successful summary.
- Bit-identical history and statistic objects with one versus four processes.
- **12,000 constant-period branch draws:** independently constructed joint Q,
  deterministic `ape::matexpo` reference, maximum endpoint-frequency discrepancy
  **0.00114001**. Each cell passed its predeclared Monte Carlo tolerance.
- **12,000 two-period branch draws:** ordered old/young matrix-exponential
  product, maximum endpoint-frequency discrepancy **0.00209683**.
- **12,000 node draws:** agreement with normalized native ordered COO weights.
- **3,000 whole-tree known-truth controls:** 1,000 per direct multiplier.

| Direct multiplier | Pooled adjusted RR | Mean U |
| --- | --- | --- |
| 1 | 0.999488 | 0.008174 |
| 3 | 3.027232 | 0.434204 |
| 0.3 | 0.316773 | -0.107084 |

Pooled RR combines event totals and exposures across simulated datasets. It is
not the mean per-dataset RR. These controls do not fit or reconstruct histories
and are not a power calculation. The examples use the same small eight-tip tree;
they do not establish robustness across topology, tree size or hidden rates.

## Genuine reconstruction pilot

Post-review evidence: `E:/RASP/_weave_evidence/forward-20261023/four-routes-reviewed/pilot.json`.
Prespecified forward IDs **1, 2, 3** all completed. Each reconstructed 16 phytools
histories and 16 saved-fit Rust BSM histories with two native workers.

Each dataset has:

- A: one true/true pair;
- B: 16 reconstructed-trait/true-geography pairs;
- C: 16 true-trait/reconstructed-geography pairs;
- D: 16 independently selected reconstructed/reconstructed pairs.

D agrees field-by-field with production Weave, and the project reopens with an
identical saved result. The reconstruction engines receive no truth history or
true d/e values. Their geographic root prior is equal, while this generator
example starts in A; this difference is recorded. The separately reconstructed
models also omit the true trait-dependent expansion mechanism. Thus route
differences cannot yet be attributed solely to historical information loss.

Three datasets establish execution, not a general attenuation factor or power.
No p values were computed. Monomorphic or failed prespecified datasets are never
silently replaced by successful ones.

## Shared-environment generation

Evidence: `E:/RASP/_weave_evidence/forward-20261023/common-environment-final/`.
100 datasets completed with four workers, m(1)=m(0)=1, and period-dependent
trait Q plus connectivity. **67** have both observed tip states and **33** are
monomorphic. All 100 remain in the output and aggregate diagnostics.

This small run's pooled RR is about 0.851. No significance, systematic bias or
false-positive conclusion follows from that number. In particular, it has not
been tested against a null retaining the shared environmental schedule.

The explicit heterogeneous static kernel contains positive opportunities from
approximately 0.2 to 20, unlike the former near-constant calibration fixture.
New runs save realized time-weighted opportunity distributions per replicate;
nominal matrix contrast is not substituted for realized contrast.

Independent aggregation of the actual 100 static pilot histories found 89.75%
of lineage-time at omega approximately 0.2, 4.22% at zero, and 6.03% at other
positive values. The median realized within-history positive contrast was about
10, not 100. Thus this static fixture is still mostly low-opportunity and is not
claimed to cover all severe-heterogeneity regimes. The shared-environment run
spent 42.86% at omega 0.002 and 56.01% at 0.2; its median realized positive contrast
was about 100. These are realized exposure diagnostics, not test calibration.

## Failures found during implementation

Initial probes and failed attempts are retained, not counted as successes:

- R JSON matrix parsing was corrected to consume the actual parsed matrix.
- Native component comparison initially used an inappropriate double-precision
  tolerance; actual cladoRcpp single-precision rounding was recorded and bounded.
- The developer harness initially called the R environment helper with the wrong
  signature; the existing one-argument helper is now used.
- An initial reference test expected SciPy, which is absent in the actual Python
  3.6 runtime. It now uses bundled ape's deterministic matrix exponential, with
  an independently constructed Q; no new dependency was installed.
- The initial reconstruction probe used `area` rather than the Rust matrix
  contract's required `from` header. The same three IDs were rerun after fixing
  the harness, not replaced with different simulated datasets.

Python 3.6 `py_compile` also passed for the new Python tools. Existing
Weave services are exercised by the reconstruction pilot without source edits.

## Independent review and cancellation regressions

One fresh independent reviewer identified two P2 lifecycle issues and no P1:
late cancellation during summary/hash collection could still publish a complete
receipt, and reconstruction KeyboardInterrupt did not persist cancellation.
Both were corrected without changing the scientific generator or statistics.

`cancellation-reviewed/report.json` contains **three additional passing checks**:
cancellation triggered at summary writing, cancellation during hashing, and
KeyboardInterrupt during fitting. The last case includes an actual sleeping
child process; it verifies process termination, cancelled project/sample/pilot
states, batch exit 130 and no start of the next requested dataset. Tracking uses
the existing CLI instances and RASP cancellation token, not new engine logic.

After these fixes, all 19 checks and the same three native reconstruction
replicates were rerun successfully. Their four-route result JSON objects are
identical to the pre-fix `four-routes02` results. Three saved projects were also
reopened with all subprocess creation explicitly disabled and retained their
result payloads. Initial failed cancellation-test scaffolding used the manifest
key `analysis_runs` rather than the project model's `runs` property; that check
was corrected and rerun, with child cleanup guaranteed even on test failure.

## Research work still required

Route-specific matched null workflows, larger/multiple tree sizes, genuinely
independent simulation replicates with Monte Carlo uncertainty, effect recovery
and power, shared-environment null specifications, known/fitted parameter and
root assumptions, and explicit survival conditioning if null ranges are added.
No formal inference or broad engine-equivalence claim is made here.
