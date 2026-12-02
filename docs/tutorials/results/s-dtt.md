# s-dtt

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-dtt.png)

## DTT time slices

共50行，[完整CSV](s-dtt--dtt-time-slices.csv)。

| Age | Total mean | Total lower | Total upper | Contributing trees | Replicates |
| --- | --- | --- | --- | --- | --- |
| 49 | 9.7921034e-05 | 0 | 0.0012639988 | 5 | 500 |
| 48 | 0.0001796602 | 0 | 0.0013278038 | 5 | 500 |
| 47 | 0.00051784569 | 0 | 0.0023668742 | 5 | 500 |
| 46 | 0.0013539685 | 0 | 0.0087007505 | 5 | 500 |
| 45 | 0.0028928013 | 4.7236158e-08 | 0.023072267 | 5 | 500 |
| 44 | 0.005629055 | 5.1165001e-05 | 0.048319081 | 5 | 900 |
| 43 | 0.0081247009 | 0.00031467741 | 0.058515482 | 5 | 1100 |
| 42 | 0.009561275 | 0.00030005962 | 0.05861946 | 5 | 1500 |
| 41 | 0.01263809 | 0.00039453007 | 0.065419905 | 5 | 1800 |
| 40 | 0.015780056 | 0.00037528113 | 0.070341133 | 5 | 2100 |


Time-slicing with replacement bootstrap; fastAnc point estimates. Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. Means use pooled tree/rarefaction replicates. Gradual split: the nearer endpoint has higher sampling probability.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-dtt",
  "method": "S-DTT",
  "run_id": "run_20261109_235848_9fa0a353",
  "seconds": 58.55,
  "requested": {
    "trait_column": "Log_SVL",
    "transform": "none",
    "split_method": "gradual_corrected",
    "time_unit": "tree units",
    "youngest_tip_age": 0.0,
    "time_step": 1,
    "oldest_slice": 49,
    "youngest_slice": 0.0,
    "bootstrap_count": 100,
    "seed": 29,
    "threads": 4,
    "dated_tree_confirmed": true,
    "scope_taxa": [],
    "scope_name": "Whole tree",
    "partition": true,
    "groups": [],
    "input_profile": {
      "mode": "trait",
      "preferred_column": "Log_SVL",
      "source_columns": [
        "Log_SVL"
      ]
    },
    "tree_set_profile": {
      "pre_burnin": 0,
      "post_burnin": 0,
      "random_sampling": true,
      "requested_sample_size": 5,
      "selected_tree_count": 5,
      "selected_source_indices": [
        99,
        30,
        15,
        18,
        24
      ]
    }
  },
  "effective": {
    "trait_column": "Log_SVL",
    "transform": "none",
    "split_method": "gradual_corrected",
    "time_unit": "tree units",
    "youngest_tip_age": 0.0,
    "time_step": 1,
    "oldest_slice": 49,
    "youngest_slice": 0.0,
    "bootstrap_count": 100,
    "seed": 29,
    "threads": 4,
    "dated_tree_confirmed": true,
    "scope_taxa": [],
    "scope_name": "Whole tree",
    "partition": true,
    "groups": [],
    "result_kind": "dtt",
    "method": "S-DTT",
    "input_tree_count": 5,
    "scientific_method": {
      "estimator": "phytools::fastAnc (Brownian ML point estimates)",
      "bootstrap": "branches with replacement; rarefaction n down to 5, or n when n < 5",
      "split_weights": "endpoint_proximity",
      "node_boundary": "inclusive; 8-epsilon scaled roundoff tolerance",
      "summary": "pooled replicate mean; percentile interval",
      "note": "Time-slicing with replacement bootstrap; fastAnc point estimates. Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. Means use pooled tree/rarefaction replicates. Gradual split: the nearer endpoint has higher sampling probability.",
      "paper_doi": "10.1126/sciadv.aeb0801",
      "groups": [
        {
          "name": "Remaining lineages",
          "taxa": []
        }
      ],
      "threads": 4,
      "versions": [
        [
          "R version 4.5.3 (2026-03-11 ucrt)",
          "2.5.2"
        ]
      ],
      "observed_points": {
        "format": "rasp5_dtt_observed_points_v1",
        "path": "observed_points.tsv",
        "sha256": "504bc33b3ae61c15cd42653be578a97533b4b8b0a417eee09a574a3312b4e93a",
        "rows": 36,
        "age_basis": "reference_tree_tip_age",
        "reference_tree": "observation_reference.nwk",
        "reference_tree_sha256": "aa72aac1cec63a8f3b3fb97714e1e283ff4aa15edfa856e4e61ba55618f5969f"
      },
      "figure_format": "rasp5_dtt_figures_v4",
      "point_plot": {
        "observed_tip": 180,
        "fastAnc_node": 175,
        "reconstruction_node": 0,
        "nonpositive": 0,
        "in_window": 350,
        "sample_rows": 9984,
        "sample_occurrences": 6631100,
        "sampled_nonpositive": 0,
        "left_axis": "log10 of original trait",
        "right_axis": "variance of original trait",
        "note": "Left axis: one observed trait per taxon at its reference time-tree tip age. No ancestral node or bootstrap sample points, interpolation or jitter. S-DTT uses the same reference observations once; all selected trees still contribute to variance. Right axis: variance of original trait. Scatter follows the paper's observation layer, not its unavailable final plotting code.",
        "observations": 36,
        "observations_in_window": 36,
        "omitted_observations": 0,
        "plotted_observations": 36,
        "kind": "observed_taxa",
        "age_basis": "reference_tree_tip_age"
      },
      "figures": {
        "total": {
          "png": {
            "path": "figures/total.png",
            "sha256": "d8902a38af7fa74a440c16e9b1596d42b80cb496ddcbfcb6ec07b05216b794af"
          },
          "svg": {
            "path": "figures/total.svg",
            "sha256": "ab5547444e03cff112cd561247b937bedc1ce58c87db3a2ea3ea32353601c9b1"
          },
          "pdf": {
            "path": "figures/total.pdf",
            "sha256": "6fd1e795eb278ed72b58460a4a979bc8a33ab319feb9945818e12095c55cdaff"
          }
        }
      }
    }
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
      "id": "dtt_result_6aeddc734124",
      "type": "dtt_result",
      "path": "runs/run_20261109_235848_9fa0a353/dtt_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "8acb98268312a74c8c00c05e1dd93b3a2660eac48da62ca9256d5287c745e4be",
  "input_case": "continuous03",
  "diagnostic_warnings": [],
  "tables": "s-dtt.json"
}
```
