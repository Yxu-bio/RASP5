# corhmm-independent

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/corhmm-independent.png)

## Node states

共58行，[完整CSV](corhmm-independent--node-states.csv)。

| Node | Top state(s) | Probability (%) |
| --- | --- | --- |
| 61 | [["T1", "0"], ["T2", "1"]] | 59.451121 |
| 62 | [["T1", "0"], ["T2", "0"]] | 53.703739 |
| 63 | [["T1", "0"], ["T2", "0"]] | 97.352505 |
| 64 | [["T1", "0"], ["T2", "0"]] | 71.829168 |
| 65 | [["T1", "0"], ["T2", "0"]] | 99.98523 |
| 66 | [["T1", "0"], ["T2", "0"]] | 99.360649 |
| 67 | [["T1", "0"], ["T2", "0"]] | 97.834479 |
| 68 | [["T1", "0"], ["T2", "0"]] | 97.61325 |
| 69 | [["T1", "0"], ["T2", "0"]] | 99.095109 |
| 70 | [["T1", "0"], ["T2", "0"]] | 99.187228 |




## All state probabilities

共174行，[完整CSV](corhmm-independent--all-state-probabilities.csv)。

| Node | State | Probability (%) |
| --- | --- | --- |
| 61 | [["T1", "0"], ["T2", "1"]] | 59.451121 |
| 61 | [["T1", "1"], ["T2", "1"]] | 24.079825 |
| 61 | [["T1", "0"], ["T2", "0"]] | 16.469054 |
| 62 | [["T1", "0"], ["T2", "0"]] | 53.703739 |
| 62 | [["T1", "0"], ["T2", "1"]] | 41.013629 |
| 62 | [["T1", "1"], ["T2", "1"]] | 5.2826317 |
| 63 | [["T1", "0"], ["T2", "0"]] | 97.352505 |
| 63 | [["T1", "0"], ["T2", "1"]] | 2.6395253 |
| 63 | [["T1", "1"], ["T2", "1"]] | 0.007970076 |
| 64 | [["T1", "0"], ["T2", "0"]] | 71.829168 |




## Hidden state probabilities

共174行，[完整CSV](corhmm-independent--hidden-state-probabilities.csv)。

| Node | Observed state | Hidden rate category | Joint probability (%) |
| --- | --- | --- | --- |
| 61 | [["T1", "0"], ["T2", "0"]] | 1 | 16.469054 |
| 61 | [["T1", "0"], ["T2", "1"]] | 1 | 59.451121 |
| 61 | [["T1", "1"], ["T2", "1"]] | 1 | 24.079825 |
| 62 | [["T1", "0"], ["T2", "0"]] | 1 | 53.703739 |
| 62 | [["T1", "0"], ["T2", "1"]] | 1 | 41.013629 |
| 62 | [["T1", "1"], ["T2", "1"]] | 1 | 5.2826317 |
| 63 | [["T1", "0"], ["T2", "0"]] | 1 | 97.352505 |
| 63 | [["T1", "0"], ["T2", "1"]] | 1 | 2.6395253 |
| 63 | [["T1", "1"], ["T2", "1"]] | 1 | 0.007970076 |
| 64 | [["T1", "0"], ["T2", "0"]] | 1 | 71.829168 |


corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Fitted rate matrix Q

共3行，[完整CSV](corhmm-independent--fitted-rate-matrix-q.csv)。

| From / To | [["T1", "0"], ["T2", "0"]] / R1 | [["T1", "0"], ["T2", "1"]] / R1 | [["T1", "1"], ["T2", "1"]] / R1 |
| --- | --- | --- | --- |
| [["T1", "0"], ["T2", "0"]] / R1 | -0.018998959 | 0.018998959 | 0 |
| [["T1", "0"], ["T2", "1"]] / R1 | 0.056636909 | -0.082903286 | 0.026266377 |
| [["T1", "1"], ["T2", "1"]] / R1 | 0 | 0.016102766 | -0.016102766 |




## Tip state reconstruction

共60行，[完整CSV](corhmm-independent--tip-state-reconstruction.csv)。

| Taxon | [["T1", "0"], ["T2", "0"]] / R1 | [["T1", "0"], ["T2", "1"]] / R1 | [["T1", "1"], ["T2", "1"]] / R1 |
| --- | --- | --- | --- |
| Homo_sapiens | 1 | 0 | 0 |
| Pan_paniscus | 0 | 0 | 1 |
| Pan_troglodytes | 0 | 0 | 1 |
| Gorilla_gorilla | 1 | 0 | 0 |
| Pongo_pygmaeus | 1 | 0 | 0 |
| Pongo_pygmaeus_abelii | 1 | 0 | 0 |
| Hylobates_leucogenys | 1 | 0 | 0 |
| Hylobates_gabriellae | 1 | 0 | 0 |
| Hylobates_concolor | 1 | 0 | 0 |
| Hylobates_hoolock | 1 | 0 | 0 |


Native tip-state reconstruction; columns include hidden categories. corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Effective rate indices

共3行，[完整CSV](corhmm-independent--effective-rate-indices.csv)。

| From / To | [["T1", "0"], ["T2", "0"]] / R1 | [["T1", "0"], ["T2", "1"]] / R1 | [["T1", "1"], ["T2", "1"]] / R1 |
| --- | --- | --- | --- |
| [["T1", "0"], ["T2", "0"]] / R1 | 0 | 2 | 0 |
| [["T1", "0"], ["T2", "1"]] / R1 | 4 | 0 | 1 |
| [["T1", "1"], ["T2", "1"]] / R1 | 0 | 3 | 0 |


Zero forbids a transition; equal positive indices share a parameter.

## Optimization starts

共4行，[完整CSV](corhmm-independent--optimization-starts.csv)。

| Start | Seed | Log likelihood | Convergence |
| --- | --- | --- | --- |
| 1 | 29 | -41.908674 | Not reported |
| 2 | 104758 | -41.908676 | Not reported |
| 3 | 209487 | -41.908677 | Not reported |
| 4 | 314216 | -41.908674 | Not reported |


The saved fit does not report an optimizer convergence code.

## Model fit

共19行，[完整CSV](corhmm-independent--model-fit.csv)。

| Field | Value |
| --- | --- |
| backend_version | 2.10.5 |
| model | ARD |
| rate_categories | 1 |
| root_prior | yang |
| parameters | 4 |
| log_likelihood | -41.908674 |
| AIC | 91.817347 |
| AICc | 92.54462 |
| selected_start | 1 |
| adjusted_branch_count | 0 |


AICc is unavailable when the number of tips is not greater than parameters + 1.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "corhmm-independent",
  "method": "corHMM",
  "run_id": "run_20261109_235353_dd9b24e8",
  "seconds": 5.44,
  "requested": {
    "trait_columns": [
      "T1",
      "T2"
    ],
    "trait_column": "T1",
    "model": "ARD",
    "rate_categories": 1,
    "root_prior": "yang",
    "starts": 4,
    "threads": 4,
    "seed": 29,
    "lower_bound": 1e-09,
    "upper_bound": 100.0,
    "max_evaluations": 1000000,
    "relative_tolerance": 1.4901161193847656e-08,
    "lewis_ascertainment": false,
    "selected_traits": [
      "T1",
      "T2"
    ],
    "collapse": true,
    "dependence": "independent",
    "rate_matrix": [],
    "fixed_rates": [],
    "initial_rates": [],
    "root_weights": [],
    "node_method": "marginal",
    "fixed_nodes": [],
    "input_profile": {
      "mode": "trait",
      "preferred_column": "T1",
      "source_columns": [
        "T1",
        "T2"
      ]
    }
  },
  "effective": {
    "model_name": "corHMM independent ARD (1 rate categories)",
    "result_kind": "discrete_trait",
    "trait_columns": [
      "T1",
      "T2"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 58,
    "version": 2,
    "backend": "corHMM",
    "backend_version": "2.10.5",
    "R_version": "R version 4.5.3 (2026-03-11 ucrt)",
    "seed": 29,
    "log_likelihood": -41.9086736968438,
    "parameters": 4,
    "AIC": 91.8173473936876,
    "AICc": 92.5446201209604,
    "native_AIC": 91.8173473936876,
    "native_AICc": 92.5446201209604,
    "optimization_status": "not_reported_by_engine",
    "root_prior_weights": null,
    "branch_length_offset": 0,
    "adjusted_branch_count": 0,
    "reconstruction_branch_floor": 1e-05,
    "selected_start": 1,
    "node_estimates": true,
    "uncertainty_kind": "likelihood_probability",
    "tree_set": false
  },
  "engine": {
    "rscript_executable": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    }
  },
  "outputs": [
    {
      "id": "trait_result_f60c15f0362a",
      "type": "trait_result",
      "path": "runs/run_20261109_235353_dd9b24e8/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9a8a9274db34262eb5624cac7267dc63af556ee3668ca4973d71711a2e658eef",
  "input_case": "corhmm01",
  "diagnostic_warnings": [],
  "tables": "corhmm-independent.json"
}
```
