# bbm

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

**旧版运行（2026-11-10）：** 下方设置中的 `JC` 是当时界面记录的选项；引擎实际估计了地区缺失／存在的频率。这些数值不是固定频率结果。要按 Fixed (JC) 解释，请在当前版本重跑。[配对复核记录](../../empirical-reconstruction-audit-20261130.md)

![实际界面](../assets/bbm.png)

## Node ranges

共18行，[完整CSV](bbm--node-ranges.csv)。

| Node | Top range(s) | Probability (%) |
| --- | --- | --- |
| 20 | C | 93.95225 |
| 21 | B | 91.908867 |
| 22 | C | 50.217557 |
| 23 | C | 94.347539 |
| 24 | C | 54.846512 |
| 25 | B | 43.263249 |
| 26 | A | 97.256061 |
| 27 | A | 85.962297 |
| 28 | C | 31.994991 |
| 29 | B | 33.373296 |




## All range probabilities

共270行，[完整CSV](bbm--all-range-probabilities.csv)。

| Node | Range | Probability (%) |
| --- | --- | --- |
| 20 | C | 93.95225 |
| 20 | BC | 4.2035739 |
| 20 | AC | 0.83893956 |
| 20 | CD | 0.70061405 |
| 20 | B | 0.16558742 |
| 20 | ABC | 0.037535498 |
| 20 | A | 0.033047555 |
| 20 | BCD | 0.031346593 |
| 20 | D | 0.027598628 |
| 20 | ACD | 0.0062560805 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "bbm",
  "method": "BBM",
  "run_id": "run_20261110_000631_9af6367b",
  "seconds": 4.72,
  "requested": {
    "area_names": [
      "A",
      "B",
      "C",
      "D"
    ],
    "max_areas": 4,
    "include_null_range": false,
    "chain_length": 50000,
    "sample_frequency": 100,
    "discard_samples": 100,
    "chains": 4,
    "temperature": 0.1,
    "state_frequency_model": "JC",
    "dirichlet_alpha": 0.5,
    "dirichlet_beta": 0.5,
    "rate_variation_model": "EQUAL",
    "gamma_min": 0.001,
    "gamma_max": 100.0,
    "root_distribution": "NULL",
    "custom_root_distribution": "",
    "large_dataset_mode": false,
    "selected_node_ids": [
      "20",
      "21",
      "22",
      "23",
      "24",
      "25",
      "26",
      "27",
      "28",
      "29",
      "30",
      "31",
      "32",
      "33",
      "34",
      "35",
      "36",
      "37"
    ],
    "input_profile": {
      "mode": "encoded",
      "preferred_column": "State",
      "source_columns": [
        "State"
      ],
      "area_names": [
        "A",
        "B",
        "C",
        "D"
      ]
    }
  },
  "effective": {
    "model_name": "BBM",
    "chain_length": 50000,
    "sample_frequency": 100,
    "discard_samples": 100,
    "chains": 4,
    "temperature": 0.1,
    "selected_node_count": 18,
    "output_node_count": 18,
    "node_count": 18,
    "sample_accounting": [
      {
        "raw_sample_rows": 501,
        "expected_sample_rows": 501,
        "discarded_sample_rows": 101,
        "retained_sample_rows": 400,
        "first_generation": 0,
        "last_generation": 50000
      },
      {
        "raw_sample_rows": 501,
        "expected_sample_rows": 501,
        "discarded_sample_rows": 101,
        "retained_sample_rows": 400,
        "first_generation": 0,
        "last_generation": 50000
      }
    ],
    "result_node_count": 18
  },
  "engine": {
    "path": "<local>/mb.3.2.7-win32.exe",
    "sha256": "a7358c7e5b906c1872c8948a89bacf5e3a1966f69adff57f3c5d8f6346d19e62"
  },
  "outputs": [
    {
      "id": "reconstruction_result_5ebaa32ce947",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000631_9af6367b/bbm_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "bbm.json"
}
```
