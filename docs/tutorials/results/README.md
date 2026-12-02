# 教程实际运行结果

[教程目录](../zh-CN/README.md) · [检查说明](../zh-CN/20-verification.md)

日期：2026-11-09至10日。28项主线分析及6项后续分析真实执行，非演示占位值。

[全部运行索引CSV](runs.csv) · [有效设置与后端记录JSON](runs.json)

新增2026-11-11：[区域组装论文实跑与核对](regional-papers.md)。这批结果独立记录，不计入上面的34项早期分析；包含动物论文CSV实跑、S18全部逐点差异、植物资料缺口和本轮工作流检查。

新增2026-11-14：[Ding2020真实植物区域案例](regional-ding2020.md)，17类群52个完成任务、九类指标及实际导出，不计入上述早期运行总数。

完整结果页提供全部表格CSV。耗时是本机工作流程耗时，不是公平性能基准。主线已用保存项目重新打开。

## 阅读规则

- 概率表单位以表头为准，百分数与0–1概率不要混用。
- BayArea短链本次报告未收敛，只用来演示诊断。BBM与BayesTraits短链也不作为正式收敛认证。
- R六模型权重按AICc，Rust按AIC，且保留各自引擎默认根/优化规则。两张表分别用于演示对应入口，不能拼成一张跨后端排名表。
- R表的Converged空白表示当前导入未提供该字段，不代表Yes；Rust资格和逐起点诊断按引擎实际返回。

<a id="geography"></a>

## 生物地理

| 分析 | 秒 | 主表 | 行数 | 实际结果 |
| --- | ---: | --- | ---: | --- |
| diva | 0.83 | Optimal ranges | 18 | [表格、设置和图](diva.md) |
| dec | 1.22 | Node ranges | 18 | [表格、设置和图](dec.md) |
| rust-dec | 1.25 | Node ranges | 18 | [表格、设置和图](rust-dec.md) |
| r-bgb-dec | 13.19 | Node ranges | 18 | [表格、设置和图](r-bgb-dec.md) |
| rust-six-models | 2.09 | Model comparison | 6 | [表格、设置和图](rust-six-models.md) |
| r-six-models | 52.66 | Model comparison | 6 | [表格、设置和图](r-six-models.md) |
| s-diva | 1.36 | Node ranges | 18 | [表格、设置和图](s-diva.md) |
| s-dec | 1.7 | Node ranges | 18 | [表格、设置和图](s-dec.md) |
| s-rust | 2.75 | Node ranges | 18 | [表格、设置和图](s-rust.md) |
| s-r-bgb | 11.55 | Node ranges | 18 | [表格、设置和图](s-r-bgb.md) |
| bbm | 4.72 | Node ranges | 18 | [表格、设置和图](bbm.md) |
| bayarea | 5.56 | Node ranges | 18 | [表格、设置和图](bayarea.md) |

### Rust：AIC权重

| Model | Status | Converged | Log likelihood | Parameters | AIC | AICc | Weight |
| --- | --- | --- | --- | --- | --- | --- | --- |
| biogeo-rs DEC | Eligible | Yes | -22.753428 | 2 | 49.506856 | 50.256856 | 0.077744339 |
| biogeo-rs DEC+J | Eligible | Yes | -20.499246 | 3 | 46.998491 | 48.598491 | 0.27249171 |
| biogeo-rs DIVALIKE | Eligible | Yes | -22.899764 | 2 | 49.799527 | 50.549527 | 0.067160825 |
| biogeo-rs DIVALIKE+J | Eligible | Yes | -20.732675 | 3 | 47.46535 | 49.06535 | 0.21576264 |
| biogeo-rs BAYAREALIKE | Eligible | Yes | -22.683957 | 2 | 49.367914 | 50.117914 | 0.083337328 |
| biogeo-rs BAYAREALIKE+J | Eligible | Yes | -20.459631 | 3 | 46.919261 | 48.519261 | 0.28350315 |


### R：AICc权重

| Model | Status | Converged | Log likelihood | Parameters | AIC | AICc | Weight |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BioGeoBEARS-DEC (no null range) | Completed |  | -24.150801 | 2 | 52.301602 | 53.051602 | 0.034211027 |
| BioGeoBEARS-DEC+J (no null range) | Completed |  | -20.50581 | 3 | 47.01162 | 48.61162 | 0.31498929 |
| BioGeoBEARS-DIVALIKE (no null range) | Completed |  | -23.178326 | 2 | 50.356652 | 51.106652 | 0.090470387 |
| BioGeoBEARS-DIVALIKE+J (no null range) | Completed |  | -20.735318 | 3 | 47.470636 | 49.070636 | 0.25039278 |
| BioGeoBEARS-BAYAREALIKE (no null range) | Completed |  | -27.353465 | 2 | 58.706929 | 59.456929 | 0.0013908072 |
| BioGeoBEARS-BAYAREALIKE+J (no null range) | Completed |  | -20.526479 | 3 | 47.052958 | 48.652958 | 0.30854571 |


两套入口这次选择的最低分模型不同，但领先的+J模型分数非常接近。此处不据此判定哪个后端科学上更正确；欲作数值对照，必须先对齐根权重、参数边界及优化设置。

<a id="traits"></a>

## 离散性状

| 分析 | 秒 | 主表 | 行数 | 实际结果 |
| --- | ---: | --- | ---: | --- |
| phytools-discrete | 2.53 | Node states | 35 | [表格、设置和图](phytools-discrete.md) |
| s-phytools-discrete | 4.72 | Node states | 35 | [表格、设置和图](s-phytools-discrete.md) |
| phytools-histories | 13.44 | History summary | 15 | [表格、设置和图](phytools-histories.md) |
| bayestraits-discrete | 1.38 | Node states | 47 | [表格、设置和图](bayestraits-discrete.md) |
| s-bayestraits-discrete | 4.47 | Node states | 47 | [表格、设置和图](s-bayestraits-discrete.md) |

<a id="continuous"></a>

## 连续性状与DTT

| 分析 | 秒 | 主表 | 行数 | 实际结果 |
| --- | ---: | --- | ---: | --- |
| fastanc | 2.62 | Node estimates | 41 | [表格、设置和图](fastanc.md) |
| dtt | 19.42 | DTT time slices | 51 | [表格、设置和图](dtt.md) |
| s-fastanc | 4.81 | Node estimates | 41 | [表格、设置和图](s-fastanc.md) |
| bayestraits-model-a-ml | 1.0 | Model estimates | 3 | [表格、设置和图](bayestraits-model-a-ml.md) |
| bayestraits-model-a-mcmc | 5.86 | Node estimates | 41 | [表格、设置和图](bayestraits-model-a-mcmc.md) |
| s-bayestraits-continuous | 12.88 | Node estimates | 41 | [表格、设置和图](s-bayestraits-continuous.md) |
| s-dtt | 58.55 | DTT time slices | 50 | [表格、设置和图](s-dtt.md) |

<a id="corhmm"></a>

## corHMM

| 分析 | 秒 | 主表 | 行数 | 实际结果 |
| --- | ---: | --- | ---: | --- |
| corhmm-single | 5.52 | Node states | 58 | [表格、设置和图](corhmm-single.md) |
| corhmm-hidden | 5.86 | Node states | 58 | [表格、设置和图](corhmm-hidden.md) |
| corhmm-dependent | 5.55 | Node states | 58 | [表格、设置和图](corhmm-dependent.md) |
| corhmm-independent | 5.44 | Node states | 58 | [表格、设置和图](corhmm-independent.md) |

| 分析 | lnL | 参数数 | AIC | AICc |
| --- | ---: | ---: | ---: | ---: |
| corhmm-single | -22.143497 | 1 | 46.286994 | 46.355959 |
| corhmm-hidden | -21.191934 | 4 | 50.383869 | 51.111142 |
| corhmm-dependent | -41.908674 | 4 | 91.817348 | 92.54462 |
| corhmm-independent | -41.908674 | 4 | 91.817347 | 92.54462 |

单性状与双性状使用不同数据，不横跨两组比较AIC。原始双性状只有三种观察组合；这次使用collapse=True，独立/依赖在实际可达速率结构下可能给出相同拟合，不代表任意数据都会如此。

<a id="downstream"></a>

## 历史、网络和分组DTT

| 分析 | 秒 | 主表 | 行数 | 实际结果 |
| --- | ---: | --- | ---: | --- |
| rust-bsm | 未单独计时 | Events per stochastic history | 100 | [表格、设置和图](rust-bsm.md) |
| rust-sources | 未单独计时 | Source assignment counts | 4 | [表格、设置和图](rust-sources.md) |
| r-bsm | 未单独计时 | Event counts | 5 | [表格、设置和图](r-bsm.md) |
| corhmm-histories | 未单独计时 | corHMM history summary | 19 | [表格、设置和图](corhmm-histories.md) |
| dtt-lineage | 未单独计时 | DTT time slices | 15 | [表格、设置和图](dtt-lineage.md) |
| dtt-groups | 未单独计时 | DTT time slices | 51 | [表格、设置和图](dtt-groups.md) |

### 空间编码与重开

Anolis：369条点位、4个区域、36个物种编码，0条导入问题；[编码CSV](spatial-encoded.csv)。点位不是完整范围证据。

28项主线重开；旧Butterflies项目跨地理/性状视图连续切换12次通过。DTT整体、独立支系和分组分析保留3项；网络布局保存重开通过。

### 可直接打开的导出图

- 网络：[SVG](../assets/bsm-network.svg) · [PDF](../assets/bsm-network.pdf) · [全部边CSV](network-edges.csv)
- corHMM历史：[SVG](../assets/corhmm-histories.svg) · [PDF](../assets/corhmm-histories.pdf)
- phytools历史：[SVG](../assets/phytools-histories.svg) · [PDF](../assets/phytools-histories.pdf)
- S-DIVA结果树：[SVG](../assets/s-diva-tree.svg) · [PDF](../assets/s-diva-tree.pdf)
- 分组DTT：[PNG](../assets/dtt-groups.png) · [SVG](../assets/dtt-groups.svg) · [PDF](../assets/dtt-groups.pdf)

![分组DTT实际导出](../assets/dtt-groups.png)

## 本地完整证据

本页提供可下载的结果表和图；完整项目、原始日志和抽样文件不作为附件分发。可按[验证步骤](../zh-CN/20-verification.md)在自己的目录重新生成。
