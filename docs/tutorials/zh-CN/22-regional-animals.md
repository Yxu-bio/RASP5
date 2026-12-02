# 22. 动物篇实跑：事件什么时候集中发生

[总目录](README.md) · [区域组装总览](21-regional-assembly.md) · [数据说明](../../../examples/tutorials/RegionalAssembly/Jiang2026/README.md) · [本次结果](../results/regional-papers.md)

## 22.1 本章的问题和最终产物

本章研究：**青藏高原动物类群的本地分化、迁入和迁出，分别集中在哪些时期？整个高原与三个子区的模式有何差别？**

输入是 Jiang 等（2026）补充材料已经整理的事件年代表。本章不重新估计系统树、不重新运行 BioGeoBEARS，也不检验某次高原隆升是否“导致”事件高峰。完成后得到按地区/动物大类筛选的时间曲线、对应数值和可重新打开的项目结果。

直接使用：[jiang-regional-events.csv](../../../examples/tutorials/RegionalAssembly/Jiang2026/jiang-regional-events.csv)。下载 Raw CSV 或仓库 ZIP，不能保存 GitHub 页面作为 CSV。

## 22.2 先了解这份数据

| 文件 | 内容 | 是否直接输入 |
| --- | --- | --- |
| [jiang-regional-events.csv](../../../examples/tutorials/RegionalAssembly/Jiang2026/jiang-regional-events.csv) | 1066条地区角色记录，来自558个原始事件 ID | **是** |
| [source-S16.csv](../../../examples/tutorials/RegionalAssembly/Jiang2026/source-S16.csv) | 原表367个本地分化事件 | 否，供追溯 |
| [source-S17.csv](../../../examples/tutorials/RegionalAssembly/Jiang2026/source-S17.csv) | 原表191个扩散事件 | 否，供追溯 |
| [reference-S18.csv](../../../examples/tutorials/RegionalAssembly/Jiang2026/reference-S18.csv) | 论文12条曲线、64个时间点 | 否，用于核对，不参与计算 |
| [source-issues.csv](../../../examples/tutorials/RegionalAssembly/Jiang2026/source-issues.csv) | 两条中心年龄在自身区间之外的记录 | 否，说明处理 |

地区：QTP 是整个高原观察范围；HDM 是横断山，HIM 是喜马拉雅，TP 是高原腹地。QTP 包含三个子区，不能与三个子区相加。

`group` 分为无脊椎、两栖、爬行、鸟类和哺乳类。原表没有给出可靠的逐棵研究树 ID，所以 `clade` 留空。界面的 `All clades` 在这份表里表示全部输入记录，**不表示我们恢复了原始独立类群名单**。

### 事件表每列的含义

表头顺序必须保持如下，数字使用英文小数点，编码为 UTF-8：

```csv
event_id,clade,group,event_kind,region,age_ma,lower_ma,upper_ma
S16-001,,Invertebrates,in_situ,QTP,24.38,15.78,31.76
S16-001,,Invertebrates,in_situ,HDM,24.38,15.78,31.76
```

这两行来自同一个真实记录：一个横断山事件同时属于整个高原。**是一个原始事件的两种地区观察，不是两个事件。**

| 列 | 含义及规则 |
| --- | --- |
| `event_id` | 原始事件的全局唯一名称；同一次事件的地区角色共用 ID，年龄、类群、大类必须一致 |
| `clade` | 原始独立类群；不知道可留空，不把大类当作树 ID |
| `group` | 可选的大类筛选标签 |
| `event_kind` | `in_situ` 本地分化；`immigration` 迁入；`emigration` 迁出；`unresolved` 地区方向未确定 |
| `region` | 该行正在评价的焦点地区 |
| `age_ma` | 中心年龄，可留空；留空的事件不进入中心年龄计数 |
| `lower_ma`、`upper_ma` | 年代区间的较年轻端、较古老端，必须非负且下限不大于上限 |

同一 ID、地区、事件类型不能重复；提供中心年龄时必须落在区间内。软件不会自动交换上下限或把错误年龄挪进区间。

### 本章采用的两项明确处理

1. S16第284行、S17第138行的中心年龄都是10.95 Ma，区间却为11.76–21.2 Ma。保留原记录和区间，仅在可运行 CSV 中将中心年龄留空。因此两条记录仍参与区间曲线，中心年龄计数不完整。
2. 只标为 QTP 的记录不分派到某个子区；集合到集合的扩散，只有方向对焦点地区确定时才计迁入/迁出，其余保留为 `unresolved`。不平均拆分成作者没有报告的地区对。

## 22.3 逐步运行

1. 在 RASP5 创建或打开一个项目。建议为本章新建独立项目，便于保存和对照。
2. 打开 `Regional Assembly > Regional Assembly...`。
3. 选择 **Dated events** 页签，点击 `Import CSV...`，选择配套的 `jiang-regional-events.csv`。
4. 确认状态显示 **1066 regional records | 558 original event IDs**，以及 HDM、HIM、QTP、TP 四个地区。下方只读表预览前200条，便于核对列和年龄；实际分析使用全部1066条，不是只算预览部分。
5. 使用下表参数，点击 **Analyze**。计算在后台执行；完成后自动打开结果窗口。

![动物篇实际输入窗口，已导入1066条地区记录](../assets/regional-paper-input.png)

*图22-1：本次真实输入。年代事件表模式不使用联合历史数和配对种子，相应控件被禁用。*

| 参数 | 本章取值 | 含义及改动影响 |
| --- | --- | --- |
| `Time bin (Ma)` | **1** | 每个时间格宽1百万年。更小的格更细，但不增加原始定年的精度 |
| `Oldest displayed age (Ma)` | **Full input span / 0** | 覆盖全部输入；本例网格最老端为103 Ma。缩短只改变显示范围，不抹掉更古老的累计贡献 |
| `Interval smoothing (odd number of bins)` | **5** | 相邻5格的平均值；1 Ma×5格即5 Ma窗口。1表示不平滑，必须是1–101的奇数 |
| `Joint histories` / `Pairing seed` | 不适用 | 这是一张确定的事件表，没有随机配对步骤 |

平滑只影响 `Interval support` 系列，不改变中心年龄事件数和累计事件数。靠近时间端点时若凑不齐整个窗口，显示缺失，不用较短窗口假装仍是同一算法。

## 22.4 先读区间曲线

在结果窗口选择 `Group = All clades`、`Region = QTP`，依次切换 `Measure` 中本地分化、迁入、迁出的 `Interval support` 指标。

![QTP本地分化年代区间曲线，真实运行结果](../assets/regional-jiang-insitu.png)

*图22-2：横轴从古到今，纵轴为区间重叠后的平滑计数。它不是概率，也不是每谱系扩散速率。*

![QTP迁入年代区间曲线，真实运行结果](../assets/regional-jiang-immigration.png)

*图22-3：迁入曲线。Region 切换为 Compare regions 可比较四个观察范围；Group 可以单独选鸟类等大类。*

本次全高原曲线中，本地分化支持度的最高格为7–8 Ma，值138.8；迁入最高格为10–11 Ma，值35.2；迁出最高格为9–10 Ma，值23.0。它们描述的是**区间支持在这些窗口附近较集中**，不是“7–8 Ma 确实发生了138.8次分化”。只看最高点也不能宣布三个过程存在显著时序差异。

如果要进一步排除“树的节点本来就在这段时间很多”的解释，需要[第24章](24-regional-node-control.md)的额外输入与对照。

## 22.5 再看累计数，不要与区间曲线混读

切换到 `Cumulative in situ lineage gain`。

![QTP本地分化累计中心年龄计数](../assets/regional-jiang-cumulative.png)

*图22-4：到现在累计为366，而 S16 原始本地分化记录为367。差1是因为有一条没有可用中心年龄，并非分析丢掉了它的年代区间。*

中心年龄模式把事件放在 `age_ma` 所在时间格；区间模式使用整个 `[lower_ma, upper_ma]`。以1 Ma格为例，事件表中心年龄10 Ma进入10–11 Ma格。历史模式采用沿树从古至今的另一套边界归属，不能把两个模式的格点值混作同一统计量。

`unresolved` 曲线是“地区方向仍未确定的记录”，不是迁出已知为零。比较某子区迁出较少时，应同时查看未知方向数量。

## 22.6 查看数值、导出和重新打开

![动物篇结果数值表](../assets/regional-jiang-values.png)

*图22-5：Values 随 Group、Region、Measure 筛选。读图时可核对相应时间格的数值。*

| 输出列 | 含义 |
| --- | --- |
| `group`、`region` | 所汇总的大类和地区 |
| `younger_ma`、`older_ma` | 时间格的年轻端和古老端 |
| `metric` | 当前统计量名称 |
| `median` | 共用结果格式的数值列；此事件表没有历史抽样，这里就是直接计算值，不是558条事件的中位数 |
| `low`、`high` | 此模式没有重新抽样的不确定性区间；不要解释为论文年代置信区间 |
| `available` | 该格值是否可用；缺平滑窗口等情况不能把 NA 改成0 |

1. 顶部选 `SVG` 或 `PDF`，点击下载图标，得到当前筛选的矢量图。
2. 选 `CSV` 导出当前筛选的数值；`PNG` 用于演示。[全量汇总CSV](../results/regional-papers/jiang-summary.csv)包含所有地区、大类和指标。
3. 项目保存分析设置、输入副本、完整汇总和来源指纹。关闭后从项目结果重新打开，不需要再次导入原始 CSV。
4. 不要只交付图片。至少同时保留项目或分析包、CSV、参数和输入处理说明。

本次检查过保存项目后新建应用窗口重开，未重新调用 R 或 Rust。

## 22.7 与论文 S18 的核对结果

预先使用1 Ma格和5格居中平均，没有为了贴近论文修改参数。对全部12条曲线、每条64个时间点进行对照：

| 曲线 | 完全相同点数 / 64 | 最大绝对差 |
| --- | ---: | ---: |
| QTP本地分化 / 迁入 / 迁出 | 三条均64 | 0 |
| TP、HDM、HIM迁入；HIM迁出 | 四条均64 | 0 |
| TP本地分化 | 61 | 0.6 |
| HDM本地分化 | 6 | 18.2 |
| HIM本地分化 | 8 | 7.2 |
| TP迁出 | 42 | 1.0 |
| HDM迁出 | 38 | 1.0 |

差异全部保留在[逐点对照CSV](../results/regional-papers/point-comparison.csv)。目前不能确定作者如何将部分 QTP 记录分配到子区，以及如何处理不唯一方向；缺少原始映射和脚本时，不反向凑数。因此本章是**可追溯的事件表分析与部分曲线复核**，不是声称整篇论文已完整复现。

## 22.8 常见问题

| 现象 | 处理 |
| --- | --- |
| CSV列名或顺序不对 | 从窗口导出模板；不要将 source-S16.csv 或 S18直接当输入 |
| 报某行年龄超出区间 | 回到来源核查，不能直接改到“看起来合理”；本例处理已在 source-issues.csv 留档 |
| 导入1066行，却不是1066个原始事件 | 一次事件可有多个地区角色，应按 event_id 识别原始事件 |
| 曲线端点空白 | 居中平滑需要左右足够时间格，边缘不完整窗口留缺失 |
| 找不到每谱系迁入率 | 此表没有居民谱系数。需完整历史，不能用事件总数代替分母 |
| 高原和子区相加超过原表总数 | 观察范围互相包含，不是四组互斥事件 |

**可以这样报告：**“按 Jiang 等补充表 S16/S17 的事件年代区间，以1 Ma时间格和5格居中平均计算地区支持曲线；同一事件的地区角色保留共同 ID。两条不一致中心年龄只用于区间分析；未确定方向不拆分为确定路线。”
