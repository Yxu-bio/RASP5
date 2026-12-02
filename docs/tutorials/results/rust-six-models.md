# rust-six-models

[结果总览](README.md) · [教程目录](../zh-CN/README.md)

本页数值来自本次真实运行。显示小数适度缩短；完整精度见CSV/JSON。

![实际界面](../assets/rust-six-models.png)

## Model comparison

共6行，[完整CSV](rust-six-models--model-comparison.csv)。

| Model | Status | Converged | Converged starts | Log likelihood | Parameters | AIC | AICc | Delta AIC | Delta AICc | Weight | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| biogeo-rs DEC | Eligible | Yes | 1 | -22.753428 | 2 | 49.506856 | 50.256856 | 2.587595 | 1.737595 | 0.077744339 |  |
| biogeo-rs DEC+J | Eligible | Yes | 2 | -20.499246 | 3 | 46.998491 | 48.598491 | 0.079230116 | 0.079230116 | 0.27249171 |  |
| biogeo-rs DIVALIKE | Eligible | Yes | 1 | -22.899764 | 2 | 49.799527 | 50.549527 | 2.8802663 | 2.0302663 | 0.067160825 |  |
| biogeo-rs DIVALIKE+J | Eligible | Yes | 2 | -20.732675 | 3 | 47.46535 | 49.06535 | 0.54608864 | 0.54608864 | 0.21576264 |  |
| biogeo-rs BAYAREALIKE | Eligible | Yes | 1 | -22.683957 | 2 | 49.367914 | 50.117914 | 2.4486534 | 1.5986534 | 0.083337328 |  |
| biogeo-rs BAYAREALIKE+J | Eligible | Yes | 3 | -20.459631 | 3 | 46.919261 | 48.519261 | 0 | 0 | 0.28350315 |  |




## Likelihood-ratio tests

共3行，[完整CSV](rust-six-models--likelihood-ratio-tests.csv)。

| Alternative | Null | LR | df | P | Error |
| --- | --- | --- | --- | --- | --- |
| biogeo-rs DEC+J | biogeo-rs DEC | 4.5083649 | 1 | 0.03372947 | null is on a parameter-space boundary; the ordinary chi-square p-value is not the exact null law |
| biogeo-rs DIVALIKE+J | biogeo-rs DIVALIKE | 4.3341776 | 1 | 0.037354457 | null is on a parameter-space boundary; the ordinary chi-square p-value is not the exact null law |
| biogeo-rs BAYAREALIKE+J | biogeo-rs BAYAREALIKE | 4.4486534 | 1 | 0.03492878 | null is on a parameter-space boundary; the ordinary chi-square p-value is not the exact null law |




## Model-averaged ancestral ranges

共270行，[完整CSV](rust-six-models--model-averaged-ancestral-ranges.csv)。

| Node | Kind | Range | Probability |
| --- | --- | --- | --- |
| 2 | internal | C | 0.99361 |
| 2 | internal | B | 0.0021566843 |
| 2 | internal | B+C | 0.001939357 |
| 2 | internal | A+C | 0.00083318203 |
| 2 | internal | C+D | 0.00070673718 |
| 2 | internal | A | 0.00038809676 |
| 2 | internal | D | 0.00018849216 |
| 2 | internal | A+B+C | 4.0154531e-05 |
| 2 | internal | B+C+D | 3.7832017e-05 |
| 2 | internal | A+B | 3.64661e-05 |


Weighted by AIC; branch-top posterior at each internal node.

## Optimization starts

共12行，[完整CSV](rust-six-models--optimization-starts.csv)。

| Model / tree | Stage | Start | Selected | Stop reason | Log likelihood | Iterations | Evaluations | Rejected evaluations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DEC | Target model | 1 | Yes | converged | -22.753428 | 56 | 106 | 0 |
| DEC+J | Target model | 1 | No | iteration limit | -20.499246 | 200 | 368 | 0 |
| DEC+J | Target model | 2 | No | converged | -20.499246 | 130 | 234 | 0 |
| DEC+J | Target model | 3 | Yes | converged | -20.499246 | 107 | 195 | 0 |
| DIVALIKE | Target model | 1 | Yes | converged | -22.899764 | 55 | 108 | 0 |
| DIVALIKE+J | Target model | 1 | No | iteration limit | -20.732675 | 200 | 368 | 0 |
| DIVALIKE+J | Target model | 2 | No | converged | -20.732675 | 138 | 253 | 0 |
| DIVALIKE+J | Target model | 3 | Yes | converged | -20.732675 | 140 | 252 | 0 |
| BAYAREALIKE | Target model | 1 | Yes | converged | -22.683957 | 48 | 94 | 0 |
| BAYAREALIKE+J | Target model | 1 | No | converged | -20.459631 | 118 | 217 | 0 |


One row per start. Auxiliary fits provide initial values; only the selected target start determines the fitted result. Rejected evaluations do not imply a failed start.

## Optimization parameters

共33行，[完整CSV](rust-six-models--optimization-parameters.csv)。

| Model / tree | Stage | Start | Parameter | Initial | Final | Near boundary |
| --- | --- | --- | --- | --- | --- | --- |
| DEC | Target model | 1 | d | 0.01 | 0.13809847 | No |
| DEC | Target model | 1 | e | 0.01 | 5 | Yes |
| DEC+J | Target model | 1 | d | 0.01 | 1.9774415e-10 | Yes |
| DEC+J | Target model | 1 | e | 0.01 | 5 | Yes |
| DEC+J | Target model | 1 | j | 0.0001 | 0.12095456 | No |
| DEC+J | Target model | 2 | d | 0.13809847 | 1e-12 | Yes |
| DEC+J | Target model | 2 | e | 5 | 5 | Yes |
| DEC+J | Target model | 2 | j | 0.0001 | 0.12095028 | No |
| DEC+J | Target model | 3 | d | 0.13809847 | 1.0026587e-12 | Yes |
| DEC+J | Target model | 3 | e | 5 | 5 | Yes |


Values are in model units. Near a bound does not imply precise estimation; convergence does not establish a global maximum.

## 实际设置与后端

主机绝对路径在公开记录中替换为`<local>`；原完整项目与日志保留在验证目录。

```json
{
  "label": "rust-six-models",
  "method": "biogeo-rs Model Test",
  "run_id": "run_20261110_000504_c73676f4",
  "seconds": 2.09,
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
    "engine_version": "0.1.7-dev.20260930",
    "exe_sha256": "8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9",
    "best_model": "BAYAREALIKE+J",
    "criterion": "AIC",
    "effective_model_count": 6,
    "failed_model_count": 0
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
      "id": "model_comparison_d2c119fe418e",
      "type": "model_comparison",
      "path": "runs/run_20261110_000504_c73676f4/model_comparison.json"
    }
  ],
  "reopen_verified": true,
  "evidence_report_sha256": "9e253d8026c9458d0ba4957f091d57befd3656e83261408ac5e3c66304cbeb8b",
  "input_case": "geography03",
  "diagnostic_warnings": [],
  "tables": "rust-six-models.json"
}
```
