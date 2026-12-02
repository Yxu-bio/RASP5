# bayestraits-model-a-ml

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/bayestraits-model-a-ml.png)

## Model estimates

共3行，[完整CSV](bayestraits-model-a-ml--model-estimates.csv)。

| Quantity | Mean | Minimum | Maximum | Logged rows |
| --- | --- | --- | --- | --- |
| Alpha 1 | 1.2160717 | 1.2160717 | 1.2160717 | 1 |
| Lh | -11.597756 | -11.597756 | -11.597756 | 1 |
| Sigma^2 1  | 0.0042105545 | 0.0042105545 | 0.0042105545 | 1 |


Model parameters only; no full ancestral-node reconstruction. Alpha estimates the root value, not all internal nodes. Minimum/maximum are logged extrema, not 95% intervals. ML summaries describe logged fits, not posterior samples.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "bayestraits-model-a-ml",
  "method": "BayesTraits",
  "run_id": "run_20261109_235824_1a8c45ab",
  "seconds": 1.0,
  "requested": {
    "trait_columns": [
      "Brain size species mean"
    ],
    "trait_column": "Brain size species mean",
    "model": "CONTINUOUS_RANDOM_WALK",
    "selected_trait_columns": [
      "Brain size species mean"
    ],
    "analysis_method": "ML",
    "ml_tries": 20,
    "iterations": 5050000,
    "sample_frequency": 10000,
    "burnin": 50000,
    "hyper_prior_all": "",
    "revjump_hp": "",
    "restrict_all": "",
    "stones": "",
    "extra_commands": "",
    "random_seed": 29,
    "auto_map_categorical": false,
    "continuous_asr": false,
    "continuous_transform": "log10",
    "continuous_display_scale": "analysis",
    "continuous_plot_scale": "analysis",
    "selected_node_ids": [],
    "fossil_states": {},
    "use_tree_collection": false,
    "threads": 4,
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Brain size species mean",
      "source_columns": [
        "Brain size species mean"
      ]
    }
  },
  "effective": {
    "model_name": "BayesTraits Continuous: Random Walk (Model A)",
    "result_kind": "trait_model_statistics",
    "trait_columns": [
      "Brain size species mean"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 0,
    "analysis_method": "ML",
    "tree_count": 1,
    "sample_count": 1,
    "node_estimates": false,
    "tree_set": false
  },
  "engine": {
    "bayestraits_executable": {
      "path": "<local>/BayesTraitsV5.exe",
      "sha256": "caf64a7979e20b81db3dbfb603ce3333c0cf8b5620a518eb7629d59350a4f997"
    }
  },
  "outputs": [
    {
      "id": "trait_result_8788db74c2c3",
      "type": "trait_result",
      "path": "runs/run_20261109_235824_1a8c45ab/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "bayestraits-model-a-ml.json"
}
```
