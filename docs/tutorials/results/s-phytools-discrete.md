# s-phytools-discrete

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-phytools-discrete.png)

## Node states

共35行，[完整CSV](s-phytools-discrete--node-states.csv)。

| Node | Top state(s) | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 37 | TG | 99.319185 | 5 | 5 |
| 38 | TC | 82.310334 | 4 | 5 |
| 39 | TC | 82.464023 | 5 | 5 |
| 40 | TC | 45.66204 | 5 | 5 |
| 41 | TG | 34.647768 | 5 | 5 |
| 42 | TG | 38.04732 | 5 | 5 |
| 43 | TC | 95.395205 | 5 | 5 |
| 44 | GB | 57.268439 | 3 | 5 |
| 45 | TG | 65.084404 | 5 | 5 |
| 46 | TG | 44.135124 | 5 | 5 |




## All state probabilities

共210行，[完整CSV](s-phytools-discrete--all-state-probabilities.csv)。

| Node | State | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 37 | TG | 99.319185 | 5 | 5 |
| 37 | TC | 0.16345612 | 5 | 5 |
| 37 | GB | 0.1440035 | 5 | 5 |
| 37 | TW | 0.14258901 | 5 | 5 |
| 37 | CG | 0.11861468 | 5 | 5 |
| 37 | T | 0.11215202 | 5 | 5 |
| 38 | TC | 82.310334 | 4 | 5 |
| 38 | CG | 9.9839741 | 4 | 5 |
| 38 | TG | 2.8959579 | 4 | 5 |
| 38 | TW | 2.869482 | 4 | 5 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-phytools-discrete",
  "method": "S-phytools",
  "run_id": "run_20261109_235744_59009880",
  "seconds": 4.72,
  "requested": {
    "trait_columns": [
      "Ecomorph"
    ],
    "trait_column": "Ecomorph",
    "method": "ACE_ER",
    "continuous_transform": "none",
    "threads": 4,
    "anc_ml_maxit": 2000,
    "bayes_iterations": 10000,
    "bayes_sample_frequency": 1000,
    "bayes_burnin": 0,
    "seed": 1,
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Ecomorph",
      "source_columns": [
        "Ecomorph"
      ]
    },
    "tree_set_profile": {
      "pre_burnin": 0,
      "post_burnin": 0,
      "random_sampling": true,
      "requested_sample_size": 5,
      "selected_tree_count": 5,
      "selected_source_indices": [
        26,
        62,
        19,
        1,
        29
      ]
    }
  },
  "effective": {
    "model_name": "S-ape ace",
    "result_kind": "discrete_trait",
    "trait_columns": [
      "Ecomorph"
    ],
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "result_node_count": 35,
    "phytools_method": "ACE_ER",
    "threads": 4,
    "node_estimates": true,
    "uncertainty_kind": "across_tree_mean_probability",
    "experimental": false,
    "tree_set": true
  },
  "engine": {
    "rscript_executable": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    }
  },
  "outputs": [
    {
      "id": "trait_result_7cc735b4cadd",
      "type": "trait_result",
      "path": "runs/run_20261109_235744_59009880/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e4c854b864f573c6540d9accdd08604326ae76c4c013e3f0081554dc69afae0",
  "input_case": "traits03",
  "diagnostic_warnings": [],
  "tables": "s-phytools-discrete.json"
}
```
