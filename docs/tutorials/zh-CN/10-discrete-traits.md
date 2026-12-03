# 10. 离散性状重建

[总目录](README.md) · 上一章：[空间数据](09-spatial.md) · 下一章：[corHMM](11-corhmm.md)

## 10.1 输入不是分布矩阵

用 **Import Trait Dataset** 导入性状表；类别例子可以是生态形态、越冬阶段或生活史类型。
代码只是标签。`F` 不表示 false，`0` 不一定表示缺失，`TG` 在 Ecomorph 列是一个类别。
不同引擎是否支持不确定状态、缺失或多性状，不能互相套用。

## 10.2 phytools：安乐蜥 Ecomorph

1. 导入 Anolis36 的 `reference_MCC.tree` 与 `traits_discrete.csv`。
2. New Analysis > **Traits - Single Tree > phytools**。
3. Inputs 选这两份对象，Check Matching 应为 36。
4. Trait column = Ecomorph，方法 **Discrete: ace (ER)**。
5. 运行后查看六个状态的图例、35 个内部节点和根。
6. 点节点查看各状态值，导出表格，再按[第 16 章](16-figures.md)调整图形。

| 模型 | 简单理解 | 复杂度 |
| --- | --- | --- |
| ER | 所有不同状态之间共用速率 | 最少 |
| SYM | 两状态正反方向相同，各状态对可不同 | 中等 |
| ARD | 各方向都可不同 | 最多 |

更多参数不自动更合适。六状态 ARD 有 30 个方向速率，小树可能难以稳定估计。
这里保留 phytools 入口内部所需的 ace 实现；这不意味着重新开放独立 ape 分析按钮。

![安乐蜥离散重建](../assets/phytools-discrete.png)

*图10-1｜phytools对安乐蜥Ecomorph的节点重建。图例对应六个观察类别，不是六个隐藏速率类别。*

## 10.3 BayesTraits：蝴蝶越冬阶段

1. 导入 Butterflies48 的 `reference_MCC_48.tree` 与 `traits_discrete.csv`。
2. New Analysis > **BayesTraits**。
3. 选择 `Overwintering_stage`，模型 MultiState，Analysis method = ML。
4. 对需要的类别启用自动编码，检查字典，不能让原类别名称消失而无对应关系。
5. Nodes 中选择全部内部节点，ML tries 本例 20，seed 29。
6. 运行后查看47个内部节点、状态字典及原生模型信息。

离散 MultiState 的 ML 可有祖先节点概率；不要把连续 Model A 的 ML 限制套过来。
没有选节点会提示 Select one node at least，选节点后重新运行即可。

![BayesTraits四状态离散重建实际结果](../assets/bayestraits-discrete.png)

*图10-2｜BayesTraits对蝴蝶越冬阶段的重建。这里确实有节点结果；连续Model A的ML仅拟合模型，是不同入口和输出目的。*

## 10.4 原生参数限制

本次发现 BayesTraits 对 Anolis 六状态无约束 MultiState ML 报“30 个自由参数过多”。
这不是 F 被读成 false，也不是所有离散性状都不能分析。
教程改用真实的四状态越冬阶段案例，不人为把六类合并成两类来绕过限制。
研究上可考虑有依据的速率约束或合适的模型；不要让软件静默替换模型。

## 10.5 ML 和 MCMC

ML 找一组拟合较好的参数；MCMC 抽取参数/状态样本，需要检查 burn-in、ESS 和独立链。
本章 ML 演示不需要把 `stones` 长链检验同时开启。
需要 Bayesian model comparison 时，先明确先验、边际似然估计和链长度，不能用一条短链截图作证据。

**试一次二态节点核对。** 导入 `corHMM_Primates` 示例的 `tree.nwk` 和 `traits.csv`。在单树 BayesTraits 中选 `T1`、MultiState、MCMC、标准抽样器，选全部内部节点，保留两个方向自由速率和默认先验，不加化石约束或自定义命令。这个核对不需要估计边际似然，可以把 Stones 留空。

打开结果，切到 **Node probability check**，找到节点 85。本例三个种子各跑 505 万步时，状态 1 的链均值分别为 98.20%、99.99%、85.62%，同模型的数值积分约为 **92.63%**。若表中列出的是状态 0，读它的补数即可。表格按偏差大小排列；树上仍是第一条链，不是积分值。要回答“两个方向各转变得多快”，看 **Transition rate estimates**，不要把节点状态概率当作速率。这两张核对表不适用于前面的四态 ML 示例。

本次实际节点表和模型统计见[性状结果](../results/README.md#traits)。
连续 Model A 的“拟合”和“完整节点重建”区别见[第 12 章](12-continuous-traits.md)。

## 10.6 下一步选择

有隐藏速率类别、多性状依赖或自定义约束：corHMM。
要看枝上状态持续与转变：离散性状随机历史。
要传播树的不确定性：S-phytools/S-BayesTraits。
这些是不同问题，不是把同一按钮换一个名字。
