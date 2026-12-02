# GUI and Regional Assembly workflow checkpoint

Date: 2026-11-17. Local source changes only; no package or release built.

## Nine interface changes

| Problem | Implemented behavior |
| --- | --- |
| Methods mixed with engines | Analysis inputs select a question, single tree/tree set, then an applicable method/engine. Existing internal method IDs and menu shortcuts remain compatible. |
| Node summaries hide support meaning | Discrete summaries show top state and support; DIVA retains equally optimal range terminology; continuous results retain continuous values. |
| Large-tree overview hides uncertainty | The dominant-state share is colored; remaining support is white. Selecting a node retains the full result. No probability values change. |
| Similar runs are indistinguishable | Default labels include input/model context; users can rename runs. Names persist and failed writes roll back. |
| Parameter overload | DEC and R BioGeoBEARS start with a basic summary, retaining geographic/time and fossil settings in separate tabs. Rust optimization controls have a separate tab; null range, maximum size and root-prior choice remain visible. No engine defaults change. |
| Repeated manual taxon checks | Matching runs after inputs change; a compact summary is shown, with detailed mismatches expandable. Run validation remains mandatory. |
| Overloaded tree toolbar | Layout options and export formats are grouped; result-specific tools appear only for applicable results. |
| Figure save confused with analysis save | Figure changes have a visible dirty state and Save Figure action. Close/result/project changes offer Save, Discard or Cancel; failed saves do not count as saved. Image export is not figure persistence. |
| Duplicate overview actions | Import and analysis remain in their primary locations. The overview shows readiness; example actions explicitly create a project or copy data. |

## Regional scientific organization

The primary object remains a regional analysis over supplied history pools:
one clade can have multiple alternative pools, but contributes one sampled history
to each joint replicate. Alternative trees are not independent additional clades.
Region mapping, tree-time conversion to Ma, pool weights and pairing settings remain
the existing saved inputs. A dated event catalogue is a separate, lower-information
input type, not an interchangeable complete history.

The unified workspace has four stages:

1. Study data: import inputs, build histories with existing workers, or select saved
   histories / a dated event catalogue.
2. Assembly history: open saved studies; select the question, biological quantity
   and temporal summary independently.
3. Statistical tests: node randomization using all eligible original nodes and
   explicitly node-mapped events.
4. Geographic associations: existing R-INLA models using supplied clade-region
   tables, covariates and defined lineage-time exposure.

The last two stages can record a related assembly object and its SHA256 in the
request, persisted result and project run inputs. This is provenance, not a claim
that their supplied tables were automatically derived from the assembly result.
Independent supplied tables remain supported. No branch event is silently changed
to a node event; no resident count is substituted for lineage-time exposure.

### Quantities and units

- Event contributions per bin and cumulative contributions are counts, potentially
  fractional when route uncertainty is allocated probabilistically.
- Dividing contributions by starting regional residents and bin duration gives a
  descriptive normalized frequency, not a fitted dispersal/extinction parameter.
  Zero exposure stays unavailable rather than becoming zero.
- Resident counts describe reconstructed sampled lineages, not total richness
  corrected for missing or extinct species.
- Local resident-lineage gain is not every speciation event; outgoing contribution
  does not imply disappearance from the source region.
- Dated-interval overlap can count one interval in several bins. It is neither an
  event probability nor a total event count.

These definitions have a versioned shared representation in
`domain/models/regional_analysis_definition.py`. New project results record it;
view exports include the selected definitions and source SHA256. Older results
are read without rewriting their files. Historical calculations, pairing,
smoothing, root-prior conventions and model semantics remain unchanged.

## Verification

Evidence root: `D:/RASP5-tests/ux-workflow-20261117`.

| Executable | Scope |
| --- | --- |
| `tools/run_interface_style_checks.py` | Seven native UI groups and screenshots |
| `tools/run_analysis_flow_checks.py` | All registered configuration forms; two actual DEC fits, an R BioGeoBEARS single-model fit and a six-model comparison through the reorganized inputs; explicit and legacy null-range choices retained |
| `tools/run_home_navigation_checks.py` | Welcome, narrow/short windows, input-return navigation, search, tutorials and examples at 100% and 150% display scaling |
| `tools/run_ux_workflow_checks.py` | All method selections, automatic matching, run-name persistence, figure save/cancel/failure/reopen, overview support, regional selector and worker provenance |
| `tools/run_topology_legend_checks.py --large` | Rectangular/circular topology, draggable legend, exports, actual 1534-tip tree; input lengths and probabilities unchanged |
| `tools/run_regional_plot_checks.py` | Existing real 17-clade THH results: unchanged unsmoothed statistics, supported summaries and PNG/SVG/PDF/CSV exports |
| `tools/run_regional_completion_checks.py --part node` | Exact small examples, 100 randomizations, deterministic replay and tamper detection |
| `tools/run_regional_completion_checks.py --part predictors` | Actual R-INLA fit and independent direct-fit comparison |

The workflow check executes assembly, node-test and R-INLA workers, reloads saved
results without launching an engine, and tests failed input and cancellation.
The fresh independent final review found two dirty-figure protection gaps:
cached-result replacement and a host close rejected by a running task or failed
project save. Both were fixed and have executable regressions in
`workflow-reviewed`: background refresh cannot replace unsaved edits; explicit
replacement honors Cancel; a refused close retains the unsaved state.
The 17-clade check reuses saved real analyses; it does not claim a new fit or a
reproduction of unavailable author-specific data. Test-only fixtures are not
paper results.

## Boundaries

This change organizes existing scientific functions; it adds neither a new
diversification model nor a new global significance test. Node envelopes remain
pointwise comparisons. Geographic associations are not causal effects. Dedicated
inputs for those stages are still required. PhyloWeave remains outside this work.
