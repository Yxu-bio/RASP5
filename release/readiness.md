# RASP5 release verification

Development checkpoint, 2026-12-03. Making the source available is not a release gate pass. The tree, examples and verification scripts belong to this repository; development evidence folders, users' projects, private source material, separately maintained engines and installers do not. Do not retag an earlier binary as this source build.

| Surface | Evidence needed before declaring the release ready | Current evidence or outstanding work |
| --- | --- | --- |
| Source and installation | Clean checkout: compile, import, run the desktop shell, verify data checksums and notices. Verify a clean Windows installation with the proposed runtime and engine inventory separately. | Source checks and tutorial reader are available; the dated engine and installer evidence is not current installer verification. |
| Project lifecycle | Create, import, cancel, switch, move, reopen and recover a project with Unicode paths. Input identities, model settings, logs and results must survive reload or produce an actionable error. | Project and cancellation regression drivers exist. Recheck the complete user path on this checkpoint. |
| Data and geography | Single/posterior trees, ranges, traits, occurrences, polygons, names, units, ambiguous inputs and missing taxa. No guessing a scientific interpretation to make an import pass. | Exercise both project import and adding a missing input inside an analysis. |
| Distribution reconstruction | DIVA, DEC/Lagrange, BioGeoBEARS, biogeo-rs, BBM, BayArea, model and tree-set comparisons; independent outputs, matching node identities, consistent root weights when comparing likelihoods. | [Empirical audit](../docs/empirical-reconstruction-audit-20261130.md). BBM fixed frequencies corrected; the November four-chain BayArea run still missed its drift threshold. |
| Trait reconstruction | Discrete, continuous, both history samplers, tree sets, corHMM and DTT. Test result and node semantics, uncertainty, cancellation and old-project replay. | [Binary sampling checks](../docs/bayestraits-external-validation.md): node improvement is not a pass for native rate means. Multi-state efficiency is still unverified. |
| Regional and event workflows | Run input-to-result, BSM, sources, regional joint histories, statistical tests, plots and saved-project reopening on a matched regional dataset. | Use the [17-clade Ding case](../docs/regional-ding2020-case-20261114.md). No dependency on unreleased author scripts or the not-yet-integrated SSE engine. |
| Viewer and exports | Default and large trees; view modes, node identities, branch units, annotations, colors, pan, exports and saved layouts. Profile blocking work on the UI thread. | Include the large-tree comparison dialog and tree display; source compilation alone does not exercise either. |
| Documentation and support | Open each tutorial offline, follow current menu paths, verify downloadable inputs, licenses, actual results, and the limits the user sees. | [Chinese tutorials](../docs/tutorials/zh-CN/README.md) and [input sources](../examples/tutorials/README.md). |

Keep existing decisions in scope: only descriptive state coexistence is open for new PhyloWeave analyses; old results must remain readable. Verify the [closeout decision](../docs/phyloweave-roadmap.md), not abandoned experiments as new product features. Record failures and reruns separately. Record final distribution checks before issuing a release, not as a side effect of pushing the source.

## Checkpoint evidence, 2026-12-03

- The source check compiles 543 first-party Python files and verifies 535 tutorial manifest entries. Two clean index checkouts (Git automatic line-ending conversion off and on) agree. The six public tutorial cases contain 41 byte-verified inputs; the parser-only five-area variant is not the four-island Psychotria example.
- Windows desktop: new project (eight groups); first import and project creation (eleven groups, including real DEC, cancelled creation and 1,534-tip import); cancellation of real engine workers followed by a successful fresh DEC analysis. These do not test a clean installer.
- The 26-chapter tutorial was checked against 28 archived primary runs and six downstream result tables. Historical runs are not new runs of corrected engines; the 2026-11-10 BBM result is explicitly marked as using estimated frequencies.
