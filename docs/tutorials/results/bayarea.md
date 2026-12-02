# bayarea

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/bayarea.png)

## Node ranges

共18行，[完整CSV](bayarea--node-ranges.csv)。

| Node | Top range(s) | Probability (%) |
| --- | --- | --- |
| 20 | C | 98.470662 |
| 21 | B | 72.347066 |
| 22 | C | 81.242197 |
| 23 | C | 84.456929 |
| 24 | C | 83.426966 |
| 25 | C | 37.578027 |
| 26 | A | 97.971286 |
| 27 | A | 60.892634 |
| 28 | A | 51.154806 |
| 29 | A | 74.656679 |




## All range probabilities

共89行，[完整CSV](bayarea--all-range-probabilities.csv)。

| Node | Range | Probability (%) |
| --- | --- | --- |
| 20 | C | 98.470662 |
| 20 | BC | 1.5293383 |
| 21 | B | 72.347066 |
| 21 | BC | 27.434457 |
| 21 | C | 0.2184769 |
| 22 | C | 81.242197 |
| 22 | BC | 18.695381 |
| 22 | B | 0.062421973 |
| 23 | C | 84.456929 |
| 23 | BC | 15.543071 |




## Distance effect

共1行，[完整CSV](bayarea--distance-effect.csv)。

| Alternative | Null | BF distance / no distance | ln BF | Status |
| --- | --- | --- | --- | --- |
| Distance penalty (beta > 0) | No distance effect (beta = 0) | 1.1479507 | 0.13797833 | provisional |


BF distance / no distance; values above 1 favor the distance model. Chain 1 has fewer than 20 approximate effective kernel contributions near zero. Chain 2 has fewer than 20 approximate effective kernel contributions near zero. Chain 3 has fewer than 20 approximate effective kernel contributions near zero. Chain 4 has fewer than 20 approximate effective kernel contributions near zero. Individual-chain BF estimates differ by more than 2-fold. lnL: low ESS, constant samples or within-chain drift; inspect traces and extend sampling. lnL: independent-chain convergence is not established (split-Rhat). gain: low ESS, constant samples or within-chain drift; inspect traces and extend sampling. gain: independent-chain convergence is not established (split-Rhat). loss: low ESS, constant samples or within-chain drift; inspect traces and extend sampling. loss: independent-chain convergence is not established (split-Rhat). distP: low ESS, constant samples or within-chain drift; inspect traces and extend sampling. distP: independent-chain convergence is not established (split-Rhat).

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "bayarea",
  "method": "BayArea-DISTANCE_NORM",
  "run_id": "run_20261110_005410_1032f0c8",
  "seconds": 5.56,
  "requested": {
    "area_names": [
      "A",
      "B",
      "C",
      "D"
    ],
    "coordinates": {
      "A": [
        22.0,
        159.5
      ],
      "B": [
        21.5,
        158.0
      ],
      "C": [
        20.8,
        156.5
      ],
      "D": [
        19.5,
        155.5
      ]
    },
    "chain_length": 100000,
    "sample_frequency": 100,
    "burnin": 20000,
    "model_type": "DISTANCE_NORM",
    "guess_initial_rates": true,
    "use_auxiliary_sampling": false,
    "geo_distance_power_positive": true,
    "geo_distance_truncate": false,
    "seed": 29,
    "independent_chains": 4,
    "parallel_chains": 4,
    "gain_prior": 0.1,
    "loss_prior": 0.1,
    "distance_power_prior": 0.1,
    "area_proposal_tuner": 0.1,
    "rate_proposal_tuner": 0.5,
    "distance_proposal_tuner": 0.5,
    "other_options": "",
    "save_original_results": false,
    "save_original_results_path": "",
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
    "model_name": "BayArea",
    "bayarea_model_type": "DISTANCE_NORM",
    "chain_length": 100000,
    "sample_frequency": 100,
    "burnin": 20000,
    "sampled_lnL_count": 3204,
    "last_lnL": -90.6763,
    "seed": 29,
    "bayarea_chain_count": 4,
    "bayarea_chain_seeds": [
      29,
      1000032,
      2000035,
      3000038
    ],
    "bayarea_split_rhat": {
      "lnL": 1.0641425321329367,
      "gain": 1.1371871154881459,
      "loss": 1.1644191406651239,
      "distP": 1.077616173996929
    },
    "bayarea_trace_diagnostics_by_chain": [
      {
        "lnL": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": -128.786,
          "maximum": -35.8006,
          "mean": -72.92562746566794,
          "standard_deviation": 15.927997174926597,
          "first_half_mean": -72.97833025000001,
          "second_half_mean": -72.87305610972564,
          "relative_half_shift": 0.0014446236495950248,
          "standardized_half_shift": 0.006609377131237469,
          "ess_approx": 56.362367390894725
        },
        "gain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0376199,
          "maximum": 0.32256,
          "mean": 0.12504801598002505,
          "standard_deviation": 0.04547354084823661,
          "first_half_mean": 0.13010197900000017,
          "second_half_mean": 0.12000665635910228,
          "relative_half_shift": 0.084123022398767,
          "standardized_half_shift": 0.2220043227904777,
          "ess_approx": 52.74256146416653
        },
        "loss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.294566,
          "maximum": 2.6142,
          "mean": 1.0566580511860177,
          "standard_deviation": 0.41789685005554184,
          "first_half_mean": 1.0019971875,
          "second_half_mean": 1.1111826034912724,
          "relative_half_shift": 0.0982605519994806,
          "standardized_half_shift": 0.261273603705701,
          "ess_approx": 45.659476514454376
        },
        "gain-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0376199,
          "maximum": 0.32256,
          "mean": 0.12504801598002505,
          "standard_deviation": 0.04547354084823661,
          "first_half_mean": 0.13010197900000017,
          "second_half_mean": 0.12000665635910228,
          "relative_half_shift": 0.084123022398767,
          "standardized_half_shift": 0.2220043227904777,
          "ess_approx": 52.74256146416653
        },
        "loss-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.294566,
          "maximum": 2.6142,
          "mean": 1.0566580511860177,
          "standard_deviation": 0.41789685005554184,
          "first_half_mean": 1.0019971875,
          "second_half_mean": 1.1111826034912724,
          "relative_half_shift": 0.0982605519994806,
          "standardized_half_shift": 0.261273603705701,
          "ess_approx": 45.659476514454376
        },
        "distP": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.00118647,
          "maximum": 2.13087,
          "mean": 0.1897012592634205,
          "standard_deviation": 0.29963201976563625,
          "first_half_mean": 0.26740474727500013,
          "second_half_mean": 0.11219154553615977,
          "relative_half_shift": 1.3834661158920796,
          "standardized_half_shift": 0.5180127339536134,
          "ess_approx": 13.698455637365928
        },
        "numGain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 7.0,
          "maximum": 45.0,
          "mean": 17.96629213483146,
          "standard_deviation": 5.956518476387909,
          "first_half_mean": 17.985,
          "second_half_mean": 17.947630922693268,
          "relative_half_shift": 0.0020821175489786573,
          "standardized_half_shift": 0.006273644152178077,
          "ess_approx": 45.11308029541133
        },
        "numLoss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 7.0,
          "maximum": 47.0,
          "mean": 19.37952559300874,
          "standard_deviation": 6.250462404867074,
          "first_half_mean": 19.2375,
          "second_half_mean": 19.521197007481298,
          "relative_half_shift": 0.014532766990291296,
          "standardized_half_shift": 0.04538816316379887,
          "ess_approx": 44.80587939629154
        }
      },
      {
        "lnL": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": -135.135,
          "maximum": -35.8679,
          "mean": -70.94098039950067,
          "standard_deviation": 17.313728763376712,
          "first_half_mean": -74.08587025000001,
          "second_half_mean": -67.80393316708229,
          "relative_half_shift": 0.09264856461110872,
          "standardized_half_shift": 0.36282981954792676,
          "ess_approx": 39.733987796322346
        },
        "gain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0337999,
          "maximum": 0.324468,
          "mean": 0.1194254599250938,
          "standard_deviation": 0.05051407454145457,
          "first_half_mean": 0.1268230195,
          "second_half_mean": 0.11204634812967579,
          "relative_half_shift": 0.13187999088754385,
          "standardized_half_shift": 0.29252582581113457,
          "ess_approx": 37.204401370894864
        },
        "loss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.320704,
          "maximum": 2.7602,
          "mean": 1.0758481136079896,
          "standard_deviation": 0.40751990401564553,
          "first_half_mean": 1.091925975,
          "second_half_mean": 1.0598103466334172,
          "relative_half_shift": 0.03030318440332373,
          "standardized_half_shift": 0.0788075086642882,
          "ess_approx": 44.851916965872675
        },
        "gain-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0337999,
          "maximum": 0.324468,
          "mean": 0.1194254599250938,
          "standard_deviation": 0.05051407454145457,
          "first_half_mean": 0.1268230195,
          "second_half_mean": 0.11204634812967579,
          "relative_half_shift": 0.13187999088754385,
          "standardized_half_shift": 0.29252582581113457,
          "ess_approx": 37.204401370894864
        },
        "loss-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.320704,
          "maximum": 2.7602,
          "mean": 1.0758481136079896,
          "standard_deviation": 0.40751990401564553,
          "first_half_mean": 1.091925975,
          "second_half_mean": 1.0598103466334172,
          "relative_half_shift": 0.03030318440332373,
          "standardized_half_shift": 0.0788075086642882,
          "ess_approx": 44.851916965872675
        },
        "distP": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.00639946,
          "maximum": 1.96596,
          "mean": 0.27358378936329586,
          "standard_deviation": 0.30930721657566856,
          "first_half_mean": 0.20607502394999996,
          "second_half_mean": 0.34092420374064836,
          "relative_half_shift": 0.3955400593770466,
          "standardized_half_shift": 0.4359716571878272,
          "ess_approx": 11.83927712680004
        },
        "numGain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 7.0,
          "maximum": 44.0,
          "mean": 17.249687890137327,
          "standard_deviation": 6.132705604173879,
          "first_half_mean": 18.2825,
          "second_half_mean": 16.219451371571072,
          "relative_half_shift": 0.1271959563345633,
          "standardized_half_shift": 0.3364010538879984,
          "ess_approx": 45.47136779056297
        },
        "numLoss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 8.0,
          "maximum": 47.0,
          "mean": 18.715355805243444,
          "standard_deviation": 6.324071189075463,
          "first_half_mean": 19.7625,
          "second_half_mean": 17.67082294264339,
          "relative_half_shift": 0.11836896697713806,
          "standardized_half_shift": 0.33074849963262326,
          "ess_approx": 50.85234294622015
        }
      },
      {
        "lnL": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": -132.292,
          "maximum": -37.014,
          "mean": -66.7520997503122,
          "standard_deviation": 15.89269182579134,
          "first_half_mean": -75.20315100000005,
          "second_half_mean": -58.3221234413965,
          "relative_half_shift": 0.2894446663205948,
          "standardized_half_shift": 1.0621880637745895,
          "ess_approx": 7.415477633945065
        },
        "gain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0147906,
          "maximum": 0.373036,
          "mean": 0.0915099982521848,
          "standard_deviation": 0.05642079875255352,
          "first_half_mean": 0.12859820575000003,
          "second_half_mean": 0.05451428004987521,
          "relative_half_shift": 1.3589820067759364,
          "standardized_half_shift": 1.3130605616740207,
          "ess_approx": 4.9682857096129975
        },
        "loss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.222008,
          "maximum": 2.37799,
          "mean": 0.7274499550561809,
          "standard_deviation": 0.3644302246618794,
          "first_half_mean": 0.9926035199999999,
          "second_half_mean": 0.46295762094763054,
          "relative_half_shift": 1.144048342844501,
          "standardized_half_shift": 1.4533533807295431,
          "ess_approx": 4.7717532441076855
        },
        "gain-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0147906,
          "maximum": 0.373036,
          "mean": 0.0915099982521848,
          "standard_deviation": 0.05642079875255352,
          "first_half_mean": 0.12859820575000003,
          "second_half_mean": 0.05451428004987521,
          "relative_half_shift": 1.3589820067759364,
          "standardized_half_shift": 1.3130605616740207,
          "ess_approx": 4.9682857096129975
        },
        "loss-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.222008,
          "maximum": 2.37799,
          "mean": 0.7274499550561809,
          "standard_deviation": 0.3644302246618794,
          "first_half_mean": 0.9926035199999999,
          "second_half_mean": 0.46295762094763054,
          "relative_half_shift": 1.144048342844501,
          "standardized_half_shift": 1.4533533807295431,
          "ess_approx": 4.7717532441076855
        },
        "distP": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0186064,
          "maximum": 2.67849,
          "mean": 0.25827173445692886,
          "standard_deviation": 0.34550893067035104,
          "first_half_mean": 0.23685831625000017,
          "second_half_mean": 0.27963175261845374,
          "relative_half_shift": 0.15296344555983313,
          "standardized_half_shift": 0.12379835243466852,
          "ess_approx": 39.91022362436829
        },
        "numGain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 3.0,
          "maximum": 41.0,
          "mean": 12.534332084893883,
          "standard_deviation": 7.665776694802821,
          "first_half_mean": 18.3475,
          "second_half_mean": 6.7356608478802995,
          "relative_half_shift": 1.7239346538319138,
          "standardized_half_shift": 1.514763554225653,
          "ess_approx": 3.992474232762428
        },
        "numLoss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 9.0,
          "maximum": 46.0,
          "mean": 19.611735330836453,
          "standard_deviation": 5.133011991985117,
          "first_half_mean": 20.805,
          "second_half_mean": 18.4214463840399,
          "relative_half_shift": 0.12939014484905917,
          "standardized_half_shift": 0.46435769479632477,
          "ess_approx": 45.32509120727622
        }
      },
      {
        "lnL": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": -128.647,
          "maximum": -35.7984,
          "mean": -74.4037243445693,
          "standard_deviation": 18.48962681659622,
          "first_half_mean": -71.34012650000007,
          "second_half_mean": -77.45968229426434,
          "relative_half_shift": 0.0790031099148648,
          "standardized_half_shift": 0.33097238007915775,
          "ess_approx": 20.28964793279009
        },
        "gain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0289573,
          "maximum": 0.348987,
          "mean": 0.13159962409488155,
          "standard_deviation": 0.05932767454866117,
          "first_half_mean": 0.12069777475000011,
          "second_half_mean": 0.1424742867830425,
          "relative_half_shift": 0.15284520824591527,
          "standardized_half_shift": 0.3670548727673637,
          "ess_approx": 16.464633629917202
        },
        "loss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.307116,
          "maximum": 2.17179,
          "mean": 1.0597190162297132,
          "standard_deviation": 0.331939117440188,
          "first_half_mean": 1.0467723825,
          "second_half_mean": 1.0726333640897752,
          "relative_half_shift": 0.024109805321709882,
          "standardized_half_shift": 0.07790880987214505,
          "ess_approx": 44.381920566760655
        },
        "gain-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.0289573,
          "maximum": 0.348987,
          "mean": 0.13159962409488155,
          "standard_deviation": 0.05932767454866117,
          "first_half_mean": 0.12069777475000011,
          "second_half_mean": 0.1424742867830425,
          "relative_half_shift": 0.15284520824591527,
          "standardized_half_shift": 0.3670548727673637,
          "ess_approx": 16.464633629917202
        },
        "loss-p": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.307116,
          "maximum": 2.17179,
          "mean": 1.0597190162297132,
          "standard_deviation": 0.331939117440188,
          "first_half_mean": 1.0467723825,
          "second_half_mean": 1.0726333640897752,
          "relative_half_shift": 0.024109805321709882,
          "standardized_half_shift": 0.07790880987214505,
          "ess_approx": 44.381920566760655
        },
        "distP": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 0.000926803,
          "maximum": 2.81504,
          "mean": 0.3586491615842693,
          "standard_deviation": 0.5579946314606038,
          "first_half_mean": 0.1269725150725,
          "second_half_mean": 0.5897480608478798,
          "relative_half_shift": 0.784700411070531,
          "standardized_half_shift": 0.8293548354829526,
          "ess_approx": 7.032449801284284
        },
        "numGain": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 7.0,
          "maximum": 42.0,
          "mean": 18.81398252184769,
          "standard_deviation": 6.952093515243754,
          "first_half_mean": 17.405,
          "second_half_mean": 20.219451371571072,
          "relative_half_shift": 0.13919523926985686,
          "standardized_half_shift": 0.4048350853451359,
          "ess_approx": 17.929333135965212
        },
        "numLoss": {
          "sample_count": 801,
          "ess_diagnostic_sample_count": 801,
          "minimum": 8.0,
          "maximum": 42.0,
          "mean": 20.284644194756556,
          "standard_deviation": 7.2468183642543655,
          "first_half_mean": 18.9775,
          "second_half_mean": 21.58852867830424,
          "relative_half_shift": 0.12094518886450276,
          "standardized_half_shift": 0.36030000298936604,
          "ess_approx": 18.2993192844337
        }
      }
    ],
    "bayarea_last_gain": 0.17983,
    "bayarea_last_loss": 1.06161,
    "bayarea_last_num_gain": 23.0,
    "bayarea_last_num_loss": 25.0,
    "bayarea_max_num_gain": 45.0,
    "bayarea_max_num_loss": 47.0,
    "result_node_count": 18
  },
  "engine": {
    "path": "<local>/bayarea.exe",
    "sha256": "4d786a145bbea1473258dae40f719cdc530e73511fc383e658a900cc8c784b32"
  },
  "outputs": [
    {
      "id": "reconstruction_result_828222ff26e2",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_005410_1032f0c8/bayarea_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "4908fc8e325ffd2fcb958c7d28b8875106104b2358e836235d7370b40cde4e57",
  "input_case": "bayarea04",
  "diagnostic_warnings": [
    "The BayArea run completed, but the independent chains did not converge (split-Rhat above 1.05: lnL=1.064, gain=1.137, loss=1.164, distP=1.078).\n\nThe reconstruction will remain available for diagnosis, but it should not be used as a final inference. Increase chain length and inspect every parameter trace."
  ],
  "tables": "bayarea.json"
}
```
