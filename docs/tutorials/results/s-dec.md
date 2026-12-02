# s-dec

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-dec.png)

## Node ranges

共18行，[完整CSV](s-dec--node-ranges.csv)。

| Node | Top range(s) | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 100 | 5 | 5 |
| 21 | B | 100 | 5 | 5 |
| 22 | BC | 100 | 3 | 5 |
| 23 | C | 100 | 5 | 5 |
| 24 | BC | 86.138794 | 4 | 5 |
| 25 | BC | 57.542992 | 3 | 5 |
| 26 | A | 100 | 5 | 5 |
| 27 | ABC | 38.756381 | 5 | 5 |
| 28 | CD | 100 | 5 | 5 |
| 29 | BCD | 75.068385 | 4 | 5 |




## All range probabilities

共74行，[完整CSV](s-dec--all-range-probabilities.csv)。

| Node | Range | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 100 | 5 | 5 |
| 21 | B | 100 | 5 | 5 |
| 22 | BC | 100 | 3 | 5 |
| 23 | C | 100 | 5 | 5 |
| 24 | BC | 86.138794 | 4 | 5 |
| 24 | C | 13.861206 | 4 | 5 |
| 25 | BC | 57.542992 | 3 | 5 |
| 25 | B | 22.872637 | 3 | 5 |
| 25 | C | 19.584371 | 3 | 5 |
| 26 | A | 100 | 5 | 5 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-dec",
  "method": "S-DEC",
  "run_id": "run_20261110_000609_4795e625",
  "seconds": 1.7,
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
      "CD"
    ],
    "exclude_ranges": [],
    "use_include_list": false,
    "max_areas": 4,
    "threads": 4,
    "root_age": "",
    "period_times": [
      0.0
    ],
    "dispersal_matrices": [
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
    "period_include_area_bits": [
      ""
    ],
    "period_exclude_area_bits": [
      ""
    ],
    "mrca_constraints": [],
    "include_splits": false,
    "allow_ambiguous": true,
    "opt_method": "bobyqa",
    "mode": "optimize",
    "use_fixed_rates": false,
    "dispersion": 0.1,
    "extinction": 0.1,
    "expm_mode": "",
    "lwr_threshold_enabled": false,
    "lwr_threshold": 0.0,
    "extra_control_lines": [],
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
        131,
        816,
        109,
        354,
        464
      ]
    }
  },
  "effective": {
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "failed_tree_count": 0,
    "unmatched_tree_count": 0,
    "unmatched_clade_count": 6,
    "result_node_count": 18
  },
  "engine": {
    "lagrange_ng_executable": {
      "path": "<local>/lagrange-ng.exe",
      "sha256": "dd13911eed072c09d24e07fa9b8fa737b98a50c013e0eb8f1169005665bff048"
    }
  },
  "outputs": [
    {
      "id": "reconstruction_result_fea4a4cc9fe5",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000609_4795e625/sdec_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "s-dec.json"
}
```
