"""Render the measured audit summary without treating missing comparisons as passes."""
import csv
import json
from collections import Counter
from pathlib import Path
import sys


def number(value):return '-' if value is None else '%.8g'%value


def main(root):
    s=json.loads((root/'audit_summary.json').read_text(encoding='utf-8'))
    small=[r for r in s['fits'] if r['dataset']!='rosa']
    cross=[d for r in s['cross'] for d in r['directions'].values() if d['verdict']!='unavailable']
    bsm=s['bsm'];geo=[r for r in s['geography'] if r['status']=='completed']
    pvalues=[m for r in bsm for m in r.get('metrics',{}).values()]
    identical=[r['comparison'] for r in s['identical_tree_cross'] if r['status']=='completed']
    lines=['# RASP5 Rust / Bundled R Cross-Backend Audit','',
        'Date: 2026-09-29. Windows, actual subprocess runs; no production scientific code, defaults, or installer changed.','',
        '## Decision','',
        '**Not fully equivalent as currently configured. Do not present Rust as a numerically interchangeable default replacement for R.**',
        'The strongest observed discrepancies are default optimization/convergence and model eligibility. Fixed-parameter likelihoods and ancestral probabilities are much closer, but some exceed the predeclared strict likelihood tolerance. Stochastic-history marginal event counts did not reveal a difference in the tested fixtures; this is not proof of whole-history distribution equivalence.','',
        '## Scope and Evidence','',
        '- Synthetic 8-tip / 3-area fixture and repository Psychotria (19 tips / 5 areas, including F): six models, include and exclude null range; max range 3 and 4 respectively.',
        '- Default single fits: 24 paired cases. Execution completion, convergence, comparison eligibility and tolerance verdicts are separate.',
        '- Actual production six-model workflow: four paired batches; additional Rust-only 4,000-iteration diagnostic for each batch. No software defaults changed.',
        '- Cross-evaluation at the other backend\'s fitted rates: '+str(len(cross))+' available directional evaluations out of 48 planned. Two BAYAREALIKE+J boundary cases reject the R parameter table, so four directions remain unavailable in this harness.',
        '- Fixed moderate rates: d=0.15, e=0.08, j=0.12 for +J, otherwise 0; all six models and null settings. 512 histories/backend/case; 12,288 total histories.',
        '- Tree sets: 12 paired fitted analyses, three four-tip trees; two share non-root clades but have different branch lengths, one changes topology. Supporting/total/unmatched counts independently checked.',
        '- Geographic tests: 36 cases (directed one-period, asymmetric two-period, exact node boundary), six models and both null settings. Only 12 yielded both backend outputs.',
        '- Source attribution: freshly executed R helper comparison on the delivered nonuniform fixture, plus regenerated Rust source integration checks. 29,387 relevant events / 36 conditional cases; not 29,387 independent experiments.',
        '- Additional Rosa stress input: 105 tips / 11 areas, max range 4. Four default R jobs were stopped after about one hour each with no final exported result; eight further paired cases were not started. This is an explicit incomplete coverage item, not a failed-model claim.',
        '', 'Primary evidence: `audit_summary.json`, `audit_manifest.json`, retained per-run requests, input copies, machine-readable results, raw tables and logs.','',
        '## Acceptance Rules','',
        '| Comparison | Absolute lnL tolerance | Absolute probability tolerance |',
        '|---|---:|---:|','| Fixed parameters | 1e-6 | 1e-5 |','| Independently optimized | 1e-3 | 1e-3 |','',
        'Probabilities are on 0-1 scale, not percent. The comparator also requires exact reference-clade coverage, compatible declared state dictionaries, finite nonnegative normalized probabilities, and finite likelihoods where applicable. Sparse zero-probability entries are allowed only within the declared dictionary. R `/` and Rust null-state labels are explicitly aligned; node IDs are not matched across backends.','',
        'These are audit flags, not universal biological equivalence margins. They were declared before reading fit results. Exceedances remain exceedances even when numerically small.','',
        '## 1. Default Fits and Model Selection','',
        'Default-fit verdicts (toy + Psychotria): '+str(dict(Counter(r['audit_verdict'] for r in small)))+'.',
        'Of 24 paired cases, Rust converged in '+str(sum(bool(r.get('rust_converged')) for r in small))+'; the remaining default Rust fits are not eligible scientific optima. R completed all 24, but an R return code or optimizer convcode alone does not establish a global optimum. Raw `optim_summary.optim_result` retains convcode and KKT diagnostics.','',
        '| Dataset | Null | Rust default best | R best | Rust 4,000 iterations | Default Rust eligible models |',
        '|---|---|---|---|---|---:|']
    for r in s['batch']:
        lines.append('| %s | %s | %s | %s | %s | %s/6 |'%(r['dataset'],'include' if r['include_null_range'] else 'exclude',
            r['rust'].get('best_model','FAILED'),r['r'].get('best_model','FAILED'),r.get('rust_4000',{}).get('best_model','-'),r['rust'].get('criteria_check',{}).get('eligible','-')))
    lines+=['', 'R DECJ is the same model label as DEC+J. All available AIC, AICc and AICc-weight calculations were independently recomputed from lnL, parameter count and sample size; arithmetic checks passed. Weights are conditional on the eligible set, so a three-model ranking is not a completed six-model scientific comparison.','',
        'Psychotria/exclude default node-state differences reach 0.44171851 (44.17 percentage points) in DIVALIKE; BAYAREALIKE reaches 0.40552566. These are meaningful displayed-result differences, not formatting artifacts.',
        'Increasing Rust iterations restores the Psychotria/exclude best model to DEC+J, but does not guarantee identical parameter estimates or resolve every fixture. In the toy/exclude case, the best model still differs. Positive Rust-minus-R lnL in several cases shows R can also settle at a lower objective; neither implementation is a ground-truth optimizer.','',
        'Observed setting differences: R uses optimx/bobyqa and a nested base-model warm start for +J; Rust uses its engine template controls (200 iterations by default in this integration). R min branch length is 1e-6, Rust default 0. The toy has no tiny branches, so that branch-length difference cannot explain its discrepancies. BAYAREALIKE+J d/e bounds differ: R [1e-7, 4.9999999], current Rust template [1e-12, 4.999999999999]. Upper bounds are approximately 5, not 1.','',
        '## 2. Fixed-Parameter Evaluation','',
        'Cross-evaluation verdicts: '+str(dict(Counter(d['verdict'] for r in s['cross'] for d in r['directions'].values())))+'.',
        'Across initial actual-interface cross-evaluations, maximum |delta lnL| = '+number(max(abs(d['delta_loglik']) for d in cross))+', maximum node probability difference = '+number(max(d['max_probability_difference'] for d in cross))+'. All available posterior comparisons meet 1e-5; '+str(sum(d['verdict']=='outside_tolerance' for d in cross))+' fail the stricter 1e-6 likelihood criterion. This initial cohort also includes the serialization difference described below; do not attribute all residuals to the likelihood implementation.',
        '**Input precision difference:** the R path serializes Psychotria with ETE default branch precision: all 36 branches change, max absolute change 4.205000000201409e-6. Rust keeps the original source tree. Toy and Rosa branch lengths are unchanged. See `input_branch_comparison.json`.',
        '**Identical emitted tree control:** a second actual run makes both engines read R\'s exact serialized tree. '+str(len(identical))+' directional evaluations complete; two at-R BAYAREALIKE+J boundary requests are still rejected. Verdicts: '+str(dict(Counter(r['verdict'] for r in identical)))+'. Maximum |delta lnL| = '+number(max(abs(r['delta_loglik']) for r in identical))+'; max probability difference = '+number(max(r['max_probability_difference'] for r in identical))+'. This reduces the largest discrepancy but does not eliminate strict likelihood exceedances. Retain the numerical differences; do not call them bitwise equality. See `identical_tree_cross/summary.json`.',
        'The 12 moderate-rate fixed comparisons all meet both tolerances. Maximum |delta lnL| = '+number(max(abs(r['fixed_comparison']['delta_loglik']) for r in bsm))+'; maximum probability difference = '+number(max(r['fixed_comparison']['max_probability_difference'] for r in bsm))+'.',
        'Two R BAYAREALIKE+J fits reach j=0.99999. Rust rejects derived ysv=0.00000999999999995449 against a 0.00001 lower bound. This is a reproducible boundary-validation limitation; no rates or bounds were nudged to make the comparison pass.','',
        '## 3. Biogeographic Stochastic Histories','',
        'At matched moderate parameters, count range expansion, local extirpation, range copying, subset sympatry, vicariance and founder events directly from per-history raw records. R event labels are explicitly mapped; every eight-tip history must contain seven splitting events. No R manual-fallback rows were observed.',
        '72 marginal event-mean comparisons: minimum unadjusted Welch p = '+number(min(m['welch_p'] for m in pvalues))+'; Holm-adjusted significant comparisons = '+str(sum(m['holm_p']<.05 for m in pvalues))+'. JSON includes mean differences, standard errors, 95% difference intervals and KS diagnostics. Separate seeds were used (Rust 29, R 73); identical random histories were never expected.',
        '**Limit:** These checks do not establish equivalence of full histories, event times, joint dependence, or every geographic route. A practical equivalence margin and broader fixtures would be needed for such a claim. Fixed evaluation artifacts are sampled directly via the engine for this diagnostic; the normal RASP5 BSM service still requires a converged saved fit. Production saved-fit/no-refit behavior is tested separately by integration regressions.','',
        '## 4. Tree Sets and Geography','',
        'For the three-tree set, both backends use the expected non-root counts (supporting 2, total 3, unmatched 1) and root counts (3,3,0) in all 12 cases. Ten posterior comparisons meet the independently optimized threshold; BAYAREALIKE differs by about 17.50 percentage points (exclude) and 5.80 points (include). This is an end-to-end fitted-result comparison, not an isolated proof of aggregation numerical equality; independently optimized per-tree fits can differ.',
        'All 12 asymmetric two-period fixed comparisons meet tolerance, with max |delta lnL| '+number(max(abs(r['comparison']['delta_loglik']) for r in geo))+' and max probability difference '+number(max(r['comparison']['max_probability_difference'] for r in geo))+'.',
        'Twelve directed single-period R runs fail in section_the_tree despite a written oldest boundary of 4 and root age 3. Twelve exact-node-boundary R runs explicitly reject a boundary coinciding with nodes (age 1). Rust completes these requests, but no cross-backend numerical verdict is available. Retained R stdout explains the exact-boundary restriction; these failures must not be called Rust mismatches.',
        'Distance/environmental-distance/area-size/exponent combinations were exercised by existing Rust integration checks but were not exhaustively cross-compared against R in this audit. Branch-bottom probabilities, full joint split-posterior grids, all root priors, fossil/direct-ancestor scenarios, and arbitrary user-defined parameter linkages are not certified by these branch-top posterior comparisons.','',
        '## 5. Source Attribution and Networks','',
        'Against the currently bundled R helpers, 36 conditional cases / 29,387 relevant events have maximum conditional-probability difference 1.11022302462516e-16; the delivered distribution checks pass. Fresh Rust integration re-generated 57,055 source records and checked direct CLI parity, all six models, both null settings, full/compact/sharded/resumed layouts, threads, cancellation, binding, reopen and network count conservation.',
        'Intentional or unresolved semantic differences remain: at the tested exact time boundary R uses the older matrix (pA=0.1) and Rust uses the younger one (pA=0.9); zero-total-weight anagenetic R helper warns and falls back uniformly, R founder helper errors, whereas Rust records undetermined and does not invent a route. These are not erased by the overall helper-test status.',
        'Evidence: `source_r_validation/r-comparison-summary.tsv`; fresh integration `D:/RASP5_source_checks/20260929_004017_351278`; Qt network/CSV/SVG/PDF/save/relocation checks `D:/RASP5_source_checks/gui_20260929_010236_431895`.','',
        '## 6. Persistence and Integration','',
        'All six existing integration scripts pass in `integration_regressions_corrected/summary.json`: batch, posterior, single-model, tree-set, visual geography and source GUI. They cover real subprocess execution, project persistence/reopen, Chinese/space paths, versioned results, rejection of invalid or incomplete artifacts, cancellation and saved-fit BSM. This is Qt offscreen workflow testing, not a fresh manual visual audit. Test-only aliases adapt the host\'s older Qt API; production Qt code was not changed.',
        '## 7. Large Rosa Data','',
        'The default full-data optimizer comparison is incomplete. Rust artifacts from the four started exclude cases are retained, but no R final result arrived within the extra stress-test budget. Eight other planned large-data paired cases were not started. Do not count any as passes.',
        'Additional fixed-rate diagnostics (no optimization; 600-second cap per R case):']
    for r in s.get('large_fixed',[]):
        c=r.get('comparison',{});lines.append('- %s: %s; delta lnL %s; probability difference %s; %s'%(r['case'],r['status'],number(c.get('delta_loglik')),number(c.get('max_probability_difference')),r.get('error',c.get('verdict',''))))
    if not s.get('large_fixed'):lines.append('- Not yet finalized; see `large_fixed/` before using this draft report.')
    lines+=['', '## Recommended Order','',
        '1. Strengthen completeness communication: the service already excludes nonconverged models and emits warnings. Make the incomplete eligible set prominent; a completed task is not six converged fits. This audit did not establish a missing-warning GUI bug.',
        '2. Audit optimizer controls, +J warm starts and multiple starts on both backends; preserve raw convergence and KKT information. The 4,000-iteration result is evidence, not a blanket new default recommendation.',
        '3. Preserve full branch precision on the R input path; decide explicitly whether to offer an R-compatible parameter profile or retain backend-specific templates. Document d/e bounds and branch-length policies; do not silently change scientific assumptions.',
        '4. Fix Rust derived-bound floating-point handling with engine-side regression tests; do not alter the likelihood to fit examples.',
        '5. Document or agree the time-boundary and zero-weight source policies; R fallback behavior should not automatically become a requirement.',
        '6. Schedule a dedicated long-budget Rosa comparison and broaden fixed geography / history distribution tests before claiming full interchangeability.','',
        '## Reproducibility and Test-Harness Corrections','',
        'Exact executable, bundled R package, wrapper and test script hashes are in `audit_manifest.json`. The R reference is the existing RASP5 bundled BioGeoBEARS 1.1.3, including the previously applied extirpation-summary patch, not an untouched upstream package. Actual Rust capabilities use different pinned binaries: v0.1.0 batch, 20260927 posterior build (reports 0.1.0), 0.1.1 BSM, 0.1.2 sources. Do not collapse them into one unqualified version.',
        'Obsolete preliminary evidence is retained but excluded: first cross-evaluation used unsupported evaluate optimization fields; the next used optimx with zero free parameters; a socket-port collision was rerun; initial BSM summaries omitted verbose R split labels and were regenerated from original raw tables using strict_v2; the first host-Qt shim failed and was corrected. R `/` is explicitly the null-state alias. These harness/environment errors are not claimed as RASP5 scientific bugs.',
        'A fresh independent reviewer checked methodology and extraction. Its coverage/state-dictionary/status/manifest findings were addressed. Executable negative tests reject missing clades, missing dictionaries, invalid probability sums and threshold exceedances. All scientific output tables remain preserved.',
        '', '### Main Commands','', '```powershell',
        'python tools/run_biogeo_rs_r_parity.py --output D:/RASP5_Rust_R_Full_Audit/20260929 --jobs 4',
        'python tools/run_biogeo_rs_r_crosscheck.py D:/RASP5_Rust_R_Full_Audit/20260929 --jobs 2',
        'python tools/run_biogeo_rs_r_batch_audit.py D:/RASP5_Rust_R_Full_Audit/20260929 --jobs 2',
        'python tools/run_biogeo_rs_r_batch_audit.py D:/RASP5_Rust_R_Full_Audit/20260929 --iterations 4000 --rust-only',
        'python tools/run_biogeo_rs_r_bsm_audit.py D:/RASP5_Rust_R_Full_Audit/20260929 --samples 512 --jobs 2',
        'python tools/run_biogeo_rs_r_bsm_audit.py D:/RASP5_Rust_R_Full_Audit/20260929 --summarize-only',
        'python tools/run_biogeo_rs_r_series_audit.py D:/RASP5_Rust_R_Full_Audit/20260929',
        'python tools/run_biogeo_rs_r_geography_audit.py D:/RASP5_Rust_R_Full_Audit/20260929',
        'python tools/run_biogeo_rs_audit_regressions.py D:/RASP5_Rust_R_Full_Audit/20260929',
        'python tools/summarize_biogeo_rs_r_audit.py D:/RASP5_Rust_R_Full_Audit/20260929',
        'python tools/write_biogeo_rs_r_audit_report.py D:/RASP5_Rust_R_Full_Audit/20260929',
        '```','', 'Use a fresh audit directory for new scientific runs; do not overwrite retained run directories. The summarizer targets the recorded session directories of this audit.']
    (root/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with (root/'fit_comparisons.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['case','status','rust_converged','verdict','delta_lnL','max_probability_difference'])
        for r in s['fits']:
            c=r.get('comparison',{});w.writerow([r['case'],r['status'],r.get('rust_converged'),r['audit_verdict'],c.get('delta_loglik'),c.get('max_probability_difference')])
    print(root/'REPORT.md')


if __name__=='__main__':main(Path(sys.argv[1]))
