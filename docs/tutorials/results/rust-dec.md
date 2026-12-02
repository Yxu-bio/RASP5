# rust-dec

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/rust-dec.png)

## Node ranges

共18行，[完整CSV](rust-dec--node-ranges.csv)。

| Node | Top range(s) | Probability (%) |
| --- | --- | --- |
| 2 | C | 97.079269 |
| 5 | B | 75.423221 |
| 6 | C | 74.548129 |
| 9 | C | 87.766238 |
| 10 | C | 81.741493 |
| 12 | C | 46.819003 |
| 15 | A | 95.190874 |
| 16 | A | 53.596105 |
| 19 | A | 32.767984 |
| 21 | A | 57.071866 |




## All range probabilities

共270行，[完整CSV](rust-dec--all-range-probabilities.csv)。

| Node | Range | Probability (%) |
| --- | --- | --- |
| 2 | C | 97.079269 |
| 2 | B+C | 0.93956864 |
| 2 | B | 0.92321598 |
| 2 | A+C | 0.39977546 |
| 2 | C+D | 0.33862802 |
| 2 | A | 0.16508704 |
| 2 | D | 0.079176776 |
| 2 | A+B+C | 0.017213771 |
| 2 | B+C+D | 0.016223442 |
| 2 | A+B | 0.015319924 |




## Optimization starts

共1行，[完整CSV](rust-dec--optimization-starts.csv)。

| Model / tree | Stage | Start | Selected | Stop reason | Log likelihood | Iterations | Evaluations | Rejected evaluations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| biogeo-rs DEC | Target model | 1 | Yes | converged | -22.753428 | 56 | 106 | 0 |


One row per start. Auxiliary fits provide initial values; only the selected target start determines the fitted result. Rejected evaluations do not imply a failed start.

## Optimization parameters

共2行，[完整CSV](rust-dec--optimization-parameters.csv)。

| Model / tree | Stage | Start | Parameter | Initial | Final | Near boundary |
| --- | --- | --- | --- | --- | --- | --- |
| biogeo-rs DEC | Target model | 1 | d | 0.01 | 0.13809847 | No |
| biogeo-rs DEC | Target model | 1 | e | 0.01 | 5 | Yes |


Values are in model units. Near a bound does not imply precise estimation; convergence does not establish a global maximum.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "rust-dec",
  "method": "biogeo-rs",
  "run_id": "run_20261110_000448_1ddff240",
  "seconds": 1.25,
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
    }
  },
  "effective": {
    "backend": "biogeo-rs",
    "model": "DEC",
    "engine_version": "0.1.7-dev.20260930",
    "exe_sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9",
    "lnL": -22.75342802303468,
    "optimization_converged": true,
    "posterior_location": "branch_top_at_node",
    "root_age": "",
    "range_constraints": {}
  },
  "engine": {
    "biogeo_cli": {
      "path": "<local>/biogeo-cli.exe",
      "version": "0.1.7-dev.20260930",
      "sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9"
    }
  },
  "outputs": [
    {
      "id": "reconstruction_result_0cab251ffa4c",
      "type": "reconstruction_result",
      "path": "runs/run_20261110_000448_1ddff240/result.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "rust-dec.json"
}
```
