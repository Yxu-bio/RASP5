# Expanded corHMM Discrete Integration

Historical record. For the current engine, available settings and checks see
[the 2026-11-04 replacement](corhmm-upgrade-20261104.md).

Date: 2026-11-02. Local application only; no installer rebuilt. The bundled
corHMM 2.8 namespace is unchanged. Existing phytools/BayesTraits interfaces and
the PhyloWeave statistical definitions are unchanged.

**Subsequent update, 2026-11-03:** the full-state-space rejection below describes
the 2026-11-02 implementation, not the current capability. The three native
defects are now fixed by local corHMM 2.8.0.1, including actual full-state-space
fit/reconstruction/history execution. See [native fix report](corhmm-native-fixes-20261103.md).

## Delivered

| Area | Implemented behavior |
| --- | --- |
| Data | One/multiple discrete characters, literal labels, missing cells, ambiguous state sets, explicit combination dictionaries |
| Models | ER/SYM/ARD, hidden categories, native dependent models, independent ARD with one category, custom linked/forbidden transition indices |
| Parameters | Initial values, fully fixed rate vector, numeric root prior, original bounds/tolerance/starts/workers/Lewis options |
| Reconstruction | Marginal probabilities, joint assignments, scaled likelihoods, fit-only statistics, exact-clade fixed nodes |
| Results | Node and tip estimates, hidden-state estimates, Q, parameter indices, lnL, fitted parameter count, AIC/AICc, native scores and optimizer-status limitations |
| Workflow | Existing Inputs/Parameters, standalone task controller, cancellation, save/reopen, export; no separate task framework |
| Histories | Reuse unconstrained saved fits, including multiple characters/custom roots/missing states; no refit; complete combined observed-state projection |
| Provenance | v2 encoded request/results, saved native RDS, root binding, Q/index checks, v1 result reading retained |

The GUI uses Model / Constraints / Fixed Nodes tabs. Rate matrices display
numbered columns and labeled rows with full-label tooltips. Indexed constraints
cannot silently survive a changed state definition. Unchanged floating-point
settings retain their original precision across editor round trips.

## Scientific Boundaries

- Joint assignments are not posterior probabilities. Scaled likelihoods are not
  marginal posteriors. Fit-only mode has no invented node results.
- Fully fixed `p` has zero fitted rate parameters in RASP's information criteria;
  native package values remain available separately. This does not authorize
  treating parameters previously estimated from the same data as externally fixed.
- corHMM 2.8 does not expose optimizer convergence codes. Successful execution
  remains **not reported**, not **converged**. Fixed rates are not optimized.
- Fixed-node fits cannot generate histories: native fitting and makeSimmap node
  clamps have not been shown to use equivalent conditioning.
- Incomplete observed combinations with `collapse=FALSE` are rejected. Native
  2.8 counts states using observed indices/observed combinations in different
  routines, giving inconsistent dimensions. A real native reproduction is in
  `expanded09/unobserved-full`. RASP neither silently collapses nor repairs the
  likelihood algorithm to conceal this upstream incompatibility.
- At most 64 joint states; at least two identifiable states per character.
  Independent mode currently uses one hidden category and ARD; custom matrices
  handle other explicit rate constraints. Native `p` fixes all rates, not an
  arbitrary fixed/free mixture. No tree-set aggregation or automatic model search.
- Weave still uses the complete observed-combination projection. Its State x Event
  entry still requires two observed states. No corHMM conditional-null test or
  individual-character projection was introduced by this work.

## Verification

Evidence root: `D:/RASP5-Weave-Evidence/corhmm-expanded-20261102`.

- `legacy03`: 14 original integration groups, exit 0. Native/direct numerical
  agreement, multiple workers, literal/Unicode states, public primates data,
  invalid outputs, root display, GUI, reopening, cancellation and rollback.
- `expanded10`: 14 extended groups, exit 0. Real native runs for dependent,
  independent, custom fixed, joint, scaled, none, hidden and multi-character
  hidden models; missing/ambiguous tips; direct native replay; snapshot reload;
  actual history samples; fixed-node conditioning and explicit history block;
  absent-combination collapse/rejection; standalone multi-character GUI runs.
- `ui150-final2`: exit 0. 150% DPI screenshots of all three tabs, exact editor
  round trip, stale state-order reset, invalid constraints, 13 Python syntax checks.
- Independent reviewer found a root-prior source-binding gap. The project
  statistics and native RDS root are now both checked. `expanded10` tests changed
  source root weights, native RDS disagreement, and rehashed incorrect allowed
  tip states; each is rejected.

- `histories04`: 10 original history groups, Python exit 0 explicitly captured.
  Native seeded replay and independent root checks; worker determinism; strict
  sampling-limit failure; public primates; effective branch floors; Unicode;
  corrupt outputs; GUI SVG/PDF/CSV; packaged/relocated offline reopen; live cancel.
  Earlier runs completed their assertions but exited nonzero during Qt teardown.
  The harness now drains top-level widget deletion before QApplication teardown;
  this full rerun confirms both the assertions and clean exit. No history samples
  or expected scientific results were altered to make it pass.

Total: 38 integration check groups plus the editor/syntax checks. These are
executable workflow checks, not a claim that every exported corHMM helper or
every possible scientific model is covered. Independent review was completed;
its confirmed root-prior finding was fixed and regression-tested. No new
large-scale Weave calibration or power experiment was run.
