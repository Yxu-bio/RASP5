# s-r-bgb

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-r-bgb.png)

## Node ranges

共18行，[完整CSV](s-r-bgb--node-ranges.csv)。

| Node | Top range(s) | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 98.863225 | 5 | 5 |
| 21 | B | 98.533456 | 5 | 5 |
| 22 | BC | 97.694786 | 5 | 5 |
| 23 | C | 99.884659 | 5 | 5 |
| 24 | BC | 95.155804 | 4 | 5 |
| 25 | BC | 77.09439 | 4 | 5 |
| 26 | A | 99.826958 | 5 | 5 |
| 27 | ABC | 57.479244 | 5 | 5 |
| 28 | CD | 93.264484 | 5 | 5 |
| 29 | BCD | 75.227934 | 3 | 5 |




## All range probabilities

共270行，[完整CSV](s-r-bgb--all-range-probabilities.csv)。

| Node | Range | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 98.863225 | 5 | 5 |
| 20 | BC | 0.99933279 | 5 | 5 |
| 20 | AC | 0.1132677 | 5 | 5 |
| 20 | CD | 0.021871437 | 5 | 5 |
| 20 | ABC | 0.0014853204 | 5 | 5 |
| 20 | B | 0.00034323653 | 5 | 5 |
| 20 | BCD | 0.00033316722 | 5 | 5 |
| 20 | ACD | 0.0001247742 | 5 | 5 |
| 20 | A | 8.8627369e-06 | 5 | 5 |
| 20 | AB | 3.7327217e-06 | 5 | 5 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-r-bgb",
  "method": "S-BioGeoBEARS-DEC",
  "run_id": "run_20261110_000617_940c2a78",
  "seconds": 11.55,
  "requested": {
    "area_names": [
      "A",
      "B",
      "C",
      "D"
    ],
    "range_matrix": [
      [
        false,
        true,
        true,
        true
      ],
      [
        false,
        false,
        true,
        true
      ],
      [
        false,
        false,
        false,
        true
      ],
      [
        false,
        false,
        false,
        false
      ]
    ],
    "include_ranges": [
      "AB",
      "AC",
      "AD",
      "BC",
      "BD",
      "CD",
      "ABC",
      "ABD",
      "ACD",
      "BCD",
      "ABCD"
    ],
    "exclude_ranges": [],
    "taxon_ranges": [],
    "max_areas": 4,
    "min_max_areas": 1,
    "cores": 4,
    "model_name": "DEC",
    "test_j_models": true,
    "include_null_range": false,
    "null_range_mode": "exclude",
    "root_age": "",
    "period_times": [
      0.0
    ],
    "time_matrix_kind": "dispersal_multipliers",
    "period_matrices": [
      [
        [
          1.0,
          1.0,
          1.0,
          1.0
        ],
        [
          1.0,
          1.0,
          1.0,
          1.0
        ],
        [
          1.0,
          1.0,
          1.0,
          1.0
        ],
        [
          1.0,
          1.0,
          1.0,
          1.0
        ]
      ]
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
    },
    "tree_set_profile": {
      "pre_burnin": 0,
      "post_burnin": 0,
      "random_sampling": true,
      "requested_sample_size": 5,
      "selected_tree_count": 5,
      "selected_source_indices": [
        344,
        149,
        26,
        168,
        440
      ]
    }
  },
  "effective": {
    "model_name": "DEC",
    "display_model_name": "DEC (no null range)",
    "max_range_size": 4,
    "include_null_range": false,
    "null_range_mode": "exclude",
    "requested_threads": 4,
    "threads": 4,
    "per_tree_cores": 1,
    "include_ranges": [
      "A",
      "B",
      "C",
      "D",
      "AB",
      "AC",
      "AD",
      "BC",
      "BD",
      "CD",
      "ABC",
      "ABD",
      "ACD",
      "BCD",
      "ABCD"
    ],
    "exclude_ranges": [],
    "time_matrix_kind": "dispersal_multipliers",
    "period_times": [
      0.0
    ],
    "root_age": "",
    "scale_tree_to_root_age": false,
    "aggregation_mode": "legacy_exact_clade",
    "batch_runner": true,
    "batch_count": 4,
    "effective_tree_count": 5,
    "input_tree_count": 5,
    "failed_tree_count": 0,
    "zero_contribution_tree_count": 0,
    "unmatched_clade_observation_count": 4,
    "unmatched_tree_count": 0,
    "unmatched_clade_count": 4,
    "result_node_count": 18
  },
  "engine": {
    "rscript_executable": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    },
    "biogeobears_wrapper": {
      "path": "<local>/bgb_runner.R",
      "sha256": "b0382c108b791d737055ef9d315dcdbf3002f63a293cace5330defbcf2aecbe0"
    }
  },
  "outputs": [
    {
      "id": "reconstruction_result_79c570e10259",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000617_940c2a78/sbgb_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "s-r-bgb.json"
}
```
