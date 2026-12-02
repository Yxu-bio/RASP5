# 12. 连续性状：拟合不等于重建

[总目录](README.md) · 上一章：[corHMM](11-corhmm.md) · 下一章：[树集合](13-trait-tree-sets.md)

## 12.1 先明确要什么结果

| 目的 | 可用主线 | 得到什么 |
| --- | --- | --- |
| 快速估计祖先数值与区间 | phytools fastAnc / fastAnc + 95% CI | 全部内部节点估计，可绘连续树、做 DTT |
| 拟合连续演化模型 | BayesTraits Model A/B 的 ML | 模型参数与 lnL，不冒充完整节点重建 |
| BayesTraits 完整节点结果 | Model A/B 的 MCMC + Continuous ASR | 节点样本摘要，需链诊断 |
| 多树连续节点汇总 | S-phytools / S-BayesTraits | 参考支系的跨树汇总和覆盖计数 |

连续性状不是 corHMM 的用途。不同软件的绘图能力也不代表其统计输出相同。

## 12.2 phytools 完整操作

1. 导入 Primates 的 **Primates.tree** 与 characters.csv。
2. New Analysis > Traits - Single Tree > **phytools**。
3. Trait column = `Brain size species mean`。
4. Method = **Continuous: fastAnc + 95% CI**，Transform = **Log10**。
5. 运行后查看42个末端、41个内部节点及区间。
6. 切换连续颜色条，点击节点查看估计数值。保存后可从此结果进入 DTT。

Log10 后，数值3意味着原值1000，而不是体型3。
图上显示原尺度或分析尺度只是显示选项；不能通过切换坐标标签改变已经使用的模型尺度。

![灵长类 fastAnc 实际结果](../assets/fastanc.png)

*图12-1｜fastAnc连续重建。颜色对应数值而非离散类别；原始尺度和log10尺度应以当前结果说明为准。*

## 12.3 其他 phytools 连续方法

anc.Bayes 是 MCMC，需要链长度、采样间隔、burn-in 和种子；不能把它当 fastAnc 的“更精确开关”。
anc.ML 的 BM/OU/EB 在界面标为 Experimental。使用前检查模型是否适合数据及实际优化诊断。
树集合连续主线目前为 fastAnc 和 fastAnc + CI，不承诺每个实验方法都能自动聚合。

## 12.4 BayesTraits Model A：先看 ML 的真实作用

1. 新建 **BayesTraits**，同一列、Log10。
2. 模型 **Continuous Random Walk / Model A**，Analysis method = ML。
3. 本次 ML tries = 20、seed = 29。
4. 完成后查看模型参数与 lnL。没有完整节点结果时，不显示一棵伪造祖先树。

ML 仍可用于模型拟合和合理的模型比较。它只是本接口/原生流程在此模式下没有完整节点输出，并非“计算毫无用途”。
不需要重建时，这就是最终分析；需要祖先数值时走下一节。

![BayesTraits连续ML实际模型结果](../assets/bayestraits-model-a-ml.png)

*图12-2｜连续Model A的ML拟合页。这里读取模型拟合与参数，不把它包装成已经完成所有节点重建。下一节才是本例完整节点的MCMC流程。*

## 12.5 BayesTraits 完整连续节点

1. 同一模型切 MCMC，启用 **Continuous ASR**。
2. 教程演示：Iterations=200000、BurnIn=50000、Sample=1000、Seed=29，关闭本次不需要的 stones。
3. 确认完整节点重建提示。软件运行“保存模型样本”和“条件节点估计”两个阶段。
4. 完成后看41个内部节点、root、均值/中位数和95%区间。
5. 查看两个阶段的日志，确认样本在变化；正式结果需要更长链及独立重复检查。

根来自模型阶段的相应参数摘要，不重复造一个独立的根节点采样过程。
Model B 允许方向性趋势；它改变模型，不是只改图标题。
IC/Correlation/FatTail 等界面模型按其实际返回的拟合统计使用，不承诺全部有全节点可视化。

![BayesTraits连续MCMC实际节点结果](../assets/bayestraits-model-a-mcmc.png)

*图12-3｜启用Continuous ASR后的MCMC节点结果。图中显示原尺度中位数及95%后验区间，不是均值；这些摘要来自该次拟合与抽样，短链示例仍需检查收敛。*

## 12.6 枝上渐变代表什么

已保存节点数值可通过共用绘图层显示在树上，BayesTraits 与 phytools 都可使用。
节点间的连续颜色通常是显示插值，不是引擎直接给出每个枝内时刻的后验轨迹。
不能把平滑颜色读成“真实演化必然沿这条线发生”。

实际模型拟合与节点表见[连续结果](../results/README.md#continuous)。
下一步 DTT 需要完整连续节点和时间树；只有 Model A ML 拟合统计时不能进入这条流程。
