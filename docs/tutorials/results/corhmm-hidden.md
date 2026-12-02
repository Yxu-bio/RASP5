# corhmm-hidden

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/corhmm-hidden.png)

## Node states

共58行，[完整CSV](corhmm-hidden--node-states.csv)。

| Node | Top state(s) | Probability (%) |
| --- | --- | --- |
| 61 | 0 | 61.976422 |
| 62 | 0 | 89.410592 |
| 63 | 0 | 98.917397 |
| 64 | 0 | 96.234033 |
| 65 | 0 | 99.950418 |
| 66 | 0 | 99.591447 |
| 67 | 0 | 99.69103 |
| 68 | 0 | 99.702891 |
| 69 | 0 | 99.76176 |
| 70 | 0 | 99.828488 |




## All state probabilities

共116行，[完整CSV](corhmm-hidden--all-state-probabilities.csv)。

| Node | State | Probability (%) |
| --- | --- | --- |
| 61 | 0 | 61.976422 |
| 61 | 1 | 38.023578 |
| 62 | 0 | 89.410592 |
| 62 | 1 | 10.589408 |
| 63 | 0 | 98.917397 |
| 63 | 1 | 1.0826035 |
| 64 | 0 | 96.234033 |
| 64 | 1 | 3.7659668 |
| 65 | 0 | 99.950418 |
| 65 | 1 | 0.049582259 |




## Hidden state probabilities

共232行，[完整CSV](corhmm-hidden--hidden-state-probabilities.csv)。

| Node | Observed state | Hidden rate category | Joint probability (%) |
| --- | --- | --- | --- |
| 61 | 0 | 1 | 34.276199 |
| 61 | 1 | 1 | 29.16513 |
| 61 | 0 | 2 | 27.700222 |
| 61 | 1 | 2 | 8.8584483 |
| 62 | 0 | 1 | 17.476011 |
| 62 | 1 | 1 | 9.0734063 |
| 62 | 0 | 2 | 71.934581 |
| 62 | 1 | 2 | 1.5160014 |
| 63 | 0 | 1 | 3.3784029 |
| 63 | 1 | 1 | 1.068471 |


corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Fitted rate matrix Q

共4行，[完整CSV](corhmm-hidden--fitted-rate-matrix-q.csv)。

| From / To | 0 / R1 | 1 / R1 | 0 / R2 | 1 / R2 |
| --- | --- | --- | --- | --- |
| 0 / R1 | -0.33849094 | 0.22462931 | 0.11386163 | 0 |
| 1 / R1 | 0.22462931 | -0.33849094 | 0 | 0.11386163 |
| 0 / R2 | 0.014690919 | 0 | -0.01469092 | 1e-09 |
| 1 / R2 | 0 | 0.014690919 | 1e-09 | -0.01469092 |




## Tip state reconstruction

共60行，[完整CSV](corhmm-hidden--tip-state-reconstruction.csv)。

| Taxon | 0 / R1 | 1 / R1 | 0 / R2 | 1 / R2 |
| --- | --- | --- | --- | --- |
| Homo_sapiens | 0.21322545 | 0 | 0.78677455 | 0 |
| Pan_paniscus | 0 | 0.30165659 | 0 | 0.69834341 |
| Pan_troglodytes | 0 | 0.30165659 | 0 | 0.69834341 |
| Gorilla_gorilla | 0.10050334 | 0 | 0.89949666 | 0 |
| Pongo_pygmaeus | 0.064481112 | 0 | 0.93551889 | 0 |
| Pongo_pygmaeus_abelii | 0.064481112 | 0 | 0.93551889 | 0 |
| Hylobates_leucogenys | 0.045534828 | 0 | 0.95446517 | 0 |
| Hylobates_gabriellae | 0.045534828 | 0 | 0.95446517 | 0 |
| Hylobates_concolor | 0.051443826 | 0 | 0.94855617 | 0 |
| Hylobates_hoolock | 0.065618862 | 0 | 0.93438114 | 0 |


Native tip-state reconstruction; columns include hidden categories. corHMM: Marginal ancestral probabilities, summed over hidden categories. Hidden categories are model labels.

## Effective rate indices

共4行，[完整CSV](corhmm-hidden--effective-rate-indices.csv)。

| From / To | 0 / R1 | 1 / R1 | 0 / R2 | 1 / R2 |
| --- | --- | --- | --- | --- |
| 0 / R1 | 0 | 1 | 4 | 0 |
| 1 / R1 | 1 | 0 | 0 | 4 |
| 0 / R2 | 3 | 0 | 0 | 2 |
| 1 / R2 | 0 | 3 | 2 | 0 |


Zero forbids a transition; equal positive indices share a parameter.

## Optimization starts

共4行，[完整CSV](corhmm-hidden--optimization-starts.csv)。

| Start | Seed | Log likelihood | Convergence |
| --- | --- | --- | --- |
| 1 | 29 | -21.191934 | Not reported |
| 2 | 104758 | -22.143497 | Not reported |
| 3 | 209487 | -21.191941 | Not reported |
| 4 | 314216 | -21.191936 | Not reported |


The saved fit does not report an optimizer convergence code.

## Model fit

共18行，[完整CSV](corhmm-hidden--model-fit.csv)。

| Field | Value |
| --- | --- |
| backend_version | 2.10.5 |
| model | ER |
| rate_categories | 2 |
| root_prior | yang |
| parameters | 4 |
| log_likelihood | -21.191934 |
| AIC | 50.383869 |
| AICc | 51.111142 |
| selected_start | 1 |
| adjusted_branch_count | 0 |


AICc is unavailable when the number of tips is not greater than parameters + 1.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "corhmm-hidden",
  "method": "corHMM",
  "run_id": "run_20261109_235339_8dfd2fe6",
  "seconds": 5.86,
  "requested": {
    "trait_columns": [
      "T1",
      "T2"
    ],
    "trait_column": "T1",
    "model": "ER",
    "rate_categories": 2,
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
    "model_name": "corHMM dependent ER (2 rate categories)",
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
    "seed": 29,
    "log_likelihood": -21.1919344521391,
    "parameters": 4,
    "AIC": 50.3838689042782,
    "AICc": 51.111141631551,
    "native_AIC": 50.3838689042782,
    "native_AICc": 51.111141631551,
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
      "id": "trait_result_6a38d77313d0",
      "type": "trait_result",
      "path": "runs/run_20261109_235339_8dfd2fe6/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9a8a9274db34262eb5624cac7267dc63af556ee3668ca4973d71711a2e658eef",
  "input_case": "corhmm01",
  "diagnostic_warnings": [],
  "tables": "corhmm-hidden.json"
}
```
