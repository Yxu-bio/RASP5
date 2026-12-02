# diva

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/diva.png)

## Optimal ranges

共18行，[完整CSV](diva--optimal-ranges.csv)。

| Node | Equally optimal ranges |
| --- | --- |
| 20 | C |
| 21 | B |
| 22 | BC |
| 23 | C |
| 24 | C, BC |
| 25 | B, BC |
| 26 | A |
| 27 | AB, AC, ABC |
| 28 | CD |
| 29 | BC, BD, BCD |


Equally optimal alternatives, not statistical probabilities.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "diva",
  "method": "DIVA",
  "run_id": "run_20261110_000443_0e773ac5",
  "seconds": 0.83,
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
    "fossil_values": [],
    "fossil_node_signature": [],
    "use_final_tree": false,
    "max_areas_enabled": true,
    "max_areas": 4,
    "allow_extinction": false,
    "allow_reconstruction": false,
    "max_reconstructions": 100,
    "random_step_enabled": false,
    "random_step": 2,
    "final_tree_max_enabled": false,
    "max_reconstructions_for_final_tree": 1000,
    "keep_enabled": true,
    "keep_value": 65536,
    "threads": 4,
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
    "exclude_command": "",
    "fossil_command": "",
    "optimize_command": "optimize Maxareas=4 min_t=65536 rand=2 keep=65536;",
    "return_code": 0
  },
  "engine": {
    "path": "<local>/DIVA.exe",
    "sha256": "945620c1a56e3d386beb3d3126a331628953b4e704b0254de05c5e9818ff8858"
  },
  "outputs": [
    {
      "id": "reconstruction_result_8744853b7fe7",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000443_0e773ac5/t1_d1.diva.console.log"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "diva.json"
}
```
