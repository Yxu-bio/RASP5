# corhmm-dependent

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/corhmm-dependent.png)

## Node states

共58行，[完整CSV](corhmm-dependent--node-states.csv)。

| Node | Top state(s) | Probability (%) |
| --- | --- | --- |
| 61 | [["T1", "0"], ["T2", "1"]] | 59.446442 |
| 62 | [["T1", "0"], ["T2", "0"]] | 53.702022 |
| 63 | [["T1", "0"], ["T2", "0"]] | 97.351868 |
| 64 | [["T1", "0"], ["T2", "0"]] | 71.828066 |
| 65 | [["T1", "0"], ["T2", "0"]] | 99.985222 |
| 66 | [["T1", "0"], ["T2", "0"]] | 99.360373 |
| 67 | [["T1", "0"], ["T2", "0"]] | 97.833568 |
| 68 | [["T1", "0"], ["T2", "0"]] | 97.612266 |
| 69 | [["T1", "0"], ["T2", "0"]] | 99.094638 |
| 70 | [["T1", "0"], ["T2", "0"]] | 99.186755 |




## All state probabilities

共174行，[完整CSV](corhmm-dependent--all-state-probabilities.csv)。

| Node | State | Probability (%) |
| --- | --- | --- |
| 61 | [["T1", "0"], ["T2", "1"]] | 59.446442 |
| 61 | [["T1", "1"], ["T2", "1"]] | 24.085313 |
| 61 | [["T1", "0"], ["T2", "0"]] | 16.468245 |
| 62 | [["T1", "0"], ["T2", "0"]] | 53.702022 |
| 62 | [["T1", "0"], ["T2", "1"]] | 41.012971 |
| 62 | [["T1", "1"], ["T2", "1"]] | 5.2850077 |
| 63 | [["T1", "0"], ["T2", "0"]] | 97.351868 |
| 63 | [["T1", "0"], ["T2", "1"]] | 2.6401563 |
| 63 | [["T1", "1"], ["T2", "1"]] | 0.0079755964 |
| 64 | [["T1", "0"], ["T2", "0"]] | 71.828066 |




## Hidden state probabilities

共174行，[完整CSV](corhmm-dependent--hidden-state-probabilities.csv)。

| Node | Observed state | Hidden rate category | Joint probability (%) |
| --- | --- | --- | --- |
| 61 | [["T1", "0"], ["T2", "0"]] | 1 | 16.468245 |
| 61 | [["T1", "0"], ["T2", "1"]] | 1 | 59.446442 |
| 61 | [["T1", "1"], ["T2", "1"]] | 1 | 24.085313 |
| 62 | [["T1", "0"], ["T2", "0"]] | 1 | 53.702022 |
| 62 | [["T1", "0"], ["T2", "1"]] | 1 | 41.012971 |
| 62 | [["T1", "1"], ["T2", "1"]] | 1 | 5.2850077 |
| 63 | [["T1", "0"], ["T2", "0"]] | 1 | 97.351868 |
| 63 | [["T1", "0"], ["T2", "1"]] | 1 | 2.6401563 |
| 63 | [["T1", "1"], ["T2", "1"]] | 1 | 0.0079755964 |
| 64 | [["T1", "0"], ["T2", "0"]] | 1 | 71.828066 |


corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Fitted rate matrix Q

共3行，[完整CSV](corhmm-dependent--fitted-rate-matrix-q.csv)。

| From / To | [["T1", "0"], ["T2", "0"]] / R1 | [["T1", "0"], ["T2", "1"]] / R1 | [["T1", "1"], ["T2", "1"]] / R1 |
| --- | --- | --- | --- |
| [["T1", "0"], ["T2", "0"]] / R1 | -0.018999774 | 0.018999774 | 0 |
| [["T1", "0"], ["T2", "1"]] / R1 | 0.056650936 | -0.082919012 | 0.026268076 |
| [["T1", "1"], ["T2", "1"]] / R1 | 0 | 0.016104534 | -0.016104534 |




## Tip state reconstruction

共60行，[完整CSV](corhmm-dependent--tip-state-reconstruction.csv)。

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

共3行，[完整CSV](corhmm-dependent--effective-rate-indices.csv)。

| From / To | [["T1", "0"], ["T2", "0"]] / R1 | [["T1", "0"], ["T2", "1"]] / R1 | [["T1", "1"], ["T2", "1"]] / R1 |
| --- | --- | --- | --- |
| [["T1", "0"], ["T2", "0"]] / R1 | 0 | 2 | 0 |
| [["T1", "0"], ["T2", "1"]] / R1 | 1 | 0 | 4 |
| [["T1", "1"], ["T2", "1"]] / R1 | 0 | 3 | 0 |


Zero forbids a transition; equal positive indices share a parameter.

## Optimization starts

共4行，[完整CSV](corhmm-dependent--optimization-starts.csv)。

| Start | Seed | Log likelihood | Convergence |
| --- | --- | --- | --- |
| 1 | 29 | -41.908674 | Not reported |
| 2 | 104758 | -41.908679 | Not reported |
| 3 | 209487 | -41.908877 | Not reported |
| 4 | 314216 | -41.908674 | Not reported |


The saved fit does not report an optimizer convergence code.

## Model fit

共18行，[完整CSV](corhmm-dependent--model-fit.csv)。

| Field | Value |
| --- | --- |
| backend_version | 2.10.5 |
| model | ARD |
| rate_categories | 1 |
| root_prior | yang |
| parameters | 4 |
| log_likelihood | -41.908674 |
| AIC | 91.817348 |
| AICc | 92.54462 |
| selected_start | 4 |
| adjusted_branch_count | 0 |


AICc is unavailable when the number of tips is not greater than parameters + 1.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "corhmm-dependent",
  "method": "corHMM",
  "run_id": "run_20261109_235346_3172d22f",
  "seconds": 5.55,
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
    "dependence": "dependent",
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
    "model_name": "corHMM dependent ARD (1 rate categories)",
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
    "seed": 314216,
    "log_likelihood": -41.9086738532201,
    "parameters": 4,
    "AIC": 91.8173477064403,
    "AICc": 92.544620433713,
    "native_AIC": 91.8173477064403,
    "native_AICc": 92.544620433713,
    "optimization_status": "not_reported_by_engine",
    "root_prior_weights": null,
    "branch_length_offset": 0,
    "adjusted_branch_count": 0,
    "reconstruction_branch_floor": 1e-05,
    "selected_start": 4,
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
      "id": "trait_result_814f052276a5",
      "type": "trait_result",
      "path": "runs/run_20261109_235346_3172d22f/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9a8a9274db34262eb5624cac7267dc63af556ee3668ca4973d71711a2e658eef",
  "input_case": "corhmm01",
  "diagnostic_warnings": [],
  "tables": "corhmm-dependent.json"
}
```
