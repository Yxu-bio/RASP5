# corHMM Native Fixes, 2026-11-03

Historical record only. The patched engine, its build script and live adapters
were removed on 2026-11-04. See [the author-version replacement](corhmm-upgrade-20261104.md).

## Implementation

The user's instruction supersedes the earlier workaround that rejected
unobserved combinations. The actual bundled native R package is now **2.8.0.1**,
a local patched build of official CRAN 2.8, not an upstream release. The three
fixes work in direct native calls without RASP's private history adapter:

1. Numeric root vectors and NULL no longer enter vector-valued scalar `if`
   expressions; uniform roots have the correct length. Numeric weights are
   dimension/finite/nonnegative/positive-total checked and normalized. Yang and
   Maddison-FitzJohn behavior is preserved.
2. `makeSimmap` passes the complete Q state order to its native duration-table
   formatter. Unvisited states retain zero columns; numeric IDs above nine are
   not lexically reordered. The path sampler, paths and event times are unchanged.
3. `getStateMat4Dat`, `corHMM`, `ancRECON`, history conditioning and the internal
   rate builder consistently use the selected full/observed state alphabet.
   The internal rate builder forwards collapse instead of reverting to TRUE.
   RASP's old preflight refusal is removed. No fake taxa, altered observations,
   hidden state removal or GUI likelihood implementation is used.

At the time, overlay sources and a build procedure lived in
`vendor/corhmm` (since removed). Native source version, archive SHA256,
overlay hashes and installed-package hashes are recorded by the build. Original
package backup: `D:/RASP5-Weave-Evidence/corhmm-native-fixes-20261103/original-library`.
No installer was rebuilt. Saved original 2.8 results remain readable; original
source artifacts are not rewritten.

The strict rejection of a shortest-path substitute after the native sampler
exhausts its limit remains a separate scientific-integrity policy. Fixed-node
history conditioning, unreported optimizer convergence and other existing
boundaries are not relabeled as fixed by this work.

## Validation

Evidence root: `D:/RASP5-Weave-Evidence/corhmm-native-fixes-20261103`.

- `native-final`: seven direct native test groups, exit 0. Original source defects
  reproduced before the corrected functions were exercised. Numeric/NULL/flat/
  fixed/Yang/MaddFitz roots agree with independent matrix-exponential pruning.
- Six missing-final-combination configurations (ER/SYM/ARD x one/two categories)
  match independently calculated lnL and every internal marginal probability;
  actual native histories cover the entire state alphabet.
- Full state space also works for joint/scaled/none, custom indices and
  ambiguous/missing observations. Existing complete-state fits are bit-identical
  to untouched upstream functions. Twelve-state mapped-edge summaries retain
  zero columns and match raw path durations; paths replay bit-identically using
  the original native sampler under the same seed.
- Nonuniform hidden-category rates and a root fixed entirely to an unobserved
  combination are covered. Malformed, nonfinite and overflowing numeric-root
  inputs are rejected explicitly.
- `legacy01`: 14 original standalone integration groups, exit 0.
- `expanded01`: 14 extended integration groups, exit 0, now executing a real
  unobserved-full fit, save/reopen and histories instead of expecting rejection.
- `histories02`: 10 full history integration groups, exit 0, including original
  same-seed replay, public primates, Unicode, malformed-output rejection, GUI
  CSV/SVG/PDF export, moved-project offline reopen and live cancellation.
- `compatibility01`: five groups, exit 0; original saved 2.8 fits/histories replay
  exactly without rewriting sources. The final input-validation build is also
  exercised by `native-final`; `compatibility-final` repeated all five groups
  against that final installed build, exit 0.
- `ui150`: 150% DPI editor round trip/state-order reset and 13 Python syntax
  checks, exit 0. Independent review found no defect in the three native fixes;
  an additional read-only missing-interior-combination check passed for one and
  two hidden categories. Original archive, patched sources and installed-package
  hashes were checked. A final malformed-root validation guard was added and
  tested after that review; it does not change accepted inputs' calculations.

## Root Terminology Clarification

In biogeo-rs, `flat` and `equal` are deliberately distinct: the Rust implementation
in `crates/biogeo-core/src/pruning.rs` constructs weights 1 and 1/N respectively.
For the same state alphabet and parameters, lnL(equal) = lnL(flat) - log(N),
while normalized root posteriors coincide. This normalization convention must
remain consistent across a comparison. It is not a native defect.

In corHMM, numerical vectors are normalized by the fitting API. The former RASP
configuration alias `flat` meant Equal; it was not an official fitting flag.
New RASP configurations use `equal` and the official numeric vector interface.
These engine-specific meanings must not be conflated or globally renamed.
