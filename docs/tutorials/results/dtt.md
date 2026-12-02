# dtt

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/dtt.png)

## DTT time slices

共51行，[完整CSV](dtt--dtt-time-slices.csv)。

| Age | Total mean | Total lower | Total upper | Contributing trees | Replicates |
| --- | --- | --- | --- | --- | --- |
| 73.00302 | 0 | 0 | 0 | 1 | 100 |
| 71.54296 | 0.0001181284 | 0 | 0.0011379957 | 1 | 100 |
| 70.082899 | 0.00022321485 | 0 | 0.0011379957 | 1 | 100 |
| 68.622839 | 0.00060724436 | 0 | 0.00075866382 | 1 | 100 |
| 67.162778 | 0.0079487467 | 0 | 0.077793241 | 1 | 100 |
| 65.702718 | 0.017435749 | 0 | 0.12556289 | 1 | 100 |
| 64.242658 | 0.023258432 | 0 | 0.12823629 | 1 | 100 |
| 62.782597 | 0.027044024 | 0 | 0.12823629 | 1 | 100 |
| 61.322537 | 0.018537116 | 0 | 0.091814475 | 1 | 100 |
| 59.862476 | 0.025388911 | 0 | 0.15673077 | 1 | 100 |


Time-slicing with replacement bootstrap; saved phytools fastAnc + 95% CI point estimates. Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. Means use pooled tree/rarefaction replicates. Gradual split: the nearer endpoint has higher sampling probability.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "dtt",
  "method": "DTT",
  "run_id": "run_20261109_235755_6635d579",
  "seconds": 19.42,
  "requested": {
    "trait_column": "Brain size species mean",
    "transform": "log10",
    "split_method": "gradual_corrected",
    "time_unit": "tree units",
    "youngest_tip_age": 0.0,
    "time_step": 1.4600604,
    "oldest_slice": 73.00302,
    "youngest_slice": 0.0,
    "bootstrap_count": 100,
    "seed": 1,
    "threads": 2,
    "dated_tree_confirmed": true,
    "scope_taxa": [],
    "scope_name": "Whole tree",
    "partition": false,
    "groups": [],
    "source_result_object_id": "trait_result_fe6255be8a1c",
    "source_result_sha256": "eedc177f1bf5e4e9e854a3f421eaa7570d913e5e61bd5b9c22fea08be4cfa521",
    "estimator": "phytools fastAnc + 95% CI",
    "input_profile": {
      "mode": "saved_reconstruction",
      "preferred_column": "Brain size species mean"
    }
  },
  "effective": {
    "trait_column": "Brain size species mean",
    "transform": "log10",
    "split_method": "gradual_corrected",
    "time_unit": "tree units",
    "youngest_tip_age": 0.0,
    "time_step": 1.4600604,
    "oldest_slice": 73.00302,
    "youngest_slice": 0.0,
    "bootstrap_count": 100,
    "seed": 1,
    "threads": 2,
    "dated_tree_confirmed": true,
    "scope_taxa": [],
    "scope_name": "Whole tree",
    "partition": false,
    "groups": [],
    "result_kind": "dtt",
    "method": "DTT",
    "input_tree_count": 1,
    "scientific_method": {
      "estimator": "phytools fastAnc + 95% CI (mean; saved reference-tree estimates)",
      "bootstrap": "branches with replacement; rarefaction n down to 5, or n when n < 5",
      "split_weights": "endpoint_proximity",
      "node_boundary": "inclusive; 8-epsilon scaled roundoff tolerance",
      "summary": "pooled replicate mean; percentile interval",
      "note": "Time-slicing with replacement bootstrap; saved phytools fastAnc + 95% CI point estimates. Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. Means use pooled tree/rarefaction replicates. Gradual split: the nearer endpoint has higher sampling probability.",
      "paper_doi": "10.1126/sciadv.aeb0801",
      "groups": [
        {
          "name": "Remaining lineages",
          "taxa": []
        }
      ],
      "threads": 1,
      "versions": [
        [
          "R version 4.5.3 (2026-03-11 ucrt)",
          "2.5.2"
        ]
      ],
      "observed_points": {
        "format": "rasp5_dtt_observed_points_v1",
        "path": "observed_points.tsv",
        "sha256": "b7a461c8bb5f9ccfc73bf159b7d62ecd4727fae34da3ad415473cb45c192397e",
        "rows": 42,
        "age_basis": "reference_tree_tip_age",
        "reference_tree": "observation_reference.nwk",
        "reference_tree_sha256": "97a50238080a6e7e25318f72dfef921ffefb067f577f9ee24b998fbc54897487"
      },
      "reconstruction": {
        "format": "rasp5_dtt_reconstruction_v1",
        "path": "reconstruction.json",
        "sha256": "8f2cab99a064c4f3b6429c521ece78299df4dec189f0dd61eff13029f53002a3",
        "source_result_object_id": "trait_result_fe6255be8a1c",
        "source_result_sha256": "eedc177f1bf5e4e9e854a3f421eaa7570d913e5e61bd5b9c22fea08be4cfa521"
      },
      "interactive_plot": {
        "format": "rasp5_dtt_interactive_plot_v1",
        "basis": "saved_reference_endpoints",
        "default_slices": 10,
        "interpolation": "linear on the saved analysis scale; display only",
        "log10_range": [
          0.2477380116753946,
          2.6657322327167203
        ],
        "manifest": "figures/plot_manifest.json",
        "manifest_sha256": "a9ec696ad50449f93aecb8b044ceb4a85ece25a245b319c48b557e7c6ed32bed"
      },
      "figure_format": "rasp5_dtt_figures_v4",
      "point_plot": {
        "observed_tip": 42,
        "fastAnc_node": 0,
        "reconstruction_node": 41,
        "nonpositive": 0,
        "in_window": 83,
        "sample_rows": 1262,
        "sample_occurrences": 746600,
        "sampled_nonpositive": 0,
        "left_axis": "log10 of original trait",
        "right_axis": "variance of log10 trait",
        "note": "Left axis: one observed trait per taxon at its reference time-tree tip age. No ancestral node or bootstrap sample points, interpolation or jitter. S-DTT uses the same reference observations once; all selected trees still contribute to variance. Right axis: variance of log10 trait. Scatter follows the paper's observation layer, not its unavailable final plotting code.",
        "observations": 42,
        "observations_in_window": 42,
        "omitted_observations": 0,
        "plotted_observations": 42,
        "kind": "observed_taxa",
        "age_basis": "reference_tree_tip_age"
      },
      "figures": {
        "total": {
          "png": {
            "path": "figures/total.png",
            "sha256": "88ae56554f54078ef6f5045790bfd8499b35b43e20bd05e40f4ee13ef30fe441"
          },
          "svg": {
            "path": "figures/total.svg",
            "sha256": "edd80cc0f5fab252b1c465ed6ea7114b2fdac9c22df0e1f4287cfce1ddfe996a"
          },
          "pdf": {
            "path": "figures/total.pdf",
            "sha256": "ef4e89ada6360c87e5fc6825bfec601193c61059994ab50f15d5bd81f945067b"
          }
        }
      }
    },
    "source_result_object_id": "trait_result_fe6255be8a1c"
  },
  "engine": {
    "rscript_executable": {
      "path": "<local>/Rscript.exe",
      "sha256": "d9134a5beec18cd74a55af84d9099993594d4063208f14be050e78ebbf85c759"
    },
    "dtt_runner_script": {
      "path": "<local>/dtt_runner.R",
      "sha256": "45bd9ceb366d00ba3018e546e03f11efcd1af9e35d19af483ff0d8d6a6b495ab"
    },
    "dtt_plot_script": {
      "path": "<local>/dtt_plot.R",
      "sha256": "4c0216dc7273ccb3520d408c66a9cac7079789715d556f51b6beccd539034c16"
    }
  },
  "outputs": [
    {
      "id": "dtt_result_767787c40c55",
      "type": "dtt_result",
      "path": "runs/run_20261109_235755_6635d579/dtt_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "dtt.json"
}
```
