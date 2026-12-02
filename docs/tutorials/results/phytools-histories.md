# phytools-histories

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/phytools-histories.png)

## History summary

共15行，[完整CSV](phytools-histories--history-summary.csv)。

| Field | Value |
| --- | --- |
| Trait | Ecomorph |
| Model | ER |
| Root prior | equal |
| Histories | 100 |
| Transitions | 3014 |
| Mean transitions per history | 30.14 |
| Backend | phytools::make.simmap |
| phytools version | 2.5.2 |
| R version | 4.5.3 |
| Seed | 29 |




## Fitted rate matrix Q

共6行，[完整CSV](phytools-histories--fitted-rate-matrix-q.csv)。

| From / To | CG | GB | T | TC | TG | TW |
| --- | --- | --- | --- | --- | --- | --- |
| CG | -0.029663425 | 0.005932685 | 0.005932685 | 0.005932685 | 0.005932685 | 0.005932685 |
| GB | 0.005932685 | -0.029663425 | 0.005932685 | 0.005932685 | 0.005932685 | 0.005932685 |
| T | 0.005932685 | 0.005932685 | -0.029663425 | 0.005932685 | 0.005932685 | 0.005932685 |
| TC | 0.005932685 | 0.005932685 | 0.005932685 | -0.029663425 | 0.005932685 | 0.005932685 |
| TG | 0.005932685 | 0.005932685 | 0.005932685 | 0.005932685 | -0.029663425 | 0.005932685 |
| TW | 0.005932685 | 0.005932685 | 0.005932685 | 0.005932685 | 0.005932685 | -0.029663425 |




## State occupancy

共6行，[完整CSV](phytools-histories--state-occupancy.csv)。

| State | Mean lineage duration per history |
| --- | --- |
| CG | 121.58652 |
| GB | 191.98977 |
| T | 82.535242 |
| TC | 225.16832 |
| TG | 213.27438 |
| TW | 189.57079 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "phytools-histories",
  "method": "Discrete Trait Histories",
  "run_id": "run_20261109_235750_42e871e0",
  "seconds": 13.44,
  "requested": {
    "trait_columns": [
      "Ecomorph"
    ],
    "trait_column": "Ecomorph",
    "model": "ER",
    "root_prior": "equal",
    "histories": 100,
    "seed": 29,
    "threads": 4,
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Ecomorph",
      "source_columns": [
        "Ecomorph"
      ]
    }
  },
  "effective": {
    "format": "rasp5-discrete-trait-histories",
    "version": 1,
    "status": "complete",
    "config": {
      "trait_columns": [
        "Ecomorph"
      ],
      "trait_column": "Ecomorph",
      "model": "ER",
      "root_prior": "equal",
      "histories": 100,
      "seed": 29,
      "threads": 4
    },
    "time_basis": "tree_units_before_most_distant_tip",
    "height": 50.000000008,
    "root_node": 37,
    "backend": "phytools::make.simmap",
    "phytools_version": "2.5.2",
    "r_version": "4.5.3",
    "uncertainty": "histories_conditional_on_fitted_Q",
    "rate_matrix_mode": "empirical",
    "optimizer_converged": null,
    "actual_threads": 4,
    "interval_count": 10014,
    "event_count": 3014,
    "mean_state_durations": {
      "1": 121.58651882136921,
      "2": 191.98976862605807,
      "3": 82.53524164581279,
      "4": 225.1683212703648,
      "5": 213.2743750243937,
      "6": 189.57079203820157
    },
    "Q": [
      [
        -0.0296634248535653,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306
      ],
      [
        0.00593268497071306,
        -0.0296634248535653,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306
      ],
      [
        0.00593268497071306,
        0.00593268497071306,
        -0.0296634248535653,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306
      ],
      [
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        -0.0296634248535653,
        0.00593268497071306,
        0.00593268497071306
      ],
      [
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        -0.0296634248535653,
        0.00593268497071306
      ],
      [
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        0.00593268497071306,
        -0.0296634248535653
      ]
    ]
  },
  "engine": {
    "rscript_executable": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    },
    "backend": "phytools::make.simmap",
    "phytools_version": "2.5.2"
  },
  "outputs": [
    {
      "id": "trait_history_set_f9d8a0900882",
      "type": "trait_history_set",
      "path": "runs/run_20261109_235750_42e871e0/trait-histories.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e4c854b864f573c6540d9accdd08604326ae76c4c013e3f0081554dc69afae0",
  "input_case": "traits03",
  "diagnostic_warnings": [],
  "tables": "phytools-histories.json"
}
```
