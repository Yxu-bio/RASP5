# s-fastanc

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-fastanc.png)

## Node estimates

共41行，[完整CSV](s-fastanc--node-estimates.csv)。

| Node | Mean | Interval lower | Interval upper | Trees with clade | Successful trees |
| --- | --- | --- | --- | --- | --- |
| 43 | 126.35607 | 125.50876 | 127.12646 | 5 | 5 |
| 44 | 80.572008 | 80.235069 | 81.079775 | 5 | 5 |
| 45 | 82.732832 | 82.371969 | 83.140302 | 5 | 5 |
| 46 | 88.891141 | 88.625715 | 89.256559 | 5 | 5 |
| 47 | 100.15845 | 99.979016 | 100.57079 | 5 | 5 |
| 48 | 76.799937 | 76.379955 | 77.098692 | 5 | 5 |
| 49 | 91.078777 | 90.072776 | 91.721164 | 5 | 5 |
| 50 | 90.924389 | 89.717598 | 91.68456 | 5 | 5 |
| 51 | 83.063846 | 82.466713 | 83.438219 | 5 | 5 |
| 52 | 83.912628 | 83.316525 | 84.470996 | 5 | 5 |


Trait: Brain size species mean | Values: Original scale (back-transformed). 2.5%-97.5% across-tree interval across tree-specific estimates for matching clades, not a pooled posterior or combined within-tree CI.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-fastanc",
  "method": "S-phytools",
  "run_id": "run_20261109_235818_72a83841",
  "seconds": 4.81,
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
    },
    "tree_set_profile": {
      "pre_burnin": 0,
      "post_burnin": 0,
      "random_sampling": true,
      "requested_sample_size": 5,
      "selected_tree_count": 5,
      "selected_source_indices": [
        35,
        39,
        55,
        83,
        37
      ]
    }
  },
  "effective": {
    "model_name": "S-phytools fastAnc + 95% CI",
    "result_kind": "continuous_trait",
    "trait_columns": [
      "Brain size species mean"
    ],
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "result_node_count": 41,
    "phytools_method": "FASTANC_CI",
    "trait_transform": "log10",
    "threads": 4,
    "node_estimates": true,
    "uncertainty_kind": "across_tree_percentile_interval",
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
      "id": "trait_result_5a3c70c32381",
      "type": "trait_result",
      "path": "runs/run_20261109_235818_72a83841/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "s-fastanc.json"
}
```
