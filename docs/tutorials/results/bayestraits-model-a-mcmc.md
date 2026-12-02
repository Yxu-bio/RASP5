# bayestraits-model-a-mcmc

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/bayestraits-model-a-mcmc.png)

## Node estimates

共41行，[完整CSV](bayestraits-model-a-mcmc--node-estimates.csv)。

| Node | Median | 95% posterior interval lower | 95% posterior interval upper |
| --- | --- | --- | --- |
| 43 | 124.51972 | 82.160032 | 187.59488 |
| 44 | 79.898502 | 53.159352 | 113.01292 |
| 45 | 82.27823 | 51.271717 | 113.65035 |
| 46 | 86.206048 | 56.172249 | 130.71317 |
| 47 | 102.17223 | 58.353576 | 167.20727 |
| 48 | 76.925283 | 45.204291 | 124.66168 |
| 49 | 90.553909 | 57.103004 | 135.98059 |
| 50 | 88.621835 | 56.297736 | 133.71408 |
| 51 | 84.919791 | 48.750817 | 129.82981 |
| 52 | 84.831787 | 55.899272 | 120.42902 |


Trait: Brain size species mean | Values: Original scale (back-transformed). Posterior intervals; convergence is not assessed by this summary. Root: model-building Alpha samples; other nodes: loaded-model MCMC.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "bayestraits-model-a-mcmc",
  "method": "BayesTraits",
  "run_id": "run_20261109_235826_fdb71162",
  "seconds": 5.86,
  "requested": {
    "trait_columns": [
      "Brain size species mean"
    ],
    "trait_column": "Brain size species mean",
    "model": "CONTINUOUS_RANDOM_WALK",
    "selected_trait_columns": [
      "Brain size species mean"
    ],
    "analysis_method": "MCMC",
    "ml_tries": 20,
    "iterations": 200000,
    "sample_frequency": 1000,
    "burnin": 50000,
    "hyper_prior_all": "",
    "revjump_hp": "",
    "restrict_all": "",
    "stones": "",
    "extra_commands": "",
    "random_seed": 29,
    "auto_map_categorical": false,
    "continuous_asr": true,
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
    "model_name": "BayesTraits Continuous ASR",
    "result_kind": "continuous_trait",
    "trait_columns": [
      "Brain size species mean"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 41,
    "analysis_method": "MCMC",
    "trait_transform": "log10",
    "trait_display_scale": "original",
    "trait_plot_scale": "analysis",
    "tree_count": 1,
    "sample_count": 151,
    "node_count": 41,
    "color_scale_min": 0.212380838972,
    "color_scale_max": 2.6905565082,
    "node_estimates": true,
    "uncertainty_kind": "posterior_interval",
    "experimental": false
  },
  "engine": {
    "bayestraits_executable": {
      "path": "<local>/BayesTraitsV5.exe",
      "sha256": "caf64a7979e20b81db3dbfb603ce3333c0cf8b5620a518eb7629d59350a4f997"
    }
  },
  "outputs": [
    {
      "id": "trait_result_f5f8169a5395",
      "type": "trait_result",
      "path": "runs/run_20261109_235826_fdb71162/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "bayestraits-model-a-mcmc.json"
}
```
