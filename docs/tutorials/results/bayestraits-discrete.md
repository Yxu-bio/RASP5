# bayestraits-discrete

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/bayestraits-discrete.png)

## Node states

共47行，[完整CSV](bayestraits-discrete--node-states.csv)。

| Node | Top state(s) | Probability (%) |
| --- | --- | --- |
| 49 | P | 25.0094 |
| 50 | A, E, L, P | 25 |
| 51 | A, E, L, P | 25 |
| 52 | A, E, L, P | 25 |
| 53 | A, E, L, P | 25 |
| 54 | A, E, L, P | 25 |
| 55 | A, E, L, P | 25 |
| 56 | A, E, L, P | 25 |
| 57 | A, E, L, P | 25 |
| 58 | A, E, L, P | 25 |




## All state probabilities

共188行，[完整CSV](bayestraits-discrete--all-state-probabilities.csv)。

| Node | State | Probability (%) |
| --- | --- | --- |
| 49 | P | 25.0094 |
| 49 | L | 25 |
| 49 | E | 24.9982 |
| 49 | A | 24.9924 |
| 50 | A | 25 |
| 50 | E | 25 |
| 50 | L | 25 |
| 50 | P | 25 |
| 51 | A | 25 |
| 51 | E | 25 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "bayestraits-discrete",
  "method": "BayesTraits",
  "run_id": "run_20261109_235805_e3c294ea",
  "seconds": 1.38,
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
    "use_tree_collection": false,
    "threads": 4,
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Overwintering_stage",
      "source_columns": [
        "Overwintering_stage"
      ]
    }
  },
  "effective": {
    "model_name": "BayesTraits MultiState",
    "result_kind": "discrete_trait",
    "trait_columns": [
      "Overwintering_stage"
    ],
    "input_tree_count": 1,
    "effective_tree_count": 1,
    "result_node_count": 47,
    "analysis_method": "ML",
    "tree_count": 1,
    "sample_count": 1,
    "node_estimates": true,
    "uncertainty_kind": "ancestral_state_probability",
    "experimental": false,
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
      "id": "trait_result_b171f65d63fa",
      "type": "trait_result",
      "path": "runs/run_20261109_235805_e3c294ea/trait_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e4c854b864f573c6540d9accdd08604326ae76c4c013e3f0081554dc69afae0",
  "input_case": "traits03",
  "diagnostic_warnings": [],
  "tables": "bayestraits-discrete.json"
}
```
