# phytools-discrete

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/phytools-discrete.png)

## Node states

共35行，[完整CSV](phytools-discrete--node-states.csv)。

| Node | Top state(s) | Probability (%) |
| --- | --- | --- |
| 37 | TG | 99.114945 |
| 38 | TC | 89.074306 |
| 39 | TC | 89.374944 |
| 40 | TC | 43.147266 |
| 41 | TG | 35.78775 |
| 42 | TG | 37.92401 |
| 43 | TC | 95.480007 |
| 44 | GB | 54.564631 |
| 45 | TG | 73.39074 |
| 46 | GB | 41.296087 |




## All state probabilities

共210行，[完整CSV](phytools-discrete--all-state-probabilities.csv)。

| Node | State | Probability (%) |
| --- | --- | --- |
| 37 | TG | 99.114945 |
| 37 | TC | 0.21134429 |
| 37 | GB | 0.19341177 |
| 37 | TW | 0.18798595 |
| 37 | CG | 0.14880456 |
| 37 | T | 0.14350867 |
| 38 | TC | 89.074306 |
| 38 | CG | 7.0354364 |
| 38 | TW | 1.5099481 |
| 38 | TG | 1.3455458 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "phytools-discrete",
  "method": "phytools",
  "run_id": "run_20261109_235740_4fea5893",
  "seconds": 2.53,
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
    }
  },
  "effective": {
    "model_name": "ape ace",
    "result_kind": "discrete_trait",
    "trait_columns": [
      "Ecomorph"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 35,
    "phytools_method": "ACE_ER",
    "node_estimates": true,
    "uncertainty_kind": "likelihood_probability",
    "experimental": false,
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
      "id": "trait_result_dd1ccad39ed1",
      "type": "trait_result",
      "path": "runs/run_20261109_235740_4fea5893/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e4c854b864f573c6540d9accdd08604326ae76c4c013e3f0081554dc69afae0",
  "input_case": "traits03",
  "diagnostic_warnings": [],
  "tables": "phytools-discrete.json"
}
```
