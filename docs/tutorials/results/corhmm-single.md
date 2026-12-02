# corhmm-single

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/corhmm-single.png)

## Node states

共58行，[完整CSV](corhmm-single--node-states.csv)。

| Node | Top state(s) | Probability (%) |
| --- | --- | --- |
| 61 | 0 | 64.375325 |
| 62 | 0 | 91.820897 |
| 63 | 0 | 99.905282 |
| 64 | 0 | 97.318943 |
| 65 | 0 | 99.999864 |
| 66 | 0 | 99.990541 |
| 67 | 0 | 99.979063 |
| 68 | 0 | 99.977663 |
| 69 | 0 | 99.990893 |
| 70 | 0 | 99.995593 |




## All state probabilities

共116行，[完整CSV](corhmm-single--all-state-probabilities.csv)。

| Node | State | Probability (%) |
| --- | --- | --- |
| 61 | 0 | 64.375325 |
| 61 | 1 | 35.624675 |
| 62 | 0 | 91.820897 |
| 62 | 1 | 8.1791031 |
| 63 | 0 | 99.905282 |
| 63 | 1 | 0.094717914 |
| 64 | 0 | 97.318943 |
| 64 | 1 | 2.6810573 |
| 65 | 0 | 99.999864 |
| 65 | 1 | 0.00013637929 |




## Hidden state probabilities

共116行，[完整CSV](corhmm-single--hidden-state-probabilities.csv)。

| Node | Observed state | Hidden rate category | Joint probability (%) |
| --- | --- | --- | --- |
| 61 | 0 | 1 | 64.375325 |
| 61 | 1 | 1 | 35.624675 |
| 62 | 0 | 1 | 91.820897 |
| 62 | 1 | 1 | 8.1791031 |
| 63 | 0 | 1 | 99.905282 |
| 63 | 1 | 1 | 0.094717914 |
| 64 | 0 | 1 | 97.318943 |
| 64 | 1 | 1 | 2.6810573 |
| 65 | 0 | 1 | 99.999864 |
| 65 | 1 | 1 | 0.00013637929 |


corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Fitted rate matrix Q

共2行，[完整CSV](corhmm-single--fitted-rate-matrix-q.csv)。

| From / To | 0 / R1 | 1 / R1 |
| --- | --- | --- |
| 0 / R1 | -0.0085225917 | 0.0085225917 |
| 1 / R1 | 0.0085225917 | -0.0085225917 |




## Tip state reconstruction

共60行，[完整CSV](corhmm-single--tip-state-reconstruction.csv)。

| Taxon | 0 / R1 | 1 / R1 |
| --- | --- | --- |
| Homo_sapiens | 1 | 0 |
| Pan_paniscus | 0 | 1 |
| Pan_troglodytes | 0 | 1 |
| Gorilla_gorilla | 1 | 0 |
| Pongo_pygmaeus | 1 | 0 |
| Pongo_pygmaeus_abelii | 1 | 0 |
| Hylobates_leucogenys | 1 | 0 |
| Hylobates_gabriellae | 1 | 0 |
| Hylobates_concolor | 1 | 0 |
| Hylobates_hoolock | 1 | 0 |


Native tip-state reconstruction; columns include hidden categories. corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Effective rate indices

共2行，[完整CSV](corhmm-single--effective-rate-indices.csv)。

| From / To | 0 / R1 | 1 / R1 |
| --- | --- | --- |
| 0 / R1 | 0 | 1 |
| 1 / R1 | 1 | 0 |


Zero forbids a transition; equal positive indices share a parameter.

## Optimization starts

共4行，[完整CSV](corhmm-single--optimization-starts.csv)。

| Start | Seed | Log likelihood | Convergence |
| --- | --- | --- | --- |
| 1 | 29 | -22.143497 | Not reported |
| 2 | 104758 | -22.143497 | Not reported |
| 3 | 209487 | -22.143497 | Not reported |
| 4 | 314216 | -22.143497 | Not reported |


The saved fit does not report an optimizer convergence code.

## Model fit

共18行，[完整CSV](corhmm-single--model-fit.csv)。

| Field | Value |
| --- | --- |
| backend_version | 2.10.5 |
| model | ER |
| rate_categories | 1 |
| root_prior | yang |
| parameters | 1 |
| log_likelihood | -22.143497 |
| AIC | 46.286994 |
| AICc | 46.355959 |
| selected_start | 4 |
| adjusted_branch_count | 0 |


AICc is unavailable when the number of tips is not greater than parameters + 1.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "corhmm-single",
  "method": "corHMM",
  "run_id": "run_20261109_235333_8c8364cd",
  "seconds": 5.52,
  "requested": {
    "trait_columns": [
      "T1",
      "T2"
    ],
    "trait_column": "T1",
    "model": "ER",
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
    "selected_traits": [],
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
        "T1"
      ]
    }
  },
  "effective": {
    "model_name": "corHMM dependent ER (1 rate categories)",
    "result_kind": "discrete_trait",
    "trait_columns": [
      "T1"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 58,
    "version": 2,
    "backend": "corHMM",
    "backend_version": "2.10.5",
    "R_version": "R version 4.5.3 (2026-03-11 ucrt)",
    "seed": 314216,
    "log_likelihood": -22.1434967539024,
    "parameters": 1,
    "AIC": 46.2869935078049,
    "AICc": 46.3559590250463,
    "native_AIC": 46.2869935078049,
    "native_AICc": 46.3559590250463,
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
      "id": "trait_result_57037c04bc6a",
      "type": "trait_result",
      "path": "runs/run_20261109_235333_8c8364cd/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9a8a9274db34262eb5624cac7267dc63af556ee3668ca4973d71711a2e658eef",
  "input_case": "corhmm01",
  "diagnostic_warnings": [],
  "tables": "corhmm-single.json"
}
```
