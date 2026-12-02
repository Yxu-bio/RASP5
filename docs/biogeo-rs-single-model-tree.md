# biogeo-rs single-model result tree (development build)

The existing BioGeoBEARS R-package commands remain available. This is a separate,
Windows-only biogeo-rs path. The supplied development CLI is pinned by SHA256 at
`engines/biogeo-rs/dev-posteriors-20260927/`; the reviewed v0.1.0 release is not
replaced. This development build is not yet included in the RASP5 installer.

New Analysis now offers **biogeo-rs** for a standalone single-model optimization.
It uses the engine parameter templates, the same project inputs/task manager,
and saves a v3 fit with ancestral and split posteriors. A completed result tree
can generate BSM from its saved fit without refitting.

In a saved biogeo-rs six-model comparison, select a converged fitted model and
choose **Generate Result Tree...**. RASP5 evaluates that model at its saved fitted
parameters, with the original tree, range data, null-range policy, root prior,
branch handling and geographic modifiers. It does not optimize a second time.
The new run stores its request, source and output inspection logs, an engine v3
result with node and split posteriors, and a RASP5 reconstruction snapshot.
The new result appears under its own analysis; reopening the project exposes
**Open Result Tree** in the comparison and the saved result in Project Explorer.
RASP5 compares replay-required input fingerprints with the source fit and
records SHA256 for every file in the v3 artifact; it rejects a changed artifact
instead of showing a stale saved tree.

Node pies show single-model ancestral range probabilities at the branch top.
The node Information panel reports separate cladogenetic event probabilities.
They are not model-averaged probabilities or BSM event counts. The fit and
fixed-parameter evaluation must replay successfully and agree in model identity
and lnL before the tree is registered. A nonconverged source model is not offered.

Run `python tools/run_biogeo_rs_posterior_checks.py` for the D-drive end-to-end
check, including a direct CLI output comparison, project reopen, actual GUI
button actions and corruption rejection. The v0.1.0 six-model/BSM regression
remains `python tools/run_biogeo_rs_integration_checks.py`.
Run `python tools/run_biogeo_rs_single_model_checks.py` for the standalone
single-model run, v3 BSM and GUI workflow check.

Known limit: the existing tree-view node identity uses `|` as its tip-name
separator. The importer rejects tip names containing `|` or surrounding
whitespace, and repeated internal clades, rather than risking an incorrect
pie-to-node mapping. The engine artifact itself supports such cases; a future
viewer identity change can remove this limit.
