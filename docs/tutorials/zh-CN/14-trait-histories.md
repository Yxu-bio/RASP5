# 14. 离散性状随机历史

[总目录](README.md) · 上一章：[树集合](13-trait-tree-sets.md) · 下一章：[DTT](15-dtt.md)

## 14.1 历史不是一张节点饼图

一条历史给每条枝划分状态区间，并给出状态转变的位置和时间。
同样的末端状态可以对应很多条不同历史。随机抽样展示这种模型条件下的不确定性，不保证找回真实发生过程。

## 14.2 phytools 工作流

1. 导入 Anolis36 参考树和离散表。
2. **Traits > Stochastic Histories > phytools (Fit and Sample)...**，也可从 New Analysis 选择 Discrete Trait Histories。
3. Trait=Ecomorph，ER，Root prior=equal，Histories=100，Seed=29，Workers=4。
4. 启动任务。完成后选择不同 sample，观察枝段颜色变化。
5. 查看 Intervals、Events 和 Model summary，再导出。

这里调用 `phytools::make.simmap`：先拟合一套速率矩阵 Q，再固定它抽历史。
这不是把速率不确定性也做成 MCMC，更不是100次独立物种数据。
Q 表示各状态之间的转变速率；不是一个总体事件数。

## 14.3 根先验和输入条件

支持 ER/SYM/ARD，根选 equal、estimated stationary 或 FitzJohn。
stationary 指根据速率矩阵求长期状态权重；退化/吸收模型可能无法给出有效条件似然，此时明确失败。
本入口要求一棵根树、完整的单列类别观察，至少两种观察状态；不把组合字符串自动展开成不确定状态。

`F`、`T`、`0` 在这里都是普通标签。
含隐藏类别或原包支持的缺失/不确定观察时，用下面的 corHMM 保存拟合路径。

## 14.4 corHMM 保存拟合路径

1. 先按第11章完成支持的 corHMM 单模型拟合。
2. 选中该保存结果，使用 **Traits > Stochastic Histories > corHMM (From Selected Fit)...** 或结果上的 **Generate Histories...**。
3. 本例100条、seed29、4工作进程。
4. 完成后查看观察状态和隐藏类别；隐藏类别变化不自动记为观察性状变化。
5. 保存历史，退出重开；不应再次优化原模型才能看到旧历史。

如果来源为旧包拟合、固定节点条件不支持或原文件不完整，程序会拒绝。
不要把旧RDS改文件名后冒充新版拟合；需要新拟合时明确创建另一项分析。

## 14.5 表格与导出

Intervals 中每条枝即使没有变化，也必须保留一个持续区间。
Events 只列转变，不能把事件表当成状态持续时间的替代品。
年龄从有效树的最远末端起点计算，单位仍为 tree units，不自动变成 Ma。

CSV 导出可包含全部历史；SVG/PDF 是**当前显示的一条历史**。
保存项目同时保留状态字典、节点/枝映射、种子、Q和原生文件指纹。
导出大量历史可取消，不用杀掉整个软件。

![corHMM 真实历史界面](../assets/corhmm-histories.png)

*图14-1｜corHMM历史窗口。切换样本是在查看不同可能路径，不是在比较多次实测的祖先历史；观察状态与隐藏类别按各自字段读取。*

本次 phytools100条与corHMM100条的实际计数见[运行结果](../results/README.md)。

![phytools保存历史重开](../assets/phytools-histories.png)

*图14-2｜phytools保存历史重新打开后的界面。表格和枝上色段来自同一保存对象，可以一并导出。*
这些功能可独立使用，不要求继续做 Weave；可选状态共存见第18章。
