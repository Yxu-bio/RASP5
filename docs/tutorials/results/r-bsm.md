# r-bsm

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

## Event counts

共5行，[完整CSV](r-bsm--event-counts.csv)。

| Scope | Event | Count |
| --- | --- | --- |
| Anagenetic | d - dispersal | 384 |
| Anagenetic | e - extinction | 387 |
| Cladogenetic | subset (s) | 49 |
| Cladogenetic | sympatry (y) | 288 |
| Cladogenetic | vicariance (v) | 23 |


Normalized events across all saved maps; cladogenetic daughter rows are not counted twice.

## Dispersal routes

共12行，[完整CSV](r-bsm--dispersal-routes.csv)。

| From | To | Total | Mean / map | Anagenetic | Founder-event |
| --- | --- | --- | --- | --- | --- |
| A | B | 71 | 3.55 | 71 | 0 |
| A | C | 66 | 3.3 | 66 | 0 |
| A | D | 44 | 2.2 | 44 | 0 |
| B | A | 21 | 1.05 | 21 | 0 |
| B | C | 29 | 1.45 | 29 | 0 |
| B | D | 21 | 1.05 | 21 | 0 |
| C | A | 15 | 0.75 | 15 | 0 |
| C | B | 46 | 2.3 | 46 | 0 |
| C | D | 27 | 1.35 | 27 | 0 |
| D | A | 18 | 0.9 | 18 | 0 |


All saved routes, without a display threshold.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "r-bsm",
  "method": "BioGeoBEARS-DEC-BSM",
  "requested": {
    "model_config": {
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
      "taxon_ranges": [
        "C",
        "C",
        "B",
        "B",
        "C",
        "C",
        "B",
        "A",
        "A",
        "C",
        "D",
        "B",
        "A",
        "A",
        "A",
        "A",
        "A",
        "A",
        "B"
      ],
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
      ]
    },
    "bsm_nummaps": 20,
    "bsm_seed": 12345,
    "bsm_maxtries_per_branch": 40000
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
      "scale_tree_to_root_age": false,
      "bsm_nummaps": 20,
      "bsm_seed": 12345,
      "bsm_maxnum_maps_to_try": null,
      "bsm_maxtries_per_branch": 40000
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
    },
    "event_summary": {
      "nummaps": 20,
      "ana_rows": 771,
      "clado_rows": 740,
      "normalized_event_count": 1131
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
  "evidence_report_sha256": "166ed0f909a00d31a656f56ee165677e4bb4f850f07d992423a28c6cde17dc3b",
  "input_case": "bsm01",
  "diagnostic_warnings": [],
  "tables": "r-bsm.json"
}
```
