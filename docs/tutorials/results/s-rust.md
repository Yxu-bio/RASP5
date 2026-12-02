# s-rust

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/s-rust.png)

## Node ranges

共18行，[完整CSV](s-rust--node-ranges.csv)。

| Node | Top range(s) | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 99.217435 | 4 | 5 |
| 21 | B | 98.648787 | 5 | 5 |
| 22 | B+C | 97.4238 | 4 | 5 |
| 23 | C | 99.484546 | 5 | 5 |
| 24 | B+C | 96.371033 | 4 | 5 |
| 25 | B+C | 74.594214 | 5 | 5 |
| 26 | A | 99.903164 | 5 | 5 |
| 27 | A+B+C | 59.675419 | 5 | 5 |
| 28 | C+D | 91.691636 | 5 | 5 |
| 29 | B+C+D | 67.407158 | 3 | 5 |




## All range probabilities

共270行，[完整CSV](s-rust--all-range-probabilities.csv)。

| Node | Range | Probability (%) | Supporting trees | Total trees |
| --- | --- | --- | --- | --- |
| 20 | C | 99.217435 | 4 | 5 |
| 20 | B+C | 0.63397505 | 4 | 5 |
| 20 | A+C | 0.12142058 | 4 | 5 |
| 20 | C+D | 0.023875633 | 4 | 5 |
| 20 | A+B+C | 0.0014816345 | 4 | 5 |
| 20 | B | 0.0013255449 | 4 | 5 |
| 20 | B+C+D | 0.00030239867 | 4 | 5 |
| 20 | A+C+D | 0.00016000852 | 4 | 5 |
| 20 | A | 1.3884356e-05 | 4 | 5 |
| 20 | A+B | 5.0265349e-06 | 4 | 5 |




## Optimization starts

共5行，[完整CSV](s-rust--optimization-starts.csv)。

| Model / tree | Stage | Start | Selected | Stop reason | Log likelihood | Iterations | Evaluations | Rejected evaluations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tree 1 | Target model | 1 | Yes | converged | -35.022009 | 13 | 27 | 0 |
| Tree 2 | Target model | 1 | Yes | converged | -31.092863 | 13 | 27 | 0 |
| Tree 3 | Target model | 1 | Yes | converged | -33.751215 | 12 | 25 | 0 |
| Tree 4 | Target model | 1 | Yes | converged | -33.073726 | 13 | 27 | 0 |
| Tree 5 | Target model | 1 | Yes | converged | -36.906943 | 12 | 25 | 0 |


One row per start. Auxiliary fits provide initial values; only the selected target start determines the fitted result. Rejected evaluations do not imply a failed start.

## Optimization parameters

共10行，[完整CSV](s-rust--optimization-parameters.csv)。

| Model / tree | Stage | Start | Parameter | Initial | Final | Near boundary |
| --- | --- | --- | --- | --- | --- | --- |
| Tree 1 | Target model | 1 | d | 0.01 | 5 | Yes |
| Tree 1 | Target model | 1 | e | 0.01 | 5 | Yes |
| Tree 2 | Target model | 1 | d | 0.01 | 5 | Yes |
| Tree 2 | Target model | 1 | e | 0.01 | 5 | Yes |
| Tree 3 | Target model | 1 | d | 0.01 | 5 | Yes |
| Tree 3 | Target model | 1 | e | 0.01 | 5 | Yes |
| Tree 4 | Target model | 1 | d | 0.01 | 5 | Yes |
| Tree 4 | Target model | 1 | e | 0.01 | 5 | Yes |
| Tree 5 | Target model | 1 | d | 0.01 | 5 | Yes |
| Tree 5 | Target model | 1 | e | 0.01 | 5 | Yes |


Values are in model units. Near a bound does not imply precise estimation; convergence does not establish a global maximum.

## Tree fits

共5行，[完整CSV](s-rust--tree-fits.csv)。

| Tree | Name | Status | Converged | Log likelihood | Error |
| --- | --- | --- | --- | --- | --- |
| 1 | STATE_375000 | complete | Yes | -35.022009 |  |
| 2 | STATE_57000 | complete | Yes | -31.092863 |  |
| 3 | STATE_741000 | complete | Yes | -33.751215 |  |
| 4 | STATE_554000 | complete | Yes | -33.073726 |  |
| 5 | STATE_929000 | complete | Yes | -36.906943 |  |


Only converged fits contribute. Node means are conditional on the exact clade being present; Supporting trees reports its denominator. Likelihoods across different trees are not pooled into a model comparison.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "s-rust",
  "method": "S-biogeo-rs",
  "run_id": "run_20261110_000613_de8ab94b",
  "seconds": 2.75,
  "requested": {
    "backend": "biogeo-rs",
    "selected_model": "DEC",
    "parallel_trees": 4,
    "max_range_size": 4,
    "include_null_range": false,
    "root_prior": "flat",
    "root_age": "",
    "range_constraints": {},
    "min_branch_length": 0.0,
    "missing_branch_length_fill": "",
    "comparison_criterion": "aic",
    "optimization_initial_step": 0.2,
    "optimization_tolerance": 1e-08,
    "optimization_max_iterations": 200,
    "parameter_tables": {
      "DEC": "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\ne\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\na\tfixed\t0\t0.000000000001\t4.999999999999\tlog\t\nb\tfixed\t1\t0.000000000001\t0.999999999999\tlinear\t\nx\tfixed\t0\t-2.5\t2.5\tlinear\t\nn\tfixed\t0\t-10\t10\tlinear\t\nw\tfixed\t1\t-10\t10\tlinear\t\nu\tfixed\t0\t-10\t10\tlinear\t\nj\tfixed\t0\t0.00001\t2.99999\tlogit\t\nysv\tderived\t\t0.00001\t3\tlogit\t(3)-(j)\nys\tderived\t\t0.00001\t2\tlogit\t((ysv)*(2))/(3)\ny\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(3)\ns\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(3)\nv\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(3)\nmx01\tfixed\t0.0001\t0.0001\t0.9999\tlogit\t\nmx01j\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01y\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01s\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01v\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01r\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmf\tfixed\t0.1\t0.005\t0.995\tlogit\t\ndp\tfixed\t1\t0.005\t0.995\tlogit\t\nfdp\tfixed\t0\t0.005\t0.995\tlogit\t\n",
      "DEC+J": "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\ne\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\na\tfixed\t0\t0.000000000001\t4.999999999999\tlog\t\nb\tfixed\t1\t0.000000000001\t0.999999999999\tlinear\t\nx\tfixed\t0\t-2.5\t2.5\tlinear\t\nn\tfixed\t0\t-10\t10\tlinear\t\nw\tfixed\t1\t-10\t10\tlinear\t\nu\tfixed\t0\t-10\t10\tlinear\t\nj\tfree\t0.0001\t0.00001\t2.99999\tlogit\t\nysv\tderived\t\t0.00001\t3\tlogit\t(3)-(j)\nys\tderived\t\t0.00001\t2\tlogit\t((ysv)*(2))/(3)\ny\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(3)\ns\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(3)\nv\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(3)\nmx01\tfixed\t0.0001\t0.0001\t0.9999\tlogit\t\nmx01j\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01y\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01s\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01v\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01r\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmf\tfixed\t0.1\t0.005\t0.995\tlogit\t\ndp\tfixed\t1\t0.005\t0.995\tlogit\t\nfdp\tfixed\t0\t0.005\t0.995\tlogit\t\n",
      "DIVALIKE": "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\ne\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\na\tfixed\t0\t0.000000000001\t4.999999999999\tlog\t\nb\tfixed\t1\t0.000000000001\t0.999999999999\tlinear\t\nx\tfixed\t0\t-2.5\t2.5\tlinear\t\nn\tfixed\t0\t-10\t10\tlinear\t\nw\tfixed\t1\t-10\t10\tlinear\t\nu\tfixed\t0\t-10\t10\tlinear\t\nj\tfixed\t0\t0.00001\t2.99999\tlogit\t\nysv\tderived\t\t0.00001\t2\tlogit\t(2)-(j)\nys\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(2)\ny\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(2)\ns\tfixed\t0\t0.00001\t1\tlogit\t\nv\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(2)\nmx01\tfixed\t0.0001\t0.0001\t0.9999\tlogit\t\nmx01j\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01y\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01s\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01v\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmx01r\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmf\tfixed\t0.1\t0.005\t0.995\tlogit\t\ndp\tfixed\t1\t0.005\t0.995\tlogit\t\nfdp\tfixed\t0\t0.005\t0.995\tlogit\t\n",
      "DIVALIKE+J": "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\ne\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\na\tfixed\t0\t0.000000000001\t4.999999999999\tlog\t\nb\tfixed\t1\t0.000000000001\t0.999999999999\tlinear\t\nx\tfixed\t0\t-2.5\t2.5\tlinear\t\nn\tfixed\t0\t-10\t10\tlinear\t\nw\tfixed\t1\t-10\t10\tlinear\t\nu\tfixed\t0\t-10\t10\tlinear\t\nj\tfree\t0.0001\t0.00001\t1.99999\tlogit\t\nysv\tderived\t\t0.00001\t2\tlogit\t(2)-(j)\nys\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(2)\ny\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(2)\ns\tfixed\t0\t0.00001\t1\tlogit\t\nv\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(2)\nmx01\tfixed\t0.0001\t0.0001\t0.9999\tlogit\t\nmx01j\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01y\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01s\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01v\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmx01r\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmf\tfixed\t0.1\t0.005\t0.995\tlogit\t\ndp\tfixed\t1\t0.005\t0.995\tlogit\t\nfdp\tfixed\t0\t0.005\t0.995\tlogit\t\n",
      "BAYAREALIKE": "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\ne\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\na\tfixed\t0\t0.000000000001\t4.999999999999\tlog\t\nb\tfixed\t1\t0.000000000001\t0.999999999999\tlinear\t\nx\tfixed\t0\t-2.5\t2.5\tlinear\t\nn\tfixed\t0\t-10\t10\tlinear\t\nw\tfixed\t1\t-10\t10\tlinear\t\nu\tfixed\t0\t-10\t10\tlinear\t\nj\tfixed\t0\t0.00001\t2.99999\tlogit\t\nysv\tderived\t\t0.00001\t1\tlogit\t(1)-(j)\nys\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(1)\ny\tderived\t\t0.00001\t1\tlogit\t(1)-(j)\ns\tfixed\t0\t0.00001\t1\tlogit\t\nv\tfixed\t0\t0.00001\t1\tlogit\t\nmx01\tfixed\t0.0001\t0.0001\t0.9999\tlogit\t\nmx01j\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01y\tfixed\t0.9999\t0.0001\t0.9999\tlogit\t\nmx01s\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01v\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01r\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmf\tfixed\t0.1\t0.005\t0.995\tlogit\t\ndp\tfixed\t1\t0.005\t0.995\tlogit\t\nfdp\tfixed\t0\t0.005\t0.995\tlogit\t\n",
      "BAYAREALIKE+J": "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\ne\tfree\t0.01\t0.000000000001\t4.999999999999\tlog\t\na\tfixed\t0\t0.000000000001\t4.999999999999\tlog\t\nb\tfixed\t1\t0.000000000001\t0.999999999999\tlinear\t\nx\tfixed\t0\t-2.5\t2.5\tlinear\t\nn\tfixed\t0\t-10\t10\tlinear\t\nw\tfixed\t1\t-10\t10\tlinear\t\nu\tfixed\t0\t-10\t10\tlinear\t\nj\tfree\t0.0001\t0.00001\t0.99999\tlogit\t\nysv\tderived\t\t0.00001\t1\tlogit\t(1)-(j)\nys\tderived\t\t0.00001\t1\tlogit\t((ysv)*(1))/(1)\ny\tderived\t\t0.00001\t1\tlogit\t(1)-(j)\ns\tfixed\t0\t0.00001\t1\tlogit\t\nv\tfixed\t0\t0.00001\t1\tlogit\t\nmx01\tfixed\t0.0001\t0.0001\t0.9999\tlogit\t\nmx01j\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01y\tfixed\t0.9999\t0.0001\t0.9999\tlogit\t\nmx01s\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01v\tderived\t\t0.0001\t0.9999\tlogit\tmx01\nmx01r\tfixed\t0.5\t0.0001\t0.9999\tlogit\t\nmf\tfixed\t0.1\t0.005\t0.995\tlogit\t\ndp\tfixed\t1\t0.005\t0.995\tlogit\t\nfdp\tfixed\t0\t0.005\t0.995\tlogit\t\n"
    },
    "modifier_paths": {},
    "visual_strata": {},
    "visual_modifiers": {},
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
        376,
        58,
        742,
        555,
        930
      ]
    }
  },
  "effective": {
    "backend": "biogeo-rs",
    "engine_version": "0.1.7-dev.20260930",
    "exe_sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9",
    "model_name": "DEC",
    "max_range_size": 4,
    "include_null_range": false,
    "root_prior": "flat",
    "root_age": "",
    "range_constraints": {},
    "aggregation_mode": "exact_clade_conditional_mean",
    "posterior_location": "branch_top_at_node",
    "requested_threads": 4,
    "threads": 4,
    "per_tree_cores": 1,
    "per_tree_fits": [
      {
        "tree_index": 1,
        "tree_name": "STATE_375000",
        "status": "complete",
        "directory": "trees/tree_000001",
        "optimization_converged": true,
        "lnL": -35.022008692440956,
        "optimization_starts": [
          {
            "stage": "target",
            "start": 1,
            "selected": true,
            "stop_reason": "converged",
            "lnL": -35.022008692440956,
            "iterations": 13,
            "evaluations": 27,
            "failed_evaluations": 0,
            "parameters": [
              {
                "name": "d",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              },
              {
                "name": "e",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              }
            ]
          }
        ],
        "artifact": "trees/tree_000001/biogeo-rs-single/result"
      },
      {
        "tree_index": 2,
        "tree_name": "STATE_57000",
        "status": "complete",
        "directory": "trees/tree_000002",
        "optimization_converged": true,
        "lnL": -31.09286296185059,
        "optimization_starts": [
          {
            "stage": "target",
            "start": 1,
            "selected": true,
            "stop_reason": "converged",
            "lnL": -31.09286296185059,
            "iterations": 13,
            "evaluations": 27,
            "failed_evaluations": 0,
            "parameters": [
              {
                "name": "d",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              },
              {
                "name": "e",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              }
            ]
          }
        ],
        "artifact": "trees/tree_000002/biogeo-rs-single/result"
      },
      {
        "tree_index": 3,
        "tree_name": "STATE_741000",
        "status": "complete",
        "directory": "trees/tree_000003",
        "optimization_converged": true,
        "lnL": -33.751214968644945,
        "optimization_starts": [
          {
            "stage": "target",
            "start": 1,
            "selected": true,
            "stop_reason": "converged",
            "lnL": -33.751214968644945,
            "iterations": 12,
            "evaluations": 25,
            "failed_evaluations": 0,
            "parameters": [
              {
                "name": "d",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              },
              {
                "name": "e",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              }
            ]
          }
        ],
        "artifact": "trees/tree_000003/biogeo-rs-single/result"
      },
      {
        "tree_index": 4,
        "tree_name": "STATE_554000",
        "status": "complete",
        "directory": "trees/tree_000004",
        "optimization_converged": true,
        "lnL": -33.07372639094292,
        "optimization_starts": [
          {
            "stage": "target",
            "start": 1,
            "selected": true,
            "stop_reason": "converged",
            "lnL": -33.07372639094292,
            "iterations": 13,
            "evaluations": 27,
            "failed_evaluations": 0,
            "parameters": [
              {
                "name": "d",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              },
              {
                "name": "e",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              }
            ]
          }
        ],
        "artifact": "trees/tree_000004/biogeo-rs-single/result"
      },
      {
        "tree_index": 5,
        "tree_name": "STATE_929000",
        "status": "complete",
        "directory": "trees/tree_000005",
        "optimization_converged": true,
        "lnL": -36.90694339173328,
        "optimization_starts": [
          {
            "stage": "target",
            "start": 1,
            "selected": true,
            "stop_reason": "converged",
            "lnL": -36.90694339173328,
            "iterations": 12,
            "evaluations": 25,
            "failed_evaluations": 0,
            "parameters": [
              {
                "name": "d",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              },
              {
                "name": "e",
                "initial": 0.010000000000000004,
                "final": 4.999999999999,
                "at_boundary": true
              }
            ]
          }
        ],
        "artifact": "trees/tree_000005/biogeo-rs-single/result"
      }
    ],
    "input_tree_count": 5,
    "effective_tree_count": 5,
    "failed_tree_count": 0,
    "zero_contribution_tree_count": 0,
    "unmatched_clade_observation_count": 5,
    "unmatched_tree_count": 0,
    "unmatched_clade_count": 5,
    "result_node_count": 18
  },
  "engine": {
    "biogeo_cli": {
      "path": "<local>/biogeo-cli.exe",
      "sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9",
      "version": "0.1.7-dev.20260930"
    }
  },
  "outputs": [
    {
      "id": "reconstruction_result_cd59efc795d6",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000613_de8ab94b/sbiogeo_rs_result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "s-rust.json"
}
```
