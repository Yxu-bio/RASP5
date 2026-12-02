# r-bgb-dec

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/r-bgb-dec.png)

## Node ranges

共18行，[完整CSV](r-bgb-dec--node-ranges.csv)。

| Node | Top range(s) | Probability (%) |
| --- | --- | --- |
| 20 | C | 95.316283 |
| 21 | B | 72.009866 |
| 22 | C | 57.066929 |
| 23 | C | 90.840818 |
| 24 | C | 68.075819 |
| 25 | C | 36.573072 |
| 26 | A | 93.987951 |
| 27 | A | 43.878288 |
| 28 | A | 28.675595 |
| 29 | A | 54.263627 |




## All range probabilities

共270行，[完整CSV](r-bgb-dec--all-range-probabilities.csv)。

| Node | Range | Probability (%) |
| --- | --- | --- |
| 20 | C | 95.316283 |
| 20 | BC | 2.4044709 |
| 20 | AC | 0.83504634 |
| 20 | CD | 0.68027195 |
| 20 | B | 0.43511587 |
| 20 | ABC | 0.089352394 |
| 20 | BCD | 0.081130284 |
| 20 | A | 0.058451334 |
| 20 | ACD | 0.031177986 |
| 20 | D | 0.024795503 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "r-bgb-dec",
  "method": "BioGeoBEARS-DEC",
  "run_id": "run_20261110_000450_6afd69fe",
  "seconds": 13.19,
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
    "null_range_mode": "",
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
    }
  },
  "effective": {
    "generated": {
      "model_name": "DEC",
      "max_range_size": 4,
      "include_null_range": false,
      "null_range_mode": "exclude",
      "cores": 4,
      "period_times": [
        0.0
      ],
      "time_matrix_kind": "dispersal_multipliers",
      "root_age": null,
      "scale_tree_to_root_age": false
    },
    "engine_reported": {
      "model_name": "DEC",
      "treefile": "input_tree.nwk",
      "geogfile": "geog.data",
      "area_names": [
        "A",
        "B",
        "C",
        "D"
      ],
      "max_range_size": 4,
      "include_null_range": false,
      "requested_include_null_range": false,
      "null_range_mode": "exclude",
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
      "requested_cores": 4,
      "cores_fallback_to_one": false,
      "cores": 4,
      "time_matrix_kind": "dispersal_multipliers",
      "timeperiods_filename": {},
      "dispersal_multipliers_filename": {},
      "areas_allowed_filename": {},
      "areas_adjacency_filename": {},
      "distances_filename": {},
      "tip_count": 19,
      "internal_node_count": 18,
      "j_parameter_mode": "fixed",
      "j_parameter_init": 0,
      "j_parameter_est": 0,
      "nested_start_used": false,
      "nested_base_model": "",
      "nested_dstart": "NA",
      "nested_estart": "NA",
      "nested_jstart": "NA",
      "nested_base_loglik": "NA",
      "nested_base_reused": false
    }
  },
  "engine": {
    "rscript": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    },
    "wrapper": {
      "path": "<local>/bgb_runner.R",
      "sha256": "b0382c108b791d737055ef9d315dcdbf3002f63a293cace5330defbcf2aecbe0"
    }
  },
  "outputs": [
    {
      "id": "reconstruction_result_e7eeb010a494",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000450_6afd69fe/bgb_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "r-bgb-dec.json"
}
```
