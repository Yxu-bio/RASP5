# corHMM replacement, 2026-11-04

The RASP private library has one corHMM installation: unmodified author version
2.10.5. [Engine and build identity](corhmm-engine.md). The old native source
overlay, patched-package builder and runtime adapters were removed. Existing
project files and historical evidence were not migrated in place.

- Native fit and history state labels now come from the actual rate matrix.
  The fitted tip alphabet is checked against the requested observations. Indexed
  root probabilities, rates and fixed nodes use the matching native order.
- History generation verifies the selected fit's SHA256 and calls the author's
  saved-fit API. Old fit objects are not reused or automatically re-optimized.
  The package's shortest-path substitute is still rejected, not published.
- Fits save the native zero-branch adjustment separately from the 1e-5 floor
  used internally for node reconstruction. Invalid fixed hidden-category rate
  order is not accepted as a likelihood. Missing optimizer status is not success.

Local evidence: `D:/RASP5-Weave-Evidence/corhmm-migrate-2105/`.

| Check | Evidence |
| --- | --- |
| Independent pruning, nonuniform root, 12 fits (ER/SYM/ARD, one/two hidden classes, missing interior/final combination) | `native03/report.json`: absolute lnL difference at most 1.25e-14; node probability difference at most 3.14e-15. A separate 12-state map preserved six zero-occupancy columns and matched branch segments in every column. |
| Native fits and result snapshots | `standalone03/report.json`: 14 groups, including native replay of public primates, parallel starts, cancellation, Chinese paths, invalid AICc rejection and project reopen. |
| Multiple traits/constraints and fixed parameters | `extended04/report.json`: 17 groups, including ambiguity/missing observations, nonuniform root, sparse rates with verified AIC and AICc, valid fixed-node fit-only, blocked native options, four unconstrained node modes and real GUI runs. |
| Native histories | `histories02/report.json`: 10 groups including exact native same-seed histories, serial/parallel equality, strict step limit, Unicode paths, SVG/PDF and offline relocation. |
| Archive and root convention | `equal01/report.json`: five groups; exact uniform weights, offline archive read, old fits rejected before creating a new run directory. |
| Windows actions and exports | `windows02/report.json`: seven groups including opening a real old project, disabling both sampling actions, new real GUI runs, exports, cancellation and source tampering. `ui02` also passed editor and syntax checks. |
| Descriptive Weave | `weave02/report.json`: nine groups; binary/multistate histories paired with R and Rust BSM, observed-state projection, independent time-overlap reference, GUI and offline reopen. |

The author's own `tests/testthat/test-simmap-fit.R` also passed against the
installed library, including more than nine indices, missing states and ambiguous tips.

Independent final review identified four additional conflicts. The independent
rate matrix is now compacted before optimization, preserving all sharing and
counting only active parameters for AIC/AICc. Fixed ancestral observations are
allowed only for single-category fit-only likelihoods: multiple hidden categories
do not enforce a joint clamp, and even one-category reconstruction can ignore a
fixed root elsewhere on the tree. Lewis correction is not offered: an independent
four-tip calculation disagrees with the native conditional likelihood. No
uncorrected run is substituted. Historical configurations remain readable.
In `native03` the unconditional, correct variable-tip and native Lewis lnL
were -2.989500, -2.587615 and -3.170388 respectively. The single-category
clamped fit-only lnL matched the independent calculation; the maximum marginal
node discrepancy was 0.115814. The hidden-category clamp admitted both hidden
states, increasing lnL by log(2). In the independent eight-tip case, six
active rates give AIC 33.112108 and AICc 117.112108.

Limits: fixed-node fit histories remain blocked; RASP never passes literal
NULL/`flat` for an equal root. Equal is numeric 1/N over joint states.
The public engine-bundle audit checked 18 critical files including the native
corHMM code fingerprint. No installer or public package was built. Other engines and Weave's statistical
definitions were not changed.
