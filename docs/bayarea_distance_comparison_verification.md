# BayArea distance comparison: verification record

Verified on 2026-09-14, Windows 10, Python 3.6/PyQt5, using the existing
`BayArea v1.0.3 (RASP patched)` executable. The comparison implementation did
not require an engine rebuild or default/model change. A subsequent focused
initialization repair is documented separately below.

## Executable checks

```
E:/Anaconda3/envs/RASP/python.exe -B tools/run_bayarea_comparison_checks.py --workdir D:/RASP5_BayArea_Comparison_20260914/checks_final
```

The work directory must not already exist. All scratch inputs, engine outputs,
temporary Qt data and screenshots are placed there. The test requires Rscript
on PATH for the numerical reference; the RASP application does not need R for
this feature. The historical-case check also requires the retained benchmark
at `runs/benchmarks/bayarea_convergence/psychotria_distance_norm_4chain_long_20260829_172322/chains`.
Raw benchmark files are local, ignored artifacts, not supplied by a Git checkout.

All nine check groups passed:

| Check | Evidence |
| --- | --- |
| Numerical reference | Python bandwidth, direct Gaussian density and ln BF agree with R to relative tolerance 1e-10 (absolute 1e-12); R FFT density agrees within 0.2%. Normal, half-normal and tied-quartile cases tested. |
| Analytical checks | Known normal density, half-line factor of two, and matching prior/posterior Cauchy cases (BF near 1) pass. Constant, empty, wrong-support and sparse-zero traces do not produce misleading BF values. |
| Historical chains | Four 5M-cycle Psychotria chains retain 18,004 draws at burn-in 500,000. BF 1.1836596637, ln BF 0.1686110489. Increasing burn-in decreases the retained count. |
| Invalid sources | Wrong model, missing/duplicate chains, changed prior, truncation, raw options, excessive burn-in and malformed samples produce an explicit unavailable report. No silent sample dropping. |
| Fresh engine | Two positive-only Psychotria chains and one signed chain, each 500,000 cycles/sample interval 100/burn-in 50,000, completed. Positive-chain burn-in reparse to 100,000 changes 4,501 to 4,001 retained draws per chain. Short-chain reports carry diagnostic warnings. |
| Persistence | Snapshot read/write preserves reports and every node payload; copying the entire project rebases source paths and gives the same recalculated ln BF. |
| Visible Qt | The actual result toolbar opens the five-tab dialog; normal, 640 x 480 and maximized windows render; JSON/CSV exports and background recalculation pass. The action is hidden for a non-BayArea result. |
| Existing-result GUI | A result without a comparison is opened through the main window, recalculated and saved; only its report field changes. The workspace updates, a reopened project retains the report, failed saves restore the original snapshot, wrong object/project identifiers are ignored, export cancellation/failure is handled, and repeated dialogs close. |
| Unsuccessful recalculation | Missing raw files leave the existing report and saved snapshot unchanged, emit no save signal, and display an explicit failed-recalculation message. The old report remains exportable. |

Project-save and export failures are intentionally injected exceptions. The
GUI tests use real visible Qt widgets and QtTest, not a mock rendering layer.
The automated file-dialog selection is substituted for cancel/failure tests;
manual interaction with the Windows file picker was not tested here.

The `checks_final/report.json` file records the checks and real reports. Screenshots
include `gui_tab_0.png` through `gui_tab_4.png`, `gui_small.png`,
`gui_maximized.png`, `gui_project_saved.png`, and `gui_recalculation_failed.png`.

The existing `tools/run_result_table_checks.py` also passed all 18 checks on a
D-drive copy of the Anolis demonstration project. It covered DEC, DIVA,
BioGeoBEARS, BSM and trait result tables, input ownership, filtering/sorting,
missing files, asynchronous loads, and a 15,340-row fixture. Evidence is in
`D:/RASP5_BayArea_Comparison_20260914/result_table_regression/report.json`.

A fresh independent final review identified the failed-recalculation overwrite
case; the dialog now preserves the saved report, and the final executable
suite includes that regression. The review reported no other actionable
findings. Python 3.6 AST checks and `git diff --check` also passed.

## Earlier failed attempts retained

### Synthetic initialization stall (subsequently resolved)

The initial four-taxon/two-area fixture was:

```
((t1:1,t2:1):1,(t3:1,t4:1):1);
t1,t2: A; t3,t4: B
A: 0,0; B: 10,10
```

Two positive-only DISTANCE NORM chains, base seed 20260914, guessed initial
rates enabled, 500,000 cycles and sample interval 100, remained before MCMC.
The log stopped after the tree-reading/initialization output and neither
chain produced cycle samples. Both processes were stopped after several
minutes. Only test-owned processes were stopped.

Evidence is retained under
`D:/RASP5_BayArea_Comparison_20260914/checks_1/project/runs/real_two_area_chain_01`
and `real_two_area_chain_02`. Follow-up isolated zero heuristic initial rates
as the cause and repaired the initializer. The original two 500,000-cycle
chains now finish; valid heuristic and non-heuristic control runs retain
identical sampled outputs. See [initialization fix and tests](bayarea_initialization_fix.md).
The comparison calculation was not responsible, and two-area inputs are not
intrinsically unsupported.

### Incomplete GUI test project (corrected test fixture)

The first project round-trip test registered a synthetic run with an empty
`requested_config`. Opening it raised the existing DISTANCE NORM coordinate
validation error. The test omitted the saved configuration, unlike normal
BayArea run registration, which records `config.to_preset_dict()`.

The fixture now stores its actual coordinates and parameters. The complete
round-trip passes. Coordinate validation was not weakened. The failed fixture
is retained under `checks_3`; it is not an example of a correctly recorded
user analysis losing its coordinates.

## Scope of the evidence

These checks validate numerical implementation and software integration.
They do not establish frequentist calibration, general MCMC convergence or
Bayes-factor accuracy on every biological dataset. KDE bandwidth and samples
near the null can materially affect the estimate. The report explicitly
retains these warnings. Existing INDEPENDENCE mixing limitations are unchanged.

User instructions: [distance-effect comparison](tutorials/BayArea_distance_effect_comparison.md).
