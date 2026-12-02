# rust-sources

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

## Source assignment counts

共4行，[完整CSV](rust-sources--source-assignment-counts.csv)。

| Assignment status | Original events |
| --- | --- |
| probability distribution | 2109 |
| state transition | 0 |
| undetermined | 0 |
| not applicable | 3936 |


Route candidates are conditional contributions, not additional original events. Undetermined events contribute no network edge.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "rust-sources",
  "method": "biogeo-rs Source Attribution",
  "requested": {
    "source_bsm_object_id": "biogeo_rs_bsm_7da24669cecb",
    "source_seed": null,
    "allocation_mode": "probabilities",
    "threads": "auto",
    "backend": "biogeo-rs"
  },
  "effective": {
    "format": "biogeo-bsm-source-attribution-v2",
    "algorithm": "effective-dmat-joint-conditional-v1",
    "rng_protocol": "none",
    "source_seed": "NA",
    "fingerprint_algorithm": "fnv1a64",
    "analysis_result_fingerprint": "4161d4926bd3e6c4",
    "bsm_content_fingerprint": "a6ac73d6bf87ead6",
    "dictionary_fingerprint": "8379a972f59a17de",
    "model_fingerprint": "352108f6c28ae339",
    "event_id_protocol": "sample-scope-location-ordinal-v1",
    "row_order": "anagenetic_then_cladogenetic_preserving_input_table_order",
    "chunk_rows": "256",
    "source_semantics": "conditional_auxiliary_allocation_not_new_history",
    "weight_semantics": "effective_fitted_dmat_source_row_target_column",
    "anagenetic_period_rule": "stored_segment_q_index",
    "cladogenetic_period_rule": "engine_stratum_index_at_node_age_younger_at_boundary_tolerance_1e-12",
    "multi_area_founder_rule": "joint_source_target_conditional_probability",
    "zero_weight_rule": "undetermined_no_uniform_fallback",
    "node_edge_area_state_mapping": "identity_to_bound_bsm_and_fit",
    "time_units": "input_tree_branch_length_units",
    "threads": "auto",
    "actual_workers": "16",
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
  "tables": "rust-sources.json"
}
```
