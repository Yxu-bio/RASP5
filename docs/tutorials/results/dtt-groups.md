# dtt-groups

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/dtt-groups.png)

## DTT time slices

共51行，[完整CSV](dtt-groups--dtt-time-slices.csv)。

| Age | Total mean | Total lower | Total upper | Within mean | Between mean | Within fraction | Between fraction | Contributing trees | Replicates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 73.00302 | 0 | 0 | 0 | 0 | 0 | NA | NA | 1 | 100 |
| 71.54296 | 0.0001181284 | 0 | 0.0011379957 | 0.0001181284 | 0 | 1 | 0 | 1 | 100 |
| 70.082899 | 0.00022321485 | 0 | 0.0011379957 | 0.00022321485 | 0 | 1 | 0 | 1 | 100 |
| 68.622839 | 0.00060724436 | 0 | 0.00075866382 | 0.00060724436 | 0 | 1 | 0 | 1 | 100 |
| 67.162778 | 0.0079487467 | 0 | 0.077793241 | 0.0079487467 | 0 | 1 | 0 | 1 | 100 |
| 65.702718 | 0.017435749 | 0 | 0.12556289 | 0.017435749 | 0 | 1 | 0 | 1 | 100 |
| 64.242658 | 0.023258432 | 0 | 0.12823629 | 0.023258432 | 0 | 1 | 0 | 1 | 100 |
| 62.782597 | 0.027044024 | 0 | 0.12823629 | 0.027044024 | 0 | 1 | 0 | 1 | 100 |
| 61.322537 | 0.018537116 | 0 | 0.091814475 | 0.018537116 | 0 | 1 | 0 | 1 | 100 |
| 59.862476 | 0.025388911 | 0 | 0.15673077 | 0.025388911 | 0 | 1 | 0 | 1 | 100 |


Time-slicing with replacement bootstrap; saved phytools fastAnc + 95% CI point estimates. Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. Means use pooled tree/rarefaction replicates. Gradual split: the nearer endpoint has higher sampling probability.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "dtt-groups",
  "method": "DTT",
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
    "partition": true,
    "groups": [
      {
        "name": "Node 55",
        "taxa": [
          "Colobus_guereza",
          "Macaca_fascicularis",
          "Macaca_mulatta",
          "Macaca_sylvanus",
          "Macaca_thibetana",
          "Nasalis_larvatus",
          "Papio_hamadryas",
          "Piliocolobus_badius",
          "Presbytis_melalophos",
          "Pygathrix_nemaeus",
          "Rhinopithecus_roxellana",
          "Semnopithecus_entellus",
          "Theropithecus_gelada",
          "Trachypithecus_obscurus"
        ]
      }
    ],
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
    "partition": true,
    "groups": [
      {
        "name": "Node 55",
        "taxa": [
          "Colobus_guereza",
          "Macaca_fascicularis",
          "Macaca_mulatta",
          "Macaca_sylvanus",
          "Macaca_thibetana",
          "Nasalis_larvatus",
          "Papio_hamadryas",
          "Piliocolobus_badius",
          "Presbytis_melalophos",
          "Pygathrix_nemaeus",
          "Rhinopithecus_roxellana",
          "Semnopithecus_entellus",
          "Theropithecus_gelada",
          "Trachypithecus_obscurus"
        ]
      }
    ],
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
        },
        {
          "name": "Node 55",
          "taxa": [
            "Colobus_guereza",
            "Macaca_fascicularis",
            "Macaca_mulatta",
            "Macaca_sylvanus",
            "Macaca_thibetana",
            "Nasalis_larvatus",
            "Papio_hamadryas",
            "Piliocolobus_badius",
            "Presbytis_melalophos",
            "Pygathrix_nemaeus",
            "Rhinopithecus_roxellana",
            "Semnopithecus_entellus",
            "Theropithecus_gelada",
            "Trachypithecus_obscurus"
          ]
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
        "sha256": "fb6737ad697e017a117da080c7137d24f38c498f126414d0287c2fb9bcfaa04b",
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
        "manifest_sha256": "757bf4a8ff267a40873dcaadc562eb0537c2cccb1c66c7a51939a7467f4bc889"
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
            "sha256": "dea96ec6c9ba9b0017586234c45ba200476c560b3fb5f1e74933711ad9b21afb"
          },
          "svg": {
            "path": "figures/total.svg",
            "sha256": "b69a7919a47b533c0c9401c5e233b8ccd296bc2830d416c8b106dcd82f52cca8"
          },
          "pdf": {
            "path": "figures/total.pdf",
            "sha256": "b75e446dbd91d1ad4b095bc6a8409a33866597f4ae3a99134d0cef2d04a7b320"
          }
        },
        "partition": {
          "png": {
            "path": "figures/partition.png",
            "sha256": "1b94f6a55ffa323c305c1f4cdf447e393c058f9272ab8c98b2eb26509d607edf"
          },
          "svg": {
            "path": "figures/partition.svg",
            "sha256": "ca83feef17834e9be09d70e15c1463f997581d365e59dad2088e9a53cf0a0b94"
          },
          "pdf": {
            "path": "figures/partition.pdf",
            "sha256": "8fb19b9ec7c9301309fd8f73192768b17bf785c4df007785984fbd4f5262999b"
          }
        },
        "fractions": {
          "png": {
            "path": "figures/fractions.png",
            "sha256": "4d91c7a2fbe1dab998fa97eb88e47fe447f3d7d478c6184acce67ee62ad42ac5"
          },
          "svg": {
            "path": "figures/fractions.svg",
            "sha256": "f112677f9c7fe3e31ea33f8a4b48ea6e9e3722d78c648b38146c7191958a2af9"
          },
          "pdf": {
            "path": "figures/fractions.pdf",
            "sha256": "81051412cfb1d6d7fe86ae7c4d044446729a36280028ad0323651b7f5b127b4e"
          }
        },
        "groups": {
          "png": {
            "path": "figures/groups.png",
            "sha256": "009ea26cc34aaf25f6435ffb3d8c4219216080950fe7203d78c26228e88d7685"
          },
          "svg": {
            "path": "figures/groups.svg",
            "sha256": "31be18a198cf72a1563b7b28fa3896fda45db486855762924983571f28314b7e"
          },
          "pdf": {
            "path": "figures/groups.pdf",
            "sha256": "ecc823aac7d24a04192cd70698cdae96c2ff157848c8c10c18cbb700001f2e7a"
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
  "evidence_report_sha256": "953ab499278027f2cdd1e8c999c6253d1e911ef0130d0aac630765f3d59637a2",
  "input_case": "dtt01",
  "diagnostic_warnings": [],
  "tables": "dtt-groups.json"
}
```
