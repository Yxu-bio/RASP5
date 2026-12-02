# 1. 案例数据

[总目录](README.md) · 下一章：[项目与输入](02-projects.md)

## 1.1 获取文件

下载仓库时保留目录结构。GitHub 网页预览树或 CSV 后，使用 Raw/Download 保存原文件，不要复制网页显示的截断内容。
安装包中没有某套数据时，从仓库对应链接获取；**数据文件夹不是 RASP5 项目**，要先新建项目再导入。

| 案例 | 文件位置 | 规模与用途 |
| --- | --- | --- |
| Psychotria | [树](../../../data/benchmarks/psychotria/Psychotria.tree)、[范围](../../../data/benchmarks/psychotria/distribution.csv)、[树集合](../../../data/benchmarks/psychotria/dataset.trees)、[区域坐标](../../../data/benchmarks/psychotria/coordinates.csv) | 19 末端、4 区域；地理单树、六模型、S 系列、BBM、BayArea、BSM |
| Anolis | [文件夹](../../../examples/tutorials/Anolis36/README.md) | 36 末端、4 岛、6 类生态形态、100 棵树；性状、地图、S-DTT |
| Primates | [时间树](../../../data/benchmarks/primate/Trees_States/Primates.tree)、[性状](../../../data/benchmarks/primate/Trees_States/characters.csv)、[树集合](../../../data/benchmarks/primate/Trees_States/100Trees.trees) | 42 末端；连续性状、BayesTraits、DTT；树集合尺度另见下文 |
| European butterflies | [文件夹](../../../examples/tutorials/Butterflies48/README.md) | 48 末端、5 国、4 类越冬阶段；离散/连续性状、树集合；底图不随本包发布 |
| corHMM primates | [文件夹](../../../examples/tutorials/corHMM_Primates/README.md) | 60 末端、T1/T2；隐藏类别、多性状、历史 |
| Ponerinae | [数据准备说明](../../../examples/tutorials/Ponerinae/README.md) | 1534 末端、7 区域；大树、区域与网络进阶 |

本次实际运行表见[结果页](../results/README.md)。里面写明使用哪一版本输入，不把同名旧树视为同一文件。

## 1.2 每种分析需要哪些文件

| 分析 | 必需 | 额外文件 |
| --- | --- | --- |
| 地理单树 | 树 + 范围矩阵 | BayArea 还需各区域代表坐标 |
| 地理树集合 | 参考树 + 树集合 + 同一范围矩阵 | 所有分析树必须有配套末端 |
| 性状重建 | 树 + 性状表 | 选择具体列，不把范围矩阵自动当性状 |
| DTT | 已完成且包含全部内部节点的连续重建 | 枝长必须代表时间 |
| S-DTT | 参考树 + 时间树集合 + 连续性状 | 所有树采用一致时间单位 |
| BSM | 已保存的可复用地理拟合 | 地图模式再加区域多边形 |
| 性状随机历史 | 树与离散性状，或支持的 corHMM 保存拟合 | 不需要地理数据 |

![Psychotria范围表在软件中的实际预览](../assets/guide-range-matrix.png)

*图1-1｜先核对输入。左侧选中 distribution，右侧显示19个物种与 State 编码列。这里的一列字母是范围编码，不是多列0/1矩阵。*

## 1.3 树文件：名字相同仍不代表尺度相同

支持的参考树可为 Newick 或单树 NEXUS；树集合使用 NEXUS。
枝长可能表示年代，也可能表示替换数。给轴写上 Ma 不会把后者变成时间树。

本次核查，Primates 的参考时间树根到最远末端约为 **73.00302**；`100Trees.trees` 前三棵约为 **0.527434、0.516177、0.532652**。
它们的物种可以匹配，但**不能用 0–70 的时间窗直接给这个树集合跑 S-DTT**。
教程单树 DTT 用 `Primates.tree`；S-DTT 用 Anolis 的配套约 50 时间单位树集合。
不自动给原始树定年，不替换或覆盖原文件。

Anolis 的约 50 Ma 是原资料使用的缩放设定，不能理解成每条枝都已得到独立、精确的年代验证。
含化石末端的时间树可以不是超度量树，也就是末端不必都处在同一年代。

## 1.4 性状列不要重复变换

- Primates 主例选 `Brain size species mean`。该列完整且为正，教程重建使用 Log10。
- `Brain size female mean` 有 3 个缺失，不用它冒充完整输入，不自动填均值。
- Anolis 的 `Log_SVL`、`Log_Femur`、`Log_Tibia` **已经取自然对数**，Transform 选 None。
- Butterfly 翅长保留原始数值；未查明数据字典前，不擅自标“毫米”。
- T1/T2 保留 corHMM 原始列名；没有核实字典时不擅自命名生物学含义。

## 1.5 编码与空间文件

范围编码 `AB` 表示同时存在于 A、B，不是“某个叫 AB 的单一区域”。
二值表则用每列一个区域，例如 `Name,A,B,C`。
性状表中的 `TG`、`F`、`0` 是类别标签，语义由所选性状方法决定，不与范围编码混用。

坐标点表与区域代表坐标不同：前者是一条采集记录一行，后者是一个区域一行。
公开教程使用Anolis的稀疏GBIF点演示空间操作；重建仍用整理的论文范围表。
没有采集点不等于物种在该区不存在。

## 1.6 更大素材库与公开边界

本地已整理 71 套输入版本，含 56 个来自同一研究的四足动物类群。
它们不是 71 项独立研究，也不需要为了学软件全部运行一次。
运行本教程只需要仓库中的示例文件，不需要开发者保存的历史项目。

Rosa 用户数据、没有明确再分发许可的 Cirsium、若干旧资料不随新教程复制到公开示例。
新增示例的来源、筛选、变换和许可见[示例说明](../../../examples/tutorials/README.md)。

## 1.7 区域组装论文案例

[区域组装资料](../../../examples/tutorials/RegionalAssembly/README.md)另附 Jiang 2026 动物事件CSV、原表摘录和S18参考曲线，可按[第22章](22-regional-animals.md)直接运行。Xing & Ree 2017 植物篇目前提供已发表参考值和缺失输入清单，不能把它当作可重新拟合的树/分布数据。两套资料都保留来源说明，不把其他案例或合成数据冒充论文输入。
