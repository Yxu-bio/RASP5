# fastanc

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/fastanc.png)

## Node estimates

共41行，[完整CSV](fastanc--node-estimates.csv)。

| Node | Mean | 95% confidence interval lower | 95% confidence interval upper |
| --- | --- | --- | --- |
| 43 | 126.01443 | 80.20905 | 197.97813 |
| 44 | 80.171044 | 54.756743 | 117.38091 |
| 45 | 83.066129 | 55.704038 | 123.86861 |
| 46 | 88.574556 | 56.378009 | 139.15802 |
| 47 | 98.002478 | 57.372887 | 167.40461 |
| 48 | 77.761586 | 45.709115 | 132.29012 |
| 49 | 90.546324 | 57.788513 | 141.87312 |
| 50 | 90.319562 | 58.310673 | 139.89932 |
| 51 | 84.300592 | 53.220165 | 133.5319 |
| 52 | 84.601667 | 55.5185 | 128.91995 |


Trait: Brain size species mean | Values: Original scale (back-transformed)

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "fastanc",
  "method": "phytools",
  "run_id": "run_20261109_235751_91dcc53d",
  "seconds": 2.62,
  "requested": {
    "trait_columns": [
      "Brain size species mean"
    ],
    "trait_column": "Brain size species mean",
    "method": "FASTANC_CI",
    "continuous_transform": "log10",
    "threads": 4,
    "anc_ml_maxit": 2000,
    "bayes_iterations": 10000,
    "bayes_sample_frequency": 1000,
    "bayes_burnin": 0,
    "seed": 1,
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Brain size species mean",
      "source_columns": [
        "Brain size species mean"
      ]
    }
  },
  "effective": {
    "model_name": "phytools fastAnc + 95% CI",
    "result_kind": "continuous_trait",
    "trait_columns": [
      "Brain size species mean"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 41,
    "phytools_method": "FASTANC_CI",
    "r_method": "phytools.fastAnc.CI95",
    "experimental": false,
    "trait_transform": "log10",
    "anc_ml_maxit": 2000,
    "bayes_iterations": 10000,
    "bayes_sample_frequency": 1000,
    "bayes_burnin": 0,
    "seed": 1,
    "node_estimates": true,
    "uncertainty_kind": "confidence_interval",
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
      "id": "trait_result_fe6255be8a1c",
      "type": "trait_result",
      "path": "runs/run_20261109_235751_91dcc53d/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "fastanc.json"
}
```
