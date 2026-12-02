# r-six-models

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/r-six-models.png)

## Model comparison

共6行，[完整CSV](r-six-models--model-comparison.csv)。

| Model | Status | Converged | Converged starts | Log likelihood | Parameters | AIC | AICc | Delta AIC | Delta AICc | Weight | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BioGeoBEARS-DEC (no null range) | Completed |  | NA | -24.150801 | 2 | 52.301602 | 53.051602 | 5.2899813 | 4.4399813 | 0.034211027 |  |
| BioGeoBEARS-DEC+J (no null range) | Completed |  | NA | -20.50581 | 3 | 47.01162 | 48.61162 | 0 | 0 | 0.31498929 |  |
| BioGeoBEARS-DIVALIKE (no null range) | Completed |  | NA | -23.178326 | 2 | 50.356652 | 51.106652 | 3.3450321 | 2.4950321 | 0.090470387 |  |
| BioGeoBEARS-DIVALIKE+J (no null range) | Completed |  | NA | -20.735318 | 3 | 47.470636 | 49.070636 | 0.45901567 | 0.45901567 | 0.25039278 |  |
| BioGeoBEARS-BAYAREALIKE (no null range) | Completed |  | NA | -27.353465 | 2 | 58.706929 | 59.456929 | 11.695309 | 10.845309 | 0.0013908072 |  |
| BioGeoBEARS-BAYAREALIKE+J (no null range) | Completed |  | NA | -20.526479 | 3 | 47.052958 | 48.652958 | 0.041337293 | 0.041337293 | 0.30854571 |  |




## Likelihood-ratio tests

共3行，[完整CSV](r-six-models--likelihood-ratio-tests.csv)。

| Alternative | Null | LR | df | P | Error |
| --- | --- | --- | --- | --- | --- |
| BioGeoBEARS-DEC+J (no null range) | BioGeoBEARS-DEC (no null range) | 7.2899813 | 1 | 0.0069340199 |  |
| BioGeoBEARS-DIVALIKE+J (no null range) | BioGeoBEARS-DIVALIKE (no null range) | 4.8860164 | 1 | 0.027075088 |  |
| BioGeoBEARS-BAYAREALIKE+J (no null range) | BioGeoBEARS-BAYAREALIKE (no null range) | 13.653971 | 1 | 0.00021977598 |  |




## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "r-six-models",
  "method": "BioGeoBEARS Model Test",
  "run_id": "run_20261110_000507_252bccd1",
  "seconds": 52.66,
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
    }
  },
  "effective": {
    "best_model": "DECJ",
    "criterion": "AICc",
    "effective_model_count": 6,
    "failed_model_count": 0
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
      "id": "reconstruction_result_f9a29ac3845e",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000507_252bccd1/models/model_comparison_dec/bgb_result.json"
    },
    {
      "id": "reconstruction_result_c14c7a0ece94",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000507_252bccd1/models/model_comparison_decj/bgb_result.json"
    },
    {
      "id": "reconstruction_result_6ae2ec47ea8b",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000507_252bccd1/models/model_comparison_divalike/bgb_result.json"
    },
    {
      "id": "reconstruction_result_5f6636fe6622",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000507_252bccd1/models/model_comparison_divalikej/bgb_result.json"
    },
    {
      "id": "reconstruction_result_d7846afcab5b",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000507_252bccd1/models/model_comparison_bayarealike/bgb_result.json"
    },
    {
      "id": "reconstruction_result_6716accd9cc4",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000507_252bccd1/models/model_comparison_bayarealikej/bgb_result.json"
    },
    {
      "id": "model_comparison_9d310aef9fd7",
      "type": "model_comparison",
      "path": "runs/run_20261110_000507_252bccd1/model_comparison.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "r-six-models.json"
}
```
