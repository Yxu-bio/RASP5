# Expanded environmental-null experiment, 2026-10-24

## Prospective scope

This is the next developer validation stage, not an empirical Q(t) estimator,
an epoch SIMMAP implementation, or a general calibration claim. It reuses
[the existing epoch-null protocol](phyloweave-epoch-null-validation.md) without
changing the association statistic, binary eligibility condition, root priors,
geographic opportunity definition or homogeneous reconstruction model.

The sample plan is fixed before the expanded run:

| Scenario | Tips | Direct multiplier m(1) | Requested outer datasets |
| --- | ---: | ---: | ---: |
| n8-m1 | 8 | 1 | 20 |
| n8-m3 | 8 | 3 | 20 |
| n32-m1 | 32 | 1 | 20 |
| n32-m3 | 32 | 3 | 20 |

Both trees are balanced and ultrametric with root age 3. Every edge is 1 in the
eight-tip tree and 0.6 in the 32-tip tree. Total branch durations are 14 and
37.2 respectively. This increases tree size and lineage-time but is not broad
topological diversity. It changes the age distribution of branching events as
well as tip number; it is not an isolated tip-count causal experiment.

The trait Q(t), two environmental periods, 100-fold contrast in directional
dispersal multipliers, equal trait/geographic roots, DEC parameters and legal
range set match the preceding equal-root pilot. The expansion uses new outer
seeds. B=19 and K=8 remain fixed so changing tree size is not additionally
confounded with a larger reconstruction ensemble. The three null arms and four
routes are all retained. The full reconstructed, known-epoch route is the main
diagnostic; other routes and nulls help locate discrepancies, not provide a
multiple-testing-adjusted joint declaration.

Twenty prespecified datasets per cell may yield fewer analyzable tests because
single-state tips are ineligible. Missing, failed, monomorphic and unconverged
cases must be reported separately. They are not replaced, counted as negative
tests, or silently dropped from the requested denominator. There is no
significance-based early stopping. The pilot remains too small for precise
power or false-positive estimates; report binomial intervals and paired-arm
counts rather than claiming one null is superior from point percentages.

## Execution and recovery

`tools/run_weave_epoch_campaign.py` is a developer command-line coordinator. It
calls the existing experiment as a subprocess and uses the existing cancellation
and worker helpers, not a new application task system. Native calculations are
unchanged. Each five-dataset block is independent and gets unique, predeclared
outer and audit seed ranges. Arms within a dataset retain paired seed schedules.

The campaign saves input trees/designs, implementation hashes, command arrays,
logs, per-block completion receipts, all simulation attempts and verification
results. Paths and global outer IDs are recorded; counters cannot combine a
history pair with an independent outer dataset. Failed fits remain in complete
blocks and cause an overall `complete_with_failures` / nonzero exit.

`--resume` requires identical options, input hashes and recorded implementation.
Completed blocks are deeply verified and reused without rerunning engines.
Their saved directory and receipt SHA256 remain binding across interruptions;
missing/corrupt verified evidence is an error, not permission to replace a sample.
Interrupted blocks may be replayed in a fresh attempt directory with identical
seeds; previous partial outputs are retained and never counted twice. A block
with a recorded fatal failure is not automatically retried. Multiple completed
attempts for one block are rejected rather than selecting a favorable result.
Attempt numbering includes command/state/log files even if cancellation preceded
creation of the result directory. An exited attempt missing that directory is
an error, not an automatically retryable interruption.

Checkpoint writes use an atomic replacement, preserving the previous valid JSON
if interrupted. Attempt lifecycle sidecars distinguish interrupted incomplete
receipts from corrupted completed evidence. An OS-held Windows file lock prevents
two coordinators from using one campaign concurrently and releases after a crash.
Dependency fingerprints include reconstruction services, Python/R scripts, the
resolved native executables and schemas, R package runtime payloads and Python
runtime binaries. They are compared on resume, before each block and at the end.
Changed implementations cannot silently contribute to the same campaign.

Geographic convergence is read from saved native metadata even when the outer
reconstruction failed. Converged geography followed by a trait failure is
distinct from geographic nonconvergence, absent fit metadata or a monomorphic
dataset where fitting was never attempted. Inner fit failures and incomplete
tests have separate counters.

`CANCEL` at the campaign root or Ctrl+C terminates tracked child processes.
Cancel files must be explicitly removed before resuming. A 512 MiB remaining
disk reserve also stops the run; initialization requires at least 2 GiB free.
Concurrent native workers are bounded by `jobs * threads` (maximum eight).
On this memory-constrained machine the intended run uses two blocks at a time
and two native workers per block, at most four native workers. Worker limits
are resource controls, not new samples.

Example using the existing RASP5 Python runtime:

```powershell
& $py tools/run_weave_epoch_campaign.py `
  --output 'D:/RASP5-Weave-Evidence/epoch-expanded-20261024/main01' `
  --outer 20 --chunk 5 --inner 19 --histories 8 --threads 2 --jobs 2
# To recover an interrupted run, repeat the same command with --resume.
```

Use `D:/RASP5-Weave-Evidence` for new experimental outputs; do not place new
evidence on C. The completed campaign originally used C because D had too little
space. Its location change is documented in the test report; immutable historical
requests and logs retain their original paths. No installer is changed. The
`smoke01` campaign has B=1 and K=2 and tests integration only; it must not be pooled
into the expanded experiment's inferential counts.

Completed results and limitations are recorded in
[the expanded test report](phyloweave-epoch-expanded-test-report-20261025.md).
