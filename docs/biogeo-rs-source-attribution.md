# Conditional BSM Source Attribution

Local integration updated: 2026-10-01. Runtime: `0.1.7-dev.20260930`.

Executable SHA256:
`8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9`.

## Workflow

Open a saved biogeo-rs BSM analysis, choose **Source Allocation...**, and select
either sampled routes (v1, requires a seed) or conditional route probabilities
(v2, no seed). Set the thread count (Auto by default). A separate Source Attribution
analysis is saved. Its result opens assignment counts, a filterable event
table/CSV export, and the existing network/map editor with SVG/PDF export.
Network layouts belong to the selected source attribution, not an implicit
latest result. Closing, reopening or relocating the whole project preserves
the references through project-relative paths.

The original fit and histories are read-only. The R backend and the original
Rust candidate-equal network remain available. Neither is a fallback for failed
source attribution.

## Contract And Semantics

- Calls `bsm-assign-sources`, followed by `bsm-sources-inspect --deep`.
  Reopening a source view also runs inspection in the existing background task
  system. No likelihood optimization or BSM resampling is performed.
- Requires bound v3 full/compact histories, plain or sharded; no summary or v2
  inference. Missing, incomplete, unknown-format or mismatched artifacts fail.
- Saves requests, allocation mode, source seed only for v1, requested/actual threads, engine version,
  executable SHA256, stdout/stderr and all effective source semantic declarations.
- Uses committed `files.tsv` inventory and `complete.tsv`, with bounded chunks.
  V2 also validates `route-files.tsv` and joins route candidates to original
  events by `(sample, event_id)`. Event identities, period, state/area indices,
  founder daughter and assignment status/reason are retained.
- V1 contributes one edge count per sampled or uniquely determined route;
  its selected-source conditional probability is not an edge weight.
- V2 contributes each candidate's conditional probability to its directed edge.
  Candidate rows are not extra events: the route probabilities for an assignable
  original event sum to one. Network edge totals are expected event contributions,
  not counts of independently sampled routes. Multi-area founder targets are
  represented without inventing one certain landing area.
- Undetermined and not_applicable original-event counts remain separate in both
  modes; all-zero source weights never receive an equal-weight fallback.
- Source allocation is conditional on an existing history, not an observed route
  or a posterior probability for an entire event/history.
- Times retain tree branch-length units. At exact period boundaries, founder
  assignment follows Rust's younger-period tolerance rule, not the R helper's
  older-period rule. V1 leaves unsupported multi-area founder targets undetermined;
  V2 distributes their contribution across valid area pairs.

## Verification

Run from the repository with the existing Python/Qt environment:

```text
python tools/run_biogeo_rs_source_gui_checks.py
```

The earlier `run_biogeo_rs_source_checks.py` and
`run_biogeo_rs_single_model_checks.py` are frozen-version regressions; they
still contain 0.1.2/0.1.3 artifact and hash expectations and are not the
0.1.7 acceptance commands.
The GUI check uses the public Psychotria project produced by the single-model
check and exercises both source modes through real asynchronous Qt actions,
event CSV, vector exports, saved-layout dependency, project relocation/reopen
and cancellation. A four-tip, two-strata v2 run was also compared against the
direct CLI: all 20 saved output files had identical SHA256 values. Damaged route
shards and a seed supplied to probability mode were rejected.
Artifacts are written under `D:/RASP5_source_checks`.
Qt tests are offscreen behavioral checks, not a claim of manual visual QA.

The supplied Rust test report is supporting evidence, not a claim that RASP5
reran the engine's internal tests or its R-helper comparison.

## Remaining Limits

- This is a reviewed development binary, installed locally only; no installer
  or release package was rebuilt.
- The engine supports resume, but the RASP5 interface currently offers new
  independent runs and cancellation only. Interrupted runs retain diagnostics
  and are not published as complete results.
- Full input/source verification reads all input tables. The UI shows an
  indeterminate, cancellable task because this command has no progress protocol.
- Multiple source seeds and the two allocation modes produce distinct analyses;
  the application never silently substitutes one source artifact for another.
