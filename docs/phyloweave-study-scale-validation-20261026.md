# Study-scale validation, frozen before new outcomes

## Purpose

Evaluate the existing separate reconstruction workflow at 100 tips only.
The user replaced the initial 50/100/200 stratification before any native
reconstruction experiment was launched; only tree-generator checks used those sizes.
This is a simulation study of false-positive frequency and power, not a test of
whether a stochastic map recovers the true path. Reconstructed RR need not equal
the generating multiplier. No GUI, likelihood engine or old campaign is changed.

## Design

- One size (100 tips), multipliers 1, 3 and 0.3; 100 independent outer datasets per group.
- Main comparison: multiplier 1 (calibration) versus 3 (promotion power).
  Suppression at 0.3 is a separate lower-tail analysis, never pooled with promotion.
- Each outer dataset has its own seeded phytools `pbtree` pure-birth tree, scaled
  to crown age 3. Tree seeds are shared across multiplier cells; character-history
  and audit seeds differ. This varies tree shapes, but does not represent every
  empirical tree, rate regime or missing-data pattern.
- Constant Q: q01=q10=0.5; independent equal trait and legal-range root priors.
  DEC, d=0.2, e=0.1, j=0, three areas, max range 3, exclude null, unit connectivity.
  Its sole constant period covers ages 0..4, beyond the age-3 root. This avoids
  rejecting round-off root ages such as 3.0000000000000004; it adds no lineage time.
- Primary analysis estimates trait Q and independent DEC d/e from tips. True
  paths and multiplier are never passed into reconstruction. All four routes
  (truth/truth, mapped/truth, truth/mapped, mapped/mapped) remain diagnostic output.
- 19 inner datasets, 32 paired histories per statistic (previous small study: 8).
  History count reduces sampling noise; it does not manufacture missing data.
- S is the mean U across history pairs. Inclusive plus-one rank p <= 0.05.
  Primary promotion/null comparison uses upper tail; suppression uses lower tail.
  Null reports both directional tests separately, not a two-sided 5% procedure.
- Both observed trait states are required. Monomorphic outer datasets are retained
  as ineligible; failed/incomplete results are retained as unavailable, not replaced
  or counted as nonsignificant. Native geographic convergence is checked separately
  from process exit status. Trait optimization lacks an all-fits convergence certificate.

## Decision and resources

The working power target is 80%. At the completed fixed outer target, a marginal
95% exact binomial interval wholly below 80% is evidence of inadequate power in
that cell; wholly above it supports that power target; crossing it is unresolved.
Support additionally requires matched null upper confidence limit <= 10% and at
least 95% outcome availability among eligible datasets. The 10% ceiling is a
prespecified material-inflation screen, not proof of exact 5% calibration. Null
directions must match the alternative. Intervals are not simultaneous across groups.

Use the existing cancellable campaign queue (two jobs, four native workers each),
immutable inputs, receipts, executable hashes, replay and deep result verification.
All evidence and runtime temporary files stay on D. NTFS compression preserves
content hashes; no old evidence is deleted. A completed first 100-tip dataset is a
resource checkpoint and stays in the fixed 100-dataset plan. Time/storage estimates
will be measured there before committing to the complete matrix. Resource stopping
does not produce a power conclusion. No installer change.

Example (the same options must be retained on resume):

```powershell
python -B tools/run_weave_study_campaign.py --output D:/RASP5-Weave-Evidence/study-scale-20261026/n100-m3 --multiplier 3 --through 1
python -B tools/run_weave_study_campaign.py --output D:/RASP5-Weave-Evidence/study-scale-20261026/n100-m3 --multiplier 3 --resume
```

Only support a continued inferential role in the size/effect regimes that pass.
If reconstructed power remains inadequate at 100 tips, investigate joint
trait-dependent inference while keeping standardized histories and descriptive
Weave outputs; do not add map draws indefinitely or label weak inference validated.

## Preflight audit trail

The initial `n100-m3` launch stopped before forward histories existed because
its period ended at exactly 3 while native root age was 3.0000000000000004.
The failed directory remains unchanged. The corrected campaign uses a new output
directory, the same tree/forward/audit seeds, and the explicit 0..4 constant period.
No simulated dataset or test result was rejected based on its outcome.

`n100-m3-v2` completed one full first-dataset resource checkpoint: approximately
220 seconds, 39.2 MB logical / 15.1 MB NTFS-compressed bytes; 19/19 inner datasets
completed and the geographic refit converged. Independent review then required
fixed-100 enforcement and recoverable/cancellable tree preparation. Final runs
use new `*-final` directories with unchanged scientific inputs/seeds; the checkpoint
is not an additional independent replicate. Old checkpoint evidence stays intact.

## Independent Background Run

The original Codex terminal launch was replaced after 100 null datasets and 44
promotion datasets were verified. `run_weave_study_background.py` is launched
through Windows `Win32_Process.Create` with a hidden window and detached process
flags. Its parent was verified as `WmiPrvSE.exe`, outside the Codex process tree.
A real detached child probe completed after its launching terminal command exited.
The single-supervisor file lock rejected a duplicate launch.

The new supervisor waited for the old shell to exit, retained its cancellation
marker under a handoff name, then resumed the same frozen promotion campaign.
Interrupted chunks retain their partial files and repeat the identical seeds;
completed chunks are verified before reuse. The pending suppression group starts
automatically. The simulation implementation and frozen scientific inputs did not
change during this transfer.

Status: `D:/RASP5-Weave-Evidence/study-scale-20261026/background-state.json`.
Logs: `background-m3.log` and `background-m0p3.log` in the same directory.
Creating `BACKGROUND_STOP` there cancels the background supervisor and its child
processes. Closing Codex does not own or terminate this supervisor. Windows must
remain running and awake; this is not an automatic restart-after-reboot service.
