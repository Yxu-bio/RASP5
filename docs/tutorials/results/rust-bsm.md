# rust-bsm

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

## Events per stochastic history

共100行，[完整CSV](rust-bsm--events-per-stochastic-history.csv)。

| Sample | Anagenetic | Expansion | Local extirpation | Switching | Cladogenetic | Copying | Subset sympatry | Vicariance | Founder event |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 32 | 16 | 16 | 0 | 18 | 18 | 0 | 0 | 0 |
| 1 | 28 | 14 | 14 | 0 | 18 | 17 | 0 | 1 | 0 |
| 2 | 52 | 26 | 26 | 0 | 18 | 16 | 1 | 1 | 0 |
| 3 | 26 | 14 | 12 | 0 | 18 | 16 | 0 | 2 | 0 |
| 4 | 54 | 27 | 27 | 0 | 18 | 16 | 1 | 1 | 0 |
| 5 | 35 | 18 | 17 | 0 | 18 | 15 | 1 | 2 | 0 |
| 6 | 54 | 27 | 27 | 0 | 18 | 18 | 0 | 0 | 0 |
| 7 | 59 | 29 | 30 | 0 | 18 | 16 | 2 | 0 | 0 |
| 8 | 40 | 20 | 20 | 0 | 18 | 16 | 1 | 1 | 0 |
| 9 | 33 | 16 | 17 | 0 | 18 | 16 | 2 | 0 | 0 |


Direct engine counts; no likelihood optimization was repeated.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "rust-bsm",
  "method": "biogeo-rs Stochastic Histories",
  "requested": {
    "backend": "biogeo-rs",
    "source_model": "DEC",
    "source_object_id": "reconstruction_result_0cab251ffa4c",
    "samples": 100,
    "seed": 1,
    "threads": "auto",
    "output_level": "compact"
  },
  "effective": {
    "backend": "biogeo-rs",
    "source_model": "DEC",
    "samples": 100,
    "seed": 1,
    "threads": "auto",
    "output_level": "compact",
    "engine_version": "0.1.7-dev.20260930",
    "exe_sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9"
  },
  "engine": {
    "biogeo_cli": {
      "path": "<local>/biogeo-cli.exe",
      "version": "0.1.7-dev.20260930",
      "sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9"
    }
  },
  "evidence_report_sha256": "166ed0f909a00d31a656f56ee165677e4bb4f850f07d992423a28c6cde17dc3b",
  "input_case": "bsm01",
  "diagnostic_warnings": [],
  "tables": "rust-bsm.json"
}
```
