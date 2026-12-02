# s-diva

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-diva.png)

## Node ranges

共18行，[完整CSV](s-diva--node-ranges.csv)。

| Node | Top range(s) | State support (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 100 | 5 | 5 |
| 21 | B | 100 | 5 | 5 |
| 22 | BC | 100 | 1 | 5 |
| 23 | C | 100 | 5 | 5 |
| 24 | BC, C | 50 | 1 | 5 |
| 25 | BC | 50 | 5 | 5 |
| 26 | A | 100 | 5 | 5 |
| 27 | AC | 46.666667 | 5 | 5 |
| 28 | CD | 100 | 5 | 5 |
| 29 | BC, BCD, BD | 33.333333 | 1 | 5 |




## All range supports

共270行，[完整CSV](s-diva--all-range-supports.csv)。

| Node | Range | State support (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 100 | 5 | 5 |
| 20 | A | 0 | 5 | 5 |
| 20 | AB | 0 | 5 | 5 |
| 20 | ABC | 0 | 5 | 5 |
| 20 | ABCD | 0 | 5 | 5 |
| 20 | ABD | 0 | 5 | 5 |
| 20 | AC | 0 | 5 | 5 |
| 20 | ACD | 0 | 5 | 5 |
| 20 | AD | 0 | 5 | 5 |
| 20 | B | 0 | 5 | 5 |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-diva",
  "method": "S-DIVA",
  "run_id": "run_20261110_000606_d34f0171",
  "seconds": 1.36,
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
    },
    "tree_set_profile": {
      "pre_burnin": 0,
      "post_burnin": 0,
      "random_sampling": true,
      "requested_sample_size": 5,
      "selected_tree_count": 5,
      "selected_source_indices": [
        685,
        390,
        449,
        761,
        920
      ]
    }
  },
  "effective": {
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "failed_tree_count": 0,
    "unmatched_tree_count": 0,
    "unmatched_clade_count": 12,
    "result_node_count": 18
  },
  "engine": {
    "diva_executable": {
      "path": "<local>/DIVA.exe",
      "sha256": "945620c1a56e3d386beb3d3126a331628953b4e704b0254de05c5e9818ff8858"
    }
  },
  "outputs": [
    {
      "id": "reconstruction_result_bd1bea2b998d",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000606_d34f0171/sdiva_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "s-diva.json"
}
```
