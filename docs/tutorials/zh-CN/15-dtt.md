# 15. DTT、支系比较与方差分解

[总目录](README.md) · 上一章：[随机历史](14-trait-histories.md) · 下一章：[绘图导出](16-figures.md)

## 15.1 这个 DTT 算什么

DTT 是随时间观察性状差异大小。本功能按时间切片对连续性状计算**绝对方差**，不是 geiger 的相对DTT、Brownian零包络或MDI。
本实现参考 Yu、Xu、Benson 的论文方法，默认修正了端点距离权重方向：[方法及来源](../../dtt-analysis.md)。

曲线高表示同一时间切片上性状更分散，不直接表示演化速率更快，也不直接检验显著性。

## 15.2 从已有树图开始

1. 完成 Primates 的 phytools fastAnc + CI，`Brain size species mean`，Log10。
2. 打开该连续结果树，在工具栏点 **DTT**；也可选 **Traits > Disparity Through Time (DTT) > From Continuous Reconstruction...**。
3. 侧面出现DTT面板，输入绑定该结果的树、观察值、完整祖先估计及变换。
4. 全树范围保留 Whole tree；时间单位按数据来源设置。
5. 确认时间窗在树的实际范围内，间隔不至于跳过所有分叉；本次使用面板产生的有效窗口和间隔。
6. Bootstrap replicates=100、固定种子，点 Run DTT。
7. 在弹窗明确确认枝长表示时间。选No不运行，也不会丢草稿。

DTT不会为了当前切片重新拟合已保存节点。改变显示尺度也不改变输入的Log10分析值。
只有连续模型拟合统计、没有完整节点的结果不能当DTT来源。

![DTT 在结果树旁运行](../assets/dtt-linked.png)

*图15-1｜在已有结果树旁打开DTT。树上的支系选择与右侧曲线设置联动，原祖先重建结果仍保留。*

## 15.3 两条纵轴与点

- 左轴：性状值，教程为Log10脑大小。
- 右轴：该分析尺度上的方差。
- 实心圆：实际末端观察，化石若有年代会出现在过去；现生数据通常集中在0附近。
- Historical estimates 的实心菱形：枝内显示插值，不是新增化石数据或原始模拟样本。

没有历史末端数据时，过去不会凭空出现“观察点”。勾选 Historical estimates 后用2–30切片滑条改变估计点密度。
滑动即时重画，不重新运行R、不改变方差线或抽样带。

## 15.4 点击树选择支系

点击内部节点选支系；再点同一节点或按Esc取消。
选中本身不运行、不改变总体结果。

**Add lineage analysis**：为该支系增加独立DTT，完成后保留Whole tree和旧分析。
在Saved analysis选择不同结果；用 **Compare with whole tree** 将支系方差与灰色总体曲线比较。
比较要求来源、变换、单位、切片和抽样设置相容；不能把不同尺度强行叠图。

## 15.5 Add clade as group 是另一件事

它不把分析范围缩成一个支系，而是在当前范围里给谱系分组，用来拆分总体方差。

1. 回到 Whole tree。
2. 点一个支系，选择 **Add clade as group**，给组命名。
3. 可再加其他支系，在Groups核对成员；没划入的部分保留 Remaining lineages。
4. 开启 Decompose variance，再Run DTT，生成一项新结果。
5. 切换 Variance decomposition、Contribution fractions、Within-group contributions。

`Total = Within + Between`：总体差异一部分来自各组内部的离散，一部分来自组均值之间的差异。
不是把每个组的方差简单相加；各组的样本权重也参与计算。
没有启用分组时只显示Total，不画假想的Within groups。

![实际DTT方差分解导出图](../assets/dtt-groups.png)

*图15-2｜已划分组别后的DTT。左轴读性状值，右轴读方差；Total、Within groups和Between groups是方差分解，不是三套不同时间树。*

## 15.6 抽样带与历史估计点不同

数值计算按切片交到的枝进行有放回抽样。默认 proximity weights 保证越接近哪个端点，越倾向取哪个端点的性状值。
这修正了论文存档代码中反向权重的问题；旧兼容模式只用于明确复现，不作新分析默认。
重采样带反映此流程中的抽样变化，不等于把所有树、参数和祖先误差都完整积分后的95%可信区间。

左侧图上的平滑/插值菱形用于可读显示，不与实际抽样端点一一对应。
需要核对数值时导出 **Slice Samples CSV**，不是只看Historical Estimates CSV。

## 15.7 S-DTT

入口 **Traits > Disparity Through Time (DTT) > Across a Tree Set (S-DTT)...**，逐棵树用fastAnc重建后计算切片；New Analysis中也可从树集合动态类别进入。
本教程用Anolis36的配套100棵时间树抽5棵、Log_SVL、Transform=None、0–49窗口、间隔1、100次重采样、4工作进程。
Log_SVL已有自然对数，不再Log10。

Primates100树集合枝长约0.5，不与参考树约73的尺度一致，不用于这个时间窗。
从S-phytools聚合结果树点DTT，是参考树摘要上的分析；与逐树S-DTT不同。

![S-DTT实际结果表](../assets/s-dtt.png)

*图15-3｜Anolis同尺度树集合的S-DTT结果。按时间切片读取汇总值，并保留参与树数；不是把多棵树叠成一条参考树后再计算。*

## 15.8 进度、保存与导出

进度显示切片与重采样工作；准备、汇总和保存时显示阶段，不把它当剩余时间预测。
可用 Cancel DTT 或 Cancel Task 停止。旧已完成图不会因新任务失败而消失。
每次新设置保留为新的Saved analysis，可重开。

导出PNG/SVG/PDF与当前显示层一致；Summary CSV、Slice Samples CSV、Historical Estimates CSV和Comparison CSV分别保存不同内容。
[本次DTT/S-DTT结果](../results/README.md#continuous)提供真实表格和矢量图。
