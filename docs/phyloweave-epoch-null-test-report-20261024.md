# Known-epoch null validation: executable evidence, 2026-10-24

## Conclusion and scope

The developer experiment now runs a known piecewise-constant binary Q(t) null
generator through the existing homogeneous ARD Mk refit, SIMMAP and Weave
pipeline. Two frozen-code, native-engine pilots completed and passed offline
replay. This demonstrates an operational experiment, not general calibration,
established power, or a new empirical Q(t)-estimation method.

The scientific protocol and interpretation boundaries are in
[the protocol](phyloweave-epoch-null-validation.md).
Existing homogeneous null experiments and fixed-A forward designs were retained.
No installer or GUI analysis mode was added.

## Experiment design

- Fixed eight-tip tree, root age 3 and total branch duration 14.
- Geographic model DEC, exclude null range, maximum range size 3, d=0.2,
  e=0.1, j=0. Trait multipliers m(0)=1 and m(1)=1 or 3.
- Trait root probabilities 0.5/0.5. Geography is generated from all seven
  nonempty ranges with equal probabilities. Both reconstruction root priors are
  equal, matching generation; old fixed-A experiments were not overwritten.
- Ages 1-3: q01=0.05, q10=2. Ages 0-1: q01=2, q10=0.05. The recent directional
  dispersal matrix is `[[0,0.1,0.1],[10,0,10],[1,1,0]]`; the older matrix is
  0.01 times that matrix. Opportunities for the same legal range therefore have
  a 100-fold temporal contrast when nonzero.
- Eight prespecified outer IDs per scenario, B=19 per arm, K=8 reconstructed
  histories per engine, four workers per campaign. The two scenarios have
  independent outer-generation seeds.
- Every eligible dataset is evaluated against three nulls: `known_epochs`,
  `known_time_average` and `fitted_homogeneous`. The middle arm averages the true
  Q(t) by tree lineage-time, not by observed trait occupancy.
- Observed and accepted null data both use homogeneous ARD Mk fitting and
  SIMMAP. The same observed fit and fixed geographic histories are shared by
  the three arms. Null generation does not regenerate geography.
- Each route compares its own observed mean U with its own null mean U values.
  Scores use `(1 + count(S_null >= S_obs))/(B+1)` and the trigger is `<=0.05`.
  Ties count as extreme. Histories within a dataset are not independent outer
  replicates. The four routes are separate diagnostics, not a multiplicity-
  adjusted joint decision.

## Final native campaigns

All paths below are relative to `E:/RASP/_weave_evidence/epoch-20261024`.

| Item | m(1)=1 | m(1)=3 |
| --- | ---: | ---: |
| Campaign directory | `pilot-null-reviewed` | `pilot-three-reviewed` |
| Prespecified outer datasets | 8 | 8 |
| Monomorphic outer datasets, retained | 2 | 2 |
| Eligible completed outer datasets | 6 | 6 |
| Geographic fits reporting convergence | 6/6 | 6/6 |
| Failed outer reconstructions/audits | 0 | 0 |
| Inner generation attempts, all arms | 412 | 418 |
| Rejected monomorphic inner attempts | 70 | 76 |
| Accepted inner datasets | 342 | 342 |
| Completed native inner refits | 342 | 342 |
| Inner fit failures or incomplete tests | 0 | 0 |

Null-scenario monomorphic outer IDs were 1 and 7; multiplier-three IDs were
1 and 4. They were not replaced and are not counted as nonsignificant tests.
All 830 inner attempts remain on disk, including 146 rejected histories.
The 684 accepted inner datasets all underwent real native refitting. Observed
refits and initial outer reconstructions are additional, not included in 684.

The geographic engine was biogeo-rs `0.1.7-dev.20260930`, with SHA256
`8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9`.
R used the existing bundled phytools pipeline. Fits, requests, inputs, engine
metadata, histories, diagnostics and source fingerprints are retained in the
campaign directories. Geographic convergence was checked separately from
process completion.

## Exploratory trigger counts

Each entry below is triggered tests / analyzable outer datasets. The denominator
is six, not eight, and not the number of history pairs or inner simulations.

| Scenario / null | True X, true Y | Reconstructed X, true Y | True X, reconstructed Y | Both reconstructed |
| --- | ---: | ---: | ---: | ---: |
| m=1, known epochs | 0/6 | 0/6 | 0/6 | 0/6 |
| m=1, known time average | 0/6 | 0/6 | 1/6 | 0/6 |
| m=1, fitted homogeneous | 0/6 | 0/6 | 1/6 | 1/6 |
| m=3, known epochs | 2/6 | 0/6 | 1/6 | 1/6 |
| m=3, known time average | 3/6 | 0/6 | 1/6 | 0/6 |
| m=3, fitted homogeneous | 3/6 | 0/6 | 0/6 | 1/6 |

For the both-reconstructed, known-epoch route, exact binomial 95% intervals
are [0, 45.93%] for 0/6 and [0.42%, 64.12%] for 1/6. These are too wide to
establish false-positive control or estimate useful power. In particular,
0/6 does not mean a zero false-positive rate. Paired arms share data and seeds;
these counts do not establish a significant difference between null models.

The pilots also do not support a single estimate of how much of a threefold
effect survives reconstruction. Of 48 observed both-reconstructed history pairs
per scenario, the RR statuses were:

| Scenario | Finite | Positive infinity | No events |
| --- | ---: | ---: | ---: |
| m=1 | 35 | 5 | 8 |
| m=3 | 30 | 18 | 0 |

All statuses and finite summaries are saved. A median restricted to finite RR
values must not be presented as overall effect recovery. The test statistic S
remains defined for these pilot cases. The eight-tip tree, limited event counts,
K=8 reconstruction sampling and B=19 rank resolution all constrain interpretation.
Independent BGB reconstruction also omits the generative trait-dependent
expansion multiplier, so route differences combine reconstruction uncertainty,
model misspecification and sampling variation, not just information loss.

## Executable checks

- `checks-reviewed/report.json`: all 12 new check groups passed. This includes
  strict model/tree validation, exact boundary ownership, serial/four-worker
  equality, inherited roots, fossil ages, rejection/attempt limits, ties,
  incomplete scores, period opportunities and fingerprint validation.
- 24,000 branch draws were compared to an independently coded analytic binary
  CTMC transition calculation, applying older and then younger transition
  matrices. Maximum endpoint-frequency discrepancy was
  0.0029807655697821067. This is Monte Carlo discrepancy, not a numerical solver
  tolerance or a proof of all simulation properties.
- `static-regression/report.json`: existing Weave checks passed, including all
  six models, include/exclude, R and Rust saved histories, real full/compact/
  sharded native runs, GUI responsiveness, save/reopen, cache invalidation,
  failure rollback and cancellation. The report contains 17 check records,
  including its final completion marker.
- `homogeneous-null-regression/report.json`: all 15 existing check groups
  passed, including 1,200 known-history controls, serial/multiworker equality,
  same-K aggregation, R/Rust geography, unreplaced fit failures, zero acceptance,
  offline validation and actual child-process cancellation.
- `forward-cancel-reviewed/report.json`: all three cancellation groups passed,
  including cancellation of an actual native child.
- `verify-null-reviewed.json` and `verify-three-reviewed.json`: both offline
  verifiers exited successfully. They validate completion receipts, replay all
  830 attempted trait histories from recorded Q(t) and seeds, check tip data and
  acceptance decisions, recalculate U from N/E, recalculate S, and independently
  count inclusive upper-tail ranks. No native engine was called by this check.
- Final campaign summaries and every per-dataset score exactly match the earlier
  pilots after the lifecycle and metadata fixes. Only the frozen-code
  `*-reviewed` campaigns are the final reproducibility artifacts.
- Final `py_compile` checks passed for all six Python files under the actual
  RASP5 Python 3.6 runtime. The scoped conflict-marker/trailing-whitespace check
  found no matches.

## Independent review and retained development evidence

One fresh independent reviewer inspected the change against the requested
experiment. Two P2 findings were corrected before the final pilots:

1. Native deep/replay inspectors now share tracked-child cancellation with
   reconstruction. Regression checks terminate a real child and preserve
   cancelled, not successful, audit status.
2. Accepted-data fit failures are not replaced; incomplete test status and
   inner fit failures now propagate to a nonzero batch exit even if the outer
   reconstruction completed.

During development, a relative `__file__` provenance-path failure and the reused
homogeneous service's simulation-seed metadata were also corrected. Final
offline replay verifies the actual epoch-generator seed in both the audit and
each saved replicate. Earlier probe failures and pre-review pilots remain on
disk and were not rewritten or counted as final successful evidence.

## Remaining work

The narrow missing capability requested here is implemented: known Q(t) null
generation with matched environmental schedules and unchanged reconstruction.
There is still no estimation of empirical Q(t), epoch SIMMAP, or broad
false-positive/power validation. Production opportunity support added here is
limited to fingerprint-bound dispersal-matrix-only strata; other modifiers and
period range constraints are explicitly unsupported.

The next statistical stage should increase independent outer datasets and tree
sizes/diversity, retaining the same fixed protocol, all rejection/failure
denominators and all RR statuses. Larger ensembles and inner replication can
then assess reconstruction sampling and rank resolution. Fixed-A roots and
estimated/misspecified Q(t) require separate scenarios rather than silently
changing this experiment.
