# RASP5

RASP5 is a Windows desktop workbench for historical biogeography and ancestral
trait reconstruction. It connects phylogenetic trees, range or trait matrices,
occurrence records, spatial polygons, established analysis engines, normalized
ancestral-state results, and BioGeoBEARS stochastic-mapping events in one
auditable workflow.

This is a development snapshot, not a new installer or a final 5.0 release.
See the [release verification checklist](release/readiness.md) for the
workflows exercised, remaining scientific checks and distribution limits.

The current application interface is English. Chinese/English switching is
planned for a later version; user data and existing raw logs retain their
original text.

## Tutorials

**[完整中文教程与目录](docs/tutorials/zh-CN/README.md)**：从数据导入到分析、结果解读、绘图导出与项目重开。

[离线图文阅读版](docs/tutorials/guide/index.html)：下载仓库后双击打开，无需启动RASP或安装文档工具。
[配套示例数据](examples/tutorials/README.md) · [真实运行结果与图表](docs/tutorials/results/README.md)。
教程针对当前收尾代码；较早公开安装包不一定包含全部入口，本次更新不代表重新发布安装包。

## What is implemented

For PhyloWeave work, start with the
[overall roadmap and current checkpoint](docs/phyloweave-roadmap.md).
It distinguishes the research direction, implemented analyses, validation
evidence, and proposed next steps.

### Ancestral distribution reconstruction

- DIVA and S-DIVA through the RASP-modified DIVA executable.
- DEC and S-DEC through the RASP-patched `lagrange-ng` engine.
- BioGeoBEARS and S-BioGeoBEARS with DEC, DEC+J, DIVALIKE,
  DIVALIKE+J, BAYAREALIKE, and BAYAREALIKE+J.
- BioGeoBEARS six-model comparison and BSM event generation/loading.
- The independent Rust biogeo-rs backend supports single-tree and tree-set fits,
  six-model comparison, posteriors, BSM and conditional source-route probabilities.
- BayArea `DISTANCE_NORM` reconstruction; `INDEPENDENCE` is retained only as a
  compatibility mode and is not recommended.
- BBM through MrBayes.

### Trait reconstruction

- BayesTraits discrete and continuous model workflows.
- `phytools` and corHMM single-tree methods; corHMM also supports hidden-rate
  categories, multiple discrete traits and saved-fit histories.
- S-phytools and S-BayesTraits tree-set reconstruction with explicit clade coverage.
  New ape/S-ape buttons are retired; saved results remain readable.
- Model statistics and ancestral-node estimates are separate outputs.
  BayesTraits continuous-node root sampling is corrected; older affected results
  require a new run. See the [root-sampling fix](docs/BayesTraits_Root_Sampling_Fix_20260914.md).
- Continuous ancestral-state rendering, linked DTT with lineage comparisons and
  variance decomposition, and S-DTT. Publication-style A/B/C exports remain experimental.
- Discrete stochastic histories from phytools/corHMM. PhyloWeave is in closeout:
  only descriptive State x State remains available for new analyses; event
  association and research-null entries are hidden, with old results readable.

### Spatial and event workflow

- Occurrence and polygon import with QA, taxon matching, and range encoding.
- Region GeoJSON Builder for template-based or user-defined regionalization.
- BSM event tables, event-through-time summaries, dispersal networks, circle
  layouts, and map-based network editing.
- Large-tree result rendering and export using the bundled vendor ETE3 code.

`Lineage Range Dynamics` is a sealed prototype and is intentionally absent from
the public menu. It is not part of the RASP5 5.0 release scope.

## Repository and engine bundle

RASP5 has separate source and engine layers:

1. This Git repository contains first-party Python/R wrapper source, fixtures,
   tests, documentation, engine patches, and release manifests.
2. A separately built Windows x64 engine bundle supplies external executables,
   the R runtime, and installed R packages under the expected `engines/` paths.
3. The Windows staging and Inno Setup workflow combines a source snapshot with
   the verified runtime and engine bundle. A same-host development installer
   has passed installation and engine smoke tests; clean-machine release gates
   remain open.

See [release/README.md](release/README.md) and
[release/THIRD_PARTY_ENGINES.md](release/THIRD_PARTY_ENGINES.md). A source clone
without the matching engine bundle cannot run all analyses.

## Development runtime

RASP5 5.0 freezes the validated Windows runtime at Python 3.6.13, PyQt5 5.15.4,
NumPy 1.19.2, and Matplotlib 3.3.4. This is a release-stabilization decision,
not a claim that Python 3.6 remains suitable for long-term maintenance. Runtime
migration is deferred until after the 5.0 release because it changes the native
Qt/ETE3 boundary and must be validated independently.

The reproducible development specification is
[`environment-windows-py36.yml`](environment-windows-py36.yml). ETE3 must not be
installed separately: RASP5 loads its bundled vendor copy from
`infrastructure/tree/backend/ete3_vendor`.

Start the application from the repository root:

```powershell
conda activate RASP
python -m app.main
```

The current validated local interpreter is Python 3.6.13. The GitHub source CI
uses a supported Python only for syntax, metadata, and dependency-free contract
checks; it does not replace Windows engine or GUI validation.

## Basic workflow

For persistent work, start with **File -> New RASP5 Project...**. Enter a
project name, choose its parent **Location**, and click **Create**. RASP5
automatically creates and opens the child folder shown under **Project folder**;
you do not need to create that folder yourself. The suggested name is `New
Project`, or `New Project 2` and so on when already taken. Existing folders are
never overwritten. Use **Open RASP5 Project...** to reopen an existing project.

Imported
trees, tree sets, and matrices become project objects; DIVA/S-DIVA, DEC/S-DEC,
and BioGeoBEARS/S-BioGeoBEARS runs keep their inputs, requested/effective
parameters, logs, and native outputs. BayArea and BBM use the same persistent
run/result lifecycle. A
BioGeoBEARS result can create a linked BSM event set, while an existing BSM
bundle can be copied into the project as a standalone result. Spatial Data
Manager can also persist occurrence sources, effective area definitions,
the generated range matrix, and its assignment audit. A manually imported
range matrix can explicitly attach or detach a compatible area definition for
map visualization. Edited BSM circle/map layouts can be saved as downstream
project objects and reopened with their linked BSM result. Moving the complete
project folder does not break these relative links. A selected run can be
exported with its upstream dependencies, or explicitly deleted with downstream
reference checks. `Clear Project Cache` never removes completed run folders. See
[the project workflow v2 guide](docs/RASP5_project_workflow_v2.md).

The original projectless session workflow remains available:

1. Load a reference/consensus tree or a tree collection.
2. Load a matrix containing binary geographic areas or trait columns.
3. Select the relevant column profile in the matrix.
4. Choose an analysis under **Ancestral Distribution Reconstruction** or
   **Trait Reconstruction**.
5. Review the method configuration, run log, native engine artifacts, and the
   normalized result view.
6. Generate or load BSM events separately when event-level inference is needed.
7. Export tables and figures together with the analysis run directory.

Each primary engine run writes `rasp5_provenance.json` before launching the
child process. It records the RASP5/runtime identity and the actual engine or
wrapper hashes, including whether they match the release manifest.

Spatial records and polygons are managed through **Spatial Data Manager**.
They can be used to construct a binary range matrix and to provide area names,
colors, centroids, and map geometry for event-network visualization.

## Validation

Run the dependency-free source gate:

```powershell
python tools/run_release_source_checks.py
```

On the validated Windows development machine, also run the public engine audit:

```powershell
python tools/build_engine_bundle.py audit --channel public
```

The authoritative task book and evidence reports are:

- [RASP5 task book](docs/RASP5_%E4%BB%BB%E5%8A%A1%E4%B9%A6_20260822.md)
- [WP1 test evidence](docs/WP1_%E6%B5%8B%E8%AF%95%E4%BA%8B%E5%AE%9E%E6%8A%A5%E5%91%8A_20260827.md)
- [WP2 numerical baselines](docs/WP2_%E5%8F%82%E6%95%B0%E4%BC%A0%E6%92%AD%E4%B8%8E%E6%95%B0%E5%80%BC%E5%9F%BA%E5%87%86_20260827.md)
- [WP5 spatial/BSM closure](docs/WP5_spatial_bsm_closure_20260828.md)
- [GUI audit Phase 4 closeout](docs/GUI_Audit_Phase4_20260907.md)

Compact regression datasets are organized under `data/benchmarks/` and
`data/fixtures/`. Runtime outputs belong under `runs/` and are intentionally not
versioned.

End-to-end GUI workflows are documented in:

- [Psychotria ancestral-range reconstruction](docs/tutorials/Psychotria_end_to_end.md)
- [BayArea DISTANCE NORM multi-chain convergence](docs/tutorials/BayArea_distance_norm_convergence.md)
- [Primate trait reconstruction](docs/tutorials/Primate_trait_end_to_end.md)
- [Current BayesTraits scope and output interpretation](BayesTraits功能说明与新旧差异说明.md)
- [Dore Ponerinae spatial and BSM workflow](docs/tutorials/Dore_spatial_bsm_end_to_end.md)

## Scientific and software boundaries

RASP5 orchestrates and validates established engines; it does not claim that
their underlying DIVA, DEC, BioGeoBEARS, BayArea, BayesTraits, MrBayes, ape, or
phytools algorithms were invented by RASP5. Cite the original method and engine
papers appropriate to every analysis, in addition to RASP/RASP5.

The RASP5 first-party source is distributed under the MIT License. Bundled
engines and R packages retain their own licenses and attribution requirements;
the root license does not relicense them.

## Citation

Citation metadata is provided in [`CITATION.cff`](CITATION.cff). The current
author list and release metadata must be reviewed once more before the first
public 5.0 tag.
