# s-bayestraits-continuous

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-bayestraits-continuous.png)

## Node estimates

共41行，[完整CSV](s-bayestraits-continuous--node-estimates.csv)。

| Node | Median | 95% tree-mixture posterior interval lower | 95% tree-mixture posterior interval upper | Trees with clade | Selected trees | Posterior samples |
| --- | --- | --- | --- | --- | --- | --- |
| 43 | 128.10395 | 84.869291 | 200.43321 | 5 | 5 | 755 |
| 44 | 80.047477 | 55.464311 | 111.24087 | 5 | 5 | 755 |
| 45 | 82.950739 | 58.684467 | 115.79548 | 5 | 5 | 755 |
| 46 | 88.639158 | 54.754361 | 137.72885 | 5 | 5 | 755 |
| 47 | 101.27824 | 55.421923 | 180.30514 | 5 | 5 | 755 |
| 48 | 76.369563 | 43.196492 | 128.79319 | 5 | 5 | 755 |
| 49 | 88.245738 | 55.737155 | 139.55097 | 5 | 5 | 755 |
| 50 | 89.429196 | 56.841457 | 138.06942 | 5 | 5 | 755 |
| 51 | 82.221339 | 49.103547 | 135.09323 | 5 | 5 | 755 |
| 52 | 84.309693 | 52.711341 | 129.50258 | 5 | 5 | 755 |


Trait: Brain size species mean | Values: Original scale (back-transformed). Posterior intervals; convergence is not assessed by this summary. Equal-weight mixture of successful trees with each exact clade; not a single multi-tree MCMC chain. Root: model-building Alpha samples; other nodes: loaded-model MCMC.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-bayestraits-continuous",
  "method": "S-BayesTraits",
  "run_id": "run_20261109_235833_52a819d9",
  "seconds": 12.88,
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
    "use_tree_collection": true,
    "threads": 4,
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
        72,
        31,
        86,
        23,
        31
      ]
    }
  },
  "effective": {
    "model_name": "S-BayesTraits Continuous ASR",
    "result_kind": "continuous_trait",
    "trait_columns": [
      "Brain size species mean"
    ],
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "result_node_count": 41,
    "analysis_method": "MCMC",
    "trait_transform": "log10",
    "trait_display_scale": "original",
    "trait_plot_scale": "analysis",
    "tree_count": 5,
    "sample_count": 755,
    "node_count": 41,
    "color_scale_min": 0.212380838972,
    "color_scale_max": 2.6905565082,
    "node_estimates": true,
    "uncertainty_kind": "posterior_interval",
    "experimental": false,
    "failed_tree_count": 0,
    "threads": 4,
    "tree_set": true
  },
  "engine": {
    "bayestraits_executable": {
      "path": "<local>/BayesTraitsV5.exe",
      "sha256": "caf64a7979e20b81db3dbfb603ce3333c0cf8b5620a518eb7629d59350a4f997"
    }
  },
  "outputs": [
    {
      "id": "trait_result_0b39573bf4d7",
      "type": "trait_result",
      "path": "runs/run_20261109_235833_52a819d9/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "s-bayestraits-continuous.json"
}
```
