# BayesTraits 功能说明与新旧差异说明

更新：2026-10-07。本文描述当前 RASP5 界面与封装，不代表 BayesTraits 软件的全部能力。

## 当前范围

| 模型 | 输入 | RASP5 中的结果 |
| --- | --- | --- |
| MultiState | 一个离散性状 | 所选节点的状态概率；ML 或 MCMC |
| Continuous: Random Walk (Model A) | 一个连续性状 | 模型统计；或 MCMC 内部节点估计 |
| Continuous: Directional (Model B) | 一个连续性状 | 模型统计；或 MCMC 内部节点估计 |
| Independent Contrast | 一个连续性状 | 模型统计，不生成祖先节点树 |
| Independent Contrast: Correlation | 至少两个连续性状 | 模型统计，不生成祖先节点树 |
| Fat Tail | 一个连续性状 | MCMC 模型统计；不能据此声称已实现完整祖先节点重建 |

模型 A/B 的内部节点估计使用 SaveModels / LoadModels 两阶段流程。根节点直接使用建模阶段的 Alpha 样本，其余内部节点使用第二阶段的未知值估计。选择该输出会要求 MCMC；ML 模型拟合不能冒充内部节点估计。

**2026-09-14 根采样修复：** 之前 RASP 把根节点也传给 AddMRCA，与模型已经估计的 Alpha 重复，导致加载模型的采样被锁住。现在不再创建这个重复未知变量，但完整保留根节点结果。相同数据、种子和参数的双次运行已通过针对性复测；未更换引擎、延长链或改变先验。**旧结果仍需整次重跑，不能只替换根节点，因为其他节点也受采样锁定影响。** 详情见[修复与回归记录](docs/BayesTraits_Root_Sampling_Fix_20260914.md)。这不代表任意数据或模型都已收敛。

## 当前操作方式

1. 打开或建立项目，点击 New Analysis。
2. 选择 BayesTraits，明确选择 Reference tree、Trait dataset 和 Trait column；可在输入页直接 Import。
3. 查看 Taxon matching，再进入配置。模型与 Output 决定得到节点估计还是仅得到统计量。
4. 连续模型可选 none、log、log10。变换属于分析设置，不是单纯换配色；对数变换要求相关观测值为正数。
5. 运行完成后，从 Analyses 中打开结果，查看该次运行的 Inputs and Parameters、Log 和原始配置。改变当前浏览的另一列不会改变旧结果。
6. 节点结果可显示树图、图例和表格；统计结果进入独立统计窗口，不应强行生成树图。

BayesTraits 仍是单参考树入口，不会因为项目中有树集合就静默改用它。现在可在 Trait Reconstruction - Tree Set 下选择 S-BayesTraits，使用同一套 Inputs / Parameters、后台任务、取消和结果保存流程。

S-BayesTraits 支持原生 MultiState 所选节点重建、连续模型统计，以及 Model A/B 的连续全内部节点重建。连续全节点使用每棵抽样树的原生两阶段 MCMC，可设置 Parallel trees；每个参考类群只汇总具有完全相同类群的成功树，以等树权重混合完整后验样本，不平均节点均值，也不替换成更大的 MRCA。根节点仍来自各树建模阶段的 Alpha。该流程不同于原生多树链，详见[连续树集合的计算与统计含义](docs/sbayestraits-continuous-tree-set.md)。树集合的 discard/sampling 设置决定写入引擎的树；它们不同于 MCMC 迭代的 BurnIn/Sample。

MultiState 和仅输出模型统计的原生 MCMC 在选定树集合上运行一条链，ML 为各树计算拟合；它们不采用连续全节点的逐树两阶段流程。离散节点用 AddNode 精确类群标签，只平均该节点完整、有限的原始概率行。Supporting trees 是这些行中不同树编号的数量，Logged rows 是有效行数；不能把重复抽样行数当成树数，也不能给所有节点统一填入树集合总数。未覆盖节点不表示其状态概率为零。MCMC 节点均值是有该节点输出的日志行的条件均值，不是对全部输入拓扑的等权平均。

## 离散状态与地理范围不同

Trait dataset 的类别不是 geographic range：

- MultiState 原生编码 AB 表示 A/B 不确定状态，不表示同时占据两个地理区域。
- 自动类别映射会将完整类别名称映射到引擎符号，并保存映射；不要把同一单元格在两种编码下的解释混用。
- 节点约束使用所选节点及其后代类群定义；结果显示编号与引擎内部标签不必逐字相同。
- 选择哪些节点决定 RASP5 展示哪些节点的结果。未显示不能解释为该节点状态概率为零。

## 怎样解释输出

- ML 的 Mean / Minimum / Maximum 描述已记录拟合行，不是后验均值或可信区间。
- MCMC 的 Logged rows 是日志行数，不是有效样本数 ESS。
- 最小值和最大值不是 95% 区间；节点结果里的区间必须按其单独标注解释。
- 完成、退出码为零、后验均值稳定或单链 ESS 较大，都不能单独证明收敛。
- 连续估计的显示尺度和颜色尺度可能不同，应记录实际采用的尺度；反变换不等于重新运行原尺度模型。
- 原始日志、种子、先验、变换、分析参数及引擎版本应随分析保存。

RASP5 目前不在 GUI 中自动完成全套多链收敛判定。具体复测与外部诊断步骤见[Primate 教程](docs/tutorials/Primate_trait_end_to_end.md)。

## 文件与版本

项目运行位于该项目的 runs/<run_id>/，参数、日志和结果由项目引用；不要再假定所有结果都位于旧的全局 runs/bayestraits/。独立案例脚本可自行指定输出根目录。

当前绑定的 exe 为 engines/bayestraits/BayesTraitsV5.exe；具体版本以该次运行的 provenance 和引擎输出为准。上游新版本存在不代表 RASP5 已自动更换。

官方科学方法与命令语法参见 [BayesTraits V5 手册](https://www.evolution.reading.ac.uk/BayesTraitsV5.0.0/Files/BayesTraitsV5.0.0-Manual.pdf)，RASP5 实际开放范围以本文和当前配置界面为准。
