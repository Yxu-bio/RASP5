# corhmm-histories

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/corhmm-histories.png)

## corHMM history summary

共19行，[完整CSV](corhmm-histories--corhmm-history-summary.csv)。

| Field | Value |
| --- | --- |
| Trait | T1 |
| Model | ER |
| Hidden rate categories | 2 |
| Root prior | yang |
| Histories | 100 |
| Observed-state transitions | 2375 |
| Joint-state transitions | 4632 |
| Backend | corHMM::makeSimmap |
| Backend version | 2.10.5 |
| R version | R version 4.5.3 (2026-03-11 ucrt) |




## Fitted joint rate matrix Q

共4行，[完整CSV](corhmm-histories--fitted-joint-rate-matrix-q.csv)。

| From / To | 0 [R1] | 1 [R1] | 0 [R2] | 1 [R2] |
| --- | --- | --- | --- | --- |
| 0 [R1] | -0.33849094 | 0.22462931 | 0.11386163 | 0 |
| 1 [R1] | 0.22462931 | -0.33849094 | 0 | 0.11386163 |
| 0 [R2] | 0.014690919 | 0 | -0.01469092 | 1e-09 |
| 1 [R2] | 0 | 0.014690919 | 1e-09 | -0.01469092 |




## Joint state dictionary

共4行，[完整CSV](corhmm-histories--joint-state-dictionary.csv)。

| Joint state | Observed state | Hidden category |
| --- | --- | --- |
| 0 [R1] | 0 | 1 |
| 1 [R1] | 1 | 1 |
| 0 [R2] | 0 | 2 |
| 1 [R2] | 1 | 2 |




## Joint state occupancy

共4行，[完整CSV](corhmm-histories--joint-state-occupancy.csv)。

| State | Mean lineage duration per history |
| --- | --- |
| 0 [R1] | 55.082821 |
| 1 [R1] | 51.081045 |
| 0 [R2] | 551.33802 |
| 1 [R2] | 185.23559 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "corhmm-histories",
  "method": "corHMM Histories",
  "requested": {
    "histories": 100,
    "seed": 29,
    "threads": 4,
    "max_attempt": 100000,
    "source_result_object_id": "trait_result_6a38d77313d0"
  },
  "effective": {
    "format": "rasp5-corhmm-histories",
    "version": 1,
    "status": "complete",
    "config": {
      "histories": 100,
      "seed": 29,
      "threads": 4,
      "max_attempt": 100000
    },
    "fit_config": {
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
      "upper_bound": 100,
      "max_evaluations": 1000000,
      "relative_tolerance": 1.49011611938477e-08,
      "lewis_ascertainment": false,
      "selected_traits": [],
      "collapse": true,
      "dependence": "dependent",
      "rate_matrix": [],
      "fixed_rates": [],
      "initial_rates": [],
      "root_weights": [],
      "node_method": "marginal",
      "fixed_nodes": []
    },
    "time_basis": "tree_units_before_most_distant_tip",
    "height": 50.00000001,
    "root_node": 61,
    "backend": "corHMM::makeSimmap",
    "backend_version": "2.10.5",
    "r_version": "R version 4.5.3 (2026-03-11 ucrt)",
    "uncertainty": "histories_conditional_on_fitted_Q",
    "fallback_policy": "fail_without_substitution",
    "actual_threads": 4,
    "interval_count": 16332,
    "event_count": 4632,
    "observed_event_count": 2375,
    "mean_state_durations": {
      "1": 55.08282061841743,
      "2": 51.08104546076956,
      "3": 551.338015195422,
      "4": 185.23559317538596
    },
    "Q": [
      [
        -0.338490943807645,
        0.224629313808975,
        0.11386162999867,
        0
      ],
      [
        0.224629313808975,
        -0.338490943807645,
        0,
        0.11386162999867
      ],
      [
        0.014690919206248,
        0,
        -0.014690920206248,
        1e-09
      ],
      [
        0,
        0.014690919206248,
        1e-09,
        -0.014690920206248
      ]
    ]
  },
  "engine": {
    "backend": "corHMM::makeSimmap",
    "backend_version": "2.10.5",
    "rscript_executable": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    }
  },
  "evidence_report_sha256": "dbdff367d02a81611bcc5a26adfe6e1531221e4b662c7eddb77ca8658380937b",
  "input_case": "histories01",
  "diagnostic_warnings": [],
  "tables": "corhmm-histories.json"
}
```
