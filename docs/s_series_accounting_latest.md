# S-series Accounting Latest

- Status: **PASSED**
- Run root: `D:\RASP5_sbiogeo_rs_checks\r_backend_accounting_20260928_215912_994954`

| Method | Input | Effective | Failed | Zero contribution | Unmatched clade observations |
| --- | ---: | ---: | ---: | ---: | ---: |
| S-DIVA | 3 | 2 | 1 | 0 | 25 |
| S-DEC | 3 | 2 | 1 | 0 | 25 |
| S-BioGeoBEARS-DEC | 3 | 2 | 1 | 0 | 25 |

Machine-readable report: `D:\RASP5_sbiogeo_rs_checks\r_backend_accounting_20260928_215912_994954\report.json`

## S-BayesTraits (2026-10-07)

MultiState and statistics-only S-BayesTraits use the engine's native multiple-tree
input. Input trees counts the selected, prepared trees after tree
discard/sampling. Effective trees counts distinct tree IDs in the native result
log. Each discrete node's Supporting trees counts distinct tree IDs with a
complete, finite probability vector for that exact reference clade; Logged rows
counts those valid rows. MCMC draws are not additional trees. A clade can have
fewer supporting trees than the global effective count.

ML averages valid tree-specific probability rows. MCMC averages valid logged
rows, conditional on the node having output; it is not an equally weighted mean
over every imported topology. Absence of output is not a zero-probability state.

Regression evidence: `D:\RASP5_SBayesTraits_GUI_20261007`. The earlier 10-tree ML
audit's node 52 has 9 usable trees, not 10.

Continuous Model A/B all-node output now uses two native stages per selected tree,
in parallel under the same cancellable RASP task. Exact matching reference clades
are combined as an equal-tree mixture of full posterior samples. This is not the
native multiple-tree chain used by statistics-only output. Effective trees counts
successful complete per-tree jobs; node coverage counts those successful trees
with the exact clade. Missing clades do not become a larger MRCA or a zero value.
The root retains model-building Alpha samples from each tree. Intervals include
within-tree samples and across-tree differences; they are not percentiles of
tree-specific means. See [continuous tree-set semantics](sbayestraits-continuous-tree-set.md).
