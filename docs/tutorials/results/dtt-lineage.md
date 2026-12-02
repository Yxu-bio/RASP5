# dtt-lineage

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

## DTT time slices

共15行，[完整CSV](dtt-lineage--dtt-time-slices.csv)。

| Age | Total mean | Total lower | Total upper | Contributing trees | Replicates |
| --- | --- | --- | --- | --- | --- |
| 21.410376 | 0 | 0 | 0 | 1 | 100 |
| 19.950316 | 0.00029240875 | 0 | 0.0019325055 | 1 | 100 |
| 18.490255 | 0.00066229005 | 0 | 0.0028743034 | 1 | 100 |
| 17.030195 | 0.00080291809 | 0 | 0.0028743034 | 1 | 100 |
| 15.570134 | 0.0013300587 | 0 | 0.0028743034 | 1 | 100 |
| 14.110074 | 0.0013340138 | 1.2557795e-05 | 0.0033648709 | 1 | 100 |
| 12.650014 | 0.0014810028 | 2.6815903e-05 | 0.0042558249 | 1 | 200 |
| 11.189953 | 0.0024777502 | 0.00025708701 | 0.0070127891 | 1 | 400 |
| 9.7298928 | 0.0036953684 | 0.00031149715 | 0.01004269 | 1 | 500 |
| 8.2698324 | 0.004389359 | 0.0002314274 | 0.011400916 | 1 | 700 |


Time-slicing with replacement bootstrap; saved phytools fastAnc + 95% CI point estimates. Bands are 2.5-97.5% resampling percentiles, not full ancestral-state uncertainty. Means use pooled tree/rarefaction replicates. Gradual split: the nearer endpoint has higher sampling probability.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "dtt-lineage",
  "method": "DTT",
  "requested": {
    "trait_column": "Brain size species mean",
    "transform": "log10",
    "split_method": "gradual_corrected",
    "time_unit": "tree units",
    "youngest_tip_age": 0.0,
    "time_step": 1.4600604,
    "oldest_slice": 21.410376,
    "youngest_slice": 0.0,
    "bootstrap_count": 100,
    "seed": 1,
    "threads": 2,
    "dated_tree_confirmed": true,
    "scope_taxa": [
      "Theropithecus_gelada",
      "Papio_hamadryas",
      "Macaca_fascicularis",
      "Macaca_mulatta",
      "Macaca_thibetana",
      "Macaca_sylvanus",
      "Colobus_guereza",
      "Piliocolobus_badius",
      "Nasalis_larvatus",
      "Pygathrix_nemaeus",
      "Rhinopithecus_roxellana",
      "Semnopithecus_entellus",
      "Trachypithecus_obscurus",
      "Presbytis_melalophos"
    ],
    "scope_name": "Node 55 | 14 taxa | Theropithecus_gelada, Papio_hamadryas, Macaca_fascicularis",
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
    "oldest_slice": 21.410376,
    "youngest_slice": 0.0,
    "bootstrap_count": 100,
    "seed": 1,
    "threads": 2,
    "dated_tree_confirmed": true,
    "scope_taxa": [
      "Theropithecus_gelada",
      "Papio_hamadryas",
      "Macaca_fascicularis",
      "Macaca_mulatta",
      "Macaca_thibetana",
      "Macaca_sylvanus",
      "Colobus_guereza",
      "Piliocolobus_badius",
      "Nasalis_larvatus",
      "Pygathrix_nemaeus",
      "Rhinopithecus_roxellana",
      "Semnopithecus_entellus",
      "Trachypithecus_obscurus",
      "Presbytis_melalophos"
    ],
    "scope_name": "Node 55 | 14 taxa | Theropithecus_gelada, Papio_hamadryas, Macaca_fascicularis",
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
        "sha256": "4b67d0af1b6b008fd327f50301ed6b43fc5560ba01f428b5b126f99f97d6ad1f",
        "rows": 14,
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
          1.797341751909514,
          2.160863302178667
        ],
        "manifest": "figures/plot_manifest.json",
        "manifest_sha256": "0e26c76ad356385a1b42b82d354127176d32f14b3025014951e1e95166cb56c1"
      },
      "figure_format": "rasp5_dtt_figures_v4",
      "point_plot": {
        "observed_tip": 14,
        "fastAnc_node": 0,
        "reconstruction_node": 13,
        "nonpositive": 0,
        "in_window": 27,
        "sample_rows": 224,
        "sample_occurrences": 56300,
        "sampled_nonpositive": 0,
        "left_axis": "log10 of original trait",
        "right_axis": "variance of log10 trait",
        "note": "Left axis: one observed trait per taxon at its reference time-tree tip age. No ancestral node or bootstrap sample points, interpolation or jitter. S-DTT uses the same reference observations once; all selected trees still contribute to variance. Right axis: variance of log10 trait. Scatter follows the paper's observation layer, not its unavailable final plotting code.",
        "observations": 14,
        "observations_in_window": 14,
        "omitted_observations": 0,
        "plotted_observations": 14,
        "kind": "observed_taxa",
        "age_basis": "reference_tree_tip_age"
      },
      "figures": {
        "total": {
          "png": {
            "path": "figures/total.png",
            "sha256": "9fc45a95e058722f8a90ce6a4e5bc370f0788e1be088bbffbff2998b82eea470"
          },
          "svg": {
            "path": "figures/total.svg",
            "sha256": "dbea7e5d61be70f552635eb6c8e3a021ad385106b830d5f44db71edfd8bd9c3c"
          },
          "pdf": {
            "path": "figures/total.pdf",
            "sha256": "48eef7a126d70665e9d9c5a6cd383e3cf697d8deba10433ef2254a3a99ebb033"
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
  "tables": "dtt-lineage.json"
}
```
