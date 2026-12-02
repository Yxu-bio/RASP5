# BayArea initial-rate repair, 2026-09-14

## Root cause

The retained failing case has four taxa, with sister tips t1/t2 in A and
t3/t4 in B, on `((t1:1,t2:1):1,(t3:1,t4:1):1);`. Area coordinates are
A=(0,0), B=(10,10). These are distinct coordinates; coordinate validation
is not the cause.

`Model::initializeParameters()` estimates gain/loss starting rates from
occupancy and selected sister-tip contrasts. Here the contrasts contain
zero differences, so both estimated rates are zero. The old code overwrote
previously sampled, positive starting rates with those zeros.

Consequences: the two-state transition matrix divides by gain+loss=0, and
`drawChanges()` repeatedly tries to simulate a branch ending in a different
state even though a zero-rate process cannot change state. The latter is an
unbounded endpoint-rejection loop, explaining why no MCMC cycles were logged.

A diagnostic build changed only stdout flushing. It printed gain=0 and
loss=0 before stalling. The original executable with Guess Initial Rates=T
timed out after eight seconds; with the same data/seed and Guess=F it finished
2,000 cycles in about 0.06 seconds. Earlier full runs had been stopped after
several minutes without reaching MCMC.

## Repair scope

Heuristic estimates replace the sampled starting values only if both are
finite, positive and within the existing sampler's upper bound of 1,000.
Otherwise the engine retains the initial values it already drew from the
configured priors. It does not substitute an undocumented constant or
silently change the user's configuration.

The engine logs a `WARNING: BayArea initialization:` message and the actual
area and history-proposal rates. RASP carries the warning into single-chain
and pooled results, burn-in reparses, and saved result snapshots. Existing
result warning panels display it; no new GUI or diagnostic subsystem was added.

This affects initialization only. The rate prior, likelihood, transition
rules, MCMC proposals, model settings and handling of valid heuristic
estimates are unchanged. Convergence must still be checked, especially when
the initializer reports an uninformative contrast. INDEPENDENCE's known slow
mixing is not claimed to be repaired.

## Rebuild and checks

The complete patch against upstream commit
`e6918143cb9a79c3fedf55eed72e6a73961d131a` is
`docs/patches/bayarea-v1.0.3-rasp.patch`. It includes the earlier RASP repairs.
Build from the patched `code` directory with `g++ -O3 *.cpp -o bayarea.exe`.
The bundled Windows binary is tracked in the existing
[engine status record](bayarea-release-status.md).

```
E:/Anaconda3/envs/RASP/python.exe -B tools/run_bayarea_initialization_checks.py --executable D:/RASP5_BayArea_Initialization_20260914/bayarea_fixed.exe --baseline D:/RASP5_BayArea_Initialization_20260914/bayarea_before.exe --workdir D:/RASP5_BayArea_Initialization_20260914/checks_2
```

The work directory must be new. Every native probe is limited to 15 seconds;
timeouts terminate only its own child process. Tests include:

- Seven two-area/four-area data patterns, each at three seeds, covering
  identical sister-tip distributions, constant single-area/full-area ranges,
  and informative contrast controls.
- Signed distance and an INDEPENDENCE initialization smoke check.
- Two unaffected paths (valid heuristic and Guess=F): old/new parameter,
  history, probability and NHX files are byte-for-byte identical.
- The original RASP two-chain 500,000-cycle case: three internal-node results,
  normalized node probabilities, unchanged input configuration, retained
  per-chain initialization warnings, burn-in reparse and snapshot persistence.

All 27 native runs and the RASP workflow passed. Evidence is under
`D:/RASP5_BayArea_Initialization_20260914/checks_2/`. The before-fix executable,
source copy, immediate-flush diagnostic build and original reproduction logs
are retained in the parent directory. These short native cases establish
termination and finite outputs, not scientific convergence.

## Final integration verification

- A fresh independent reviewer reran all 27 native probes and the two-chain
  RASP workflow successfully. Its report is under `independent_review_checks/`.
- The complete patch passed `git apply --check` against an archive of the
  upstream source, applied successfully and compiled independently. The
  rebuilt `Model.cpp` matches the working source exactly.
- The tested candidate replaced `engines/bayarea/bin/bayarea.exe`. The old
  executable remains at `D:/RASP5_BayArea_Initialization_20260914/bayarea_before.exe`.
- All nine numerical, real-engine, visible Qt and persistence checks in
  `tools/run_bayarea_comparison_checks.py` passed with the installed engine.
  Evidence is under `comparison_regression/` in the same D-drive folder.
- Python 3.6 AST checks and actual C++ source whitespace checks passed. The
  patch text retains upstream blank-line context, which generates whitespace
  notices when treated as an ordinary text diff; actual patch application
  and rebuild passed.

Nonfinite and above-1,000 heuristic branches were inspected but were not
directly exercised by an end-to-end engine fixture. The zero-rate branch,
which caused the reported stall, was exercised across the patterns and seeds
listed above. No new GitHub release or packaged application archive was
created by this repair; the source workspace and its bundled engine are updated.
