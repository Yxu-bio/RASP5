# PhyloWeave integration checks: 2026-10-18

Scope: the currently implemented history, alignment, descriptive association
and research null-simulation stack. This is NOT statistical calibration of a
formal association test, and not a claim that every proposed PhyloWeave module
has been implemented.

## Changes Verified

- Conditional null simulation is available in the existing State x Event GUI.
- It reuses the current cancellable worker and project lifecycle, writes its
  own run directory, and registers a saved research-result object.
- Result tables distinguish task completion, usable replicate counts and
  unavailable/failed replicates. No p value or significance decision is shown.
- Explicit simulation-root selection, seeds and parallel worker settings are
  preserved. Generative root distribution is separate from reconstruction root.
- Deep validation runs off the GUI thread. Reopening does not reuse stale
  tables when nested files change or disappear. Project metadata stays compact.
- Existing package export, relocated-project reopening and save-failure rollback
  are reused. No native scientific engine, installer or release bundle changed.

## Full Executable Suite

Final evidence directory: D:/RASP5_PhyloWeave_FullChecks_20261018_02

[Machine-readable report](D:/RASP5_PhyloWeave_FullChecks_20261018_02/suite-report.json)

| Stage | Check groups | Result |
| --- | ---: | --- |
| Discrete trait histories | 16 | Passed, exit 0 |
| corHMM fitting/reconstruction | 14 | Passed, exit 0 |
| BSM/trait alignment and linking | 15 | Passed, exit 0 |
| Descriptive Weave statistics and GUI | 17 | Passed, exit 0 |
| Conditional null calculation | 11 | Passed, exit 0 |
| Conditional null GUI/project workflow | 9 | Passed, exit 0 |
| Total | 82 | All six stages passed |

An additional 150% display-scaling rerun passed all 9 null-GUI groups after
aligning the added simulation controls with the existing parameter column.
Screenshots were inspected at standard and 150% scaling. Final high-DPI
evidence: E:/RASP/_weave_evidence/null-gui-dpi150-aligned/report.json. This
layout-only refinement does not change the statistical pipeline.

The suites execute real bundled R/Rust subprocesses and Qt workflows, not just
mocked engine outputs. Coverage includes public phytools/corHMM examples,
ER/SYM/ARD and root priors, literal F/T/0 states, Unicode labels/paths, native
history replay, topology/branch-length mismatches, event-to-node mapping, DTT
linkage, editable SVG/PDF history export, six geographic models x two
null-range settings x R/Rust, full/compact/sharded histories, deterministic
single/multi-worker results, corruption rejection, process-tree cancellation,
analysis packages, moved projects and final-save rollback.

The null suite also includes 1,200 known-history toy CTMC controls (400 each
for independent, positive and negative association). These check statistical
direction and implementation, not false-positive control or inferential power.
The native four-replicate fixture legitimately produces one monomorphic tip
dataset: all four attempts are retained, with 3/4 usable and no redraw. The GUI
shows this prominently instead of presenting a complete null distribution.

An independent fresh reviewer found no confirmed new defects, performed
Python 3.6 memory-compilation and saved-table/summary contract checks, and
examined the final six-stage evidence. The reviewer did not independently
rerun all native tests.

## Harness Corrections During Verification

The initial suite attempt on E: was rejected by three older scripts that
require a dedicated D: evidence directory. The runner now checks this upfront.
A subsequent attempt exposed the older corHMM report's list format; the runner
now accepts that documented test-report shape as well as dictionary reports.
The final successful suite above was rerun from the beginning after both
corrections. Test process timeouts use existing process-tree cleanup.

## Reproduction

Using the application Python runtime:

```powershell
& <bundled-python.exe> tools/run_phyloweave_suite.py `
  --workdir D:/<new-dedicated-test-directory> `
  --audit-root D:/RASP5_Rust_R_Full_Audit/20260929
```

Exact commands and stage logs are retained in the machine-readable report.
The test runtime was Python 3.6.13, matching the application runtime. Test
outputs remain in dedicated evidence directories, not the installer.

## Remaining Limits

No calibrated p values or formal false-positive/power claims. Outer simulations
with reconstruction, hidden-rate/model misspecification, monomorphic-data
policy and multiplicity still require methodological validation. Geographic
opportunity adapters retain their documented stratification/modifier limits.
corHMM was tested as a fit/reconstruction engine, not claimed as an accepted
stochastic-history source. Origin-removal, State x State and Event x Event
remain outside this implementation.

See [the null workflow](phyloweave-null-audit-v0.1.md) for GUI entry, scientific
settings, persistence semantics and current limitations.
