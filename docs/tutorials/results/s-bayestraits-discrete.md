# s-bayestraits-discrete

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-bayestraits-discrete.png)

## Node states

共47行，[完整CSV](s-bayestraits-discrete--node-states.csv)。

| Node | Top state(s) | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 49 | P | 94.324282 | 5 | 5 |
| 50 | P | 85.691003 | 5 | 5 |
| 51 | P | 75.206115 | 5 | 5 |
| 52 | P | 89.360656 | 5 | 5 |
| 53 | P | 27.44926 | 5 | 5 |
| 54 | P | 72.99072 | 5 | 5 |
| 55 | E | 47.036292 | 5 | 5 |
| 56 | L | 45.04594 | 5 | 5 |
| 57 | L | 44.10648 | 5 | 5 |
| 58 | L | 53.199389 | 5 | 5 |




## All state probabilities

共188行，[完整CSV](s-bayestraits-discrete--all-state-probabilities.csv)。

| Node | State | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 49 | P | 94.324282 | 5 | 5 |
| 49 | A | 4.8067781 | 5 | 5 |
| 49 | E | 0.84773966 | 5 | 5 |
| 49 | L | 0.021199992 | 5 | 5 |
| 50 | P | 85.691003 | 5 | 5 |
| 50 | A | 10.111398 | 5 | 5 |
| 50 | E | 3.3002593 | 5 | 5 |
| 50 | L | 0.89733982 | 5 | 5 |
| 51 | P | 75.206115 | 5 | 5 |
| 51 | A | 12.784923 | 5 | 5 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-bayestraits-discrete",
  "method": "S-BayesTraits",
  "run_id": "run_20261109_235807_2aaf7ec7",
  "seconds": 4.47,
  "requested": {
    "trait_columns": [
      "Overwintering_stage"
    ],
    "trait_column": "Overwintering_stage",
    "model": "MULTISTATE",
    "selected_trait_columns": [
      "Overwintering_stage"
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
    "auto_map_categorical": true,
    "continuous_asr": false,
    "continuous_transform": "none",
    "continuous_display_scale": "analysis",
    "continuous_plot_scale": "analysis",
    "selected_node_ids": [
      "49",
      "50",
      "51",
      "52",
      "53",
      "54",
      "55",
      "56",
      "57",
      "58",
      "59",
      "60",
      "61",
      "62",
      "63",
      "64",
      "65",
      "66",
      "67",
      "68",
      "69",
      "70",
      "71",
      "72",
      "73",
      "74",
      "75",
      "76",
      "77",
      "78",
      "79",
      "80",
      "81",
      "82",
      "83",
      "84",
      "85",
      "86",
      "87",
      "88",
      "89",
      "90",
      "91",
      "92",
      "93",
      "94",
      "95"
    ],
    "fossil_states": {},
    "use_tree_collection": true,
    "threads": 4,
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Overwintering_stage",
      "source_columns": [
        "Overwintering_stage"
      ]
    },
    "tree_set_profile": {
      "pre_burnin": 0,
      "post_burnin": 0,
      "random_sampling": true,
      "requested_sample_size": 5,
      "selected_tree_count": 5,
      "selected_source_indices": [
        80,
        91,
        65,
        49,
        35
      ]
    }
  },
  "effective": {
    "model_name": "S-BayesTraits MultiState",
    "result_kind": "discrete_trait",
    "trait_columns": [
      "Overwintering_stage"
    ],
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "result_node_count": 47,
    "analysis_method": "ML",
    "tree_count": 5,
    "sample_count": 5,
    "node_estimates": true,
    "uncertainty_kind": "ancestral_state_probability",
    "experimental": false,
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
      "id": "trait_result_afb9bd7ea2b9",
      "type": "trait_result",
      "path": "runs/run_20261109_235807_2aaf7ec7/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e4c854b864f573c6540d9accdd08604326ae76c4c013e3f0081554dc69afae0",
  "input_case": "traits03",
  "diagnostic_warnings": [],
  "tables": "s-bayestraits-discrete.json"
}
```
