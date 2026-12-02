# dec

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/dec.png)

## Node ranges

共18行，[完整CSV](dec--node-ranges.csv)。

| Node | Top range(s) | Probability (%) |
| --- | --- | --- |
| 20 | C | 99.815623 |
| 21 | B | 99.707544 |
| 22 | BC | 99.50276 |
| 23 | C | 99.991564 |
| 24 | BC | 95.401938 |
| 25 | B | 54.229765 |
| 26 | A | 99.806922 |
| 27 | AB | 60.88451 |
| 28 | CD | 83.986744 |
| 29 | BCD | 28.702383 |




## All range probabilities

共199行，[完整CSV](dec--all-range-probabilities.csv)。

| Node | Range | Probability (%) |
| --- | --- | --- |
| 20 | C | 99.815623 |
| 20 | BC | 0.14311546 |
| 20 | AC | 0.030898837 |
| 20 | CD | 0.010166853 |
| 20 | ABC | 0.00019569103 |
| 21 | B | 99.707544 |
| 21 | BC | 0.24381602 |
| 21 | AB | 0.037396028 |
| 21 | BD | 0.010703248 |
| 21 | ABC | 0.00030696589 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "dec",
  "method": "DEC",
  "run_id": "run_20261110_000445_de9ed910",
  "seconds": 1.22,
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
    "period_include_area_bits": [],
    "period_exclude_area_bits": [],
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
    }
  },
  "effective": {
    "generated": {
      "max_areas": 4,
      "workers": 4,
      "threads_per_worker": 1,
      "include_splits": false,
      "opt_method": "bobyqa",
      "mode": "optimize",
      "dispersion": null,
      "extinction": null,
      "expm_mode": null,
      "allow_ambiguous": true,
      "lwr_threshold": null,
      "extra_control_lines": [],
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
      "root_age": ""
    },
    "engine_reported": [
      {
        "dispersion": 0.0340993066464957,
        "distance-penalty": null,
        "extinction": 0.008558568508498256
      }
    ]
  },
  "engine": {
    "path": "<local>/lagrange-ng.exe",
    "sha256": "dd13911eed072c09d24e07fa9b8fa737b98a50c013e0eb8f1169005665bff048"
  },
  "outputs": [
    {
      "id": "reconstruction_result_c95b673c9a7a",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000445_de9ed910/input_tree.nwk.results.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "dec.json"
}
```
