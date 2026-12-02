# 4. 六模型比较

[总目录](README.md) · 上一章：[单树](03-geography.md) · 下一章：[树集合](05-geographic-tree-sets.md)

## 4.1 在比较什么

候选为 DEC、DEC+J、DIVALIKE、DIVALIKE+J、BAYAREALIKE、BAYAREALIKE+J。
它们对分布变化和分裂继承作不同假设。`+J` 加入创始者事件成分；不是每项研究都应把它当成默认答案。

同一模型集合可分别由 **BioGeoBEARS Model Test** 和 **biogeo-rs Model Test** 运行。
两者是独立入口，不要把两个后端产生的行拼到一个权重表里。

## 4.2 运行步骤

1. 新建分析，类别 **Model Comparison**，先选 biogeo-rs Model Test。
2. 选择 Psychotria 树和范围表，Check Matching。
3. 最大范围 4，Include null range 关闭，无时间分层，不改枝长。
4. Comparison criterion 明确选 AIC 或 AICc。本次 Rust 主例为 AIC。
5. 查看各模型参数表；不要将速率上界误写为 1。默认值来自引擎模板。
6. 运行，完成后进入 Results 的 Model comparison 表。
7. 同样新建 R 版 Model Test 作独立演示；R 版实际使用的准则以保存结果为准。

“Include null range”改变合法状态空间。一次 Include、一次 Exclude，即使数据不变，最优模型也可能不同。
比较结果前先看这项设置，不能把差别统称为“随机误差”。

![实际参数编辑器](../assets/analysis-parameters.png)

*图4-1｜运行前的参数页。Maximum range size、Include null range、Root prior 和比较准则应与研究方案一致。图示为本例设置，并非所有数据通用默认值。*

## 4.3 逐列阅读

| 列 | 通俗含义 | 该检查什么 |
| --- | --- | --- |
| Status | 这项计算有没有完成 | 失败原因不能被空白掩盖 |
| Log likelihood / lnL | 模型对数据的拟合程度 | 必须在一致的数据及似然约定下比较 |
| Parameters | 实际估计参数个数 | 联动或固定后不是简单数表格行数 |
| AIC | 拟合与复杂度的折中，越小越优 | `2k - 2 lnL` |
| AICc | 小样本修正的 AIC | 样本量不足时可能不可用 |
| Delta | 距离本表最好分数多远 | 依赖本表实际可比较候选集合 |
| Weight | 本候选集合下的相对支持 | 不是模型为真的概率 |
| Convergence | 优化是否满足停止判据 | 不能用 Completed 替代 |

![Rust六模型完整比较列](../assets/guide-rust-comparison.png)

*图4-2｜点Open Comparison后进入Model Comparison页。模型名称、AIC/AICc、差值、权重和比较资格同时显示；窗口较窄时可拉宽或横向滚动。下图是另一后端的独立结果，不与本图拼接计算权重。*

![R六模型完整比较列](../assets/guide-r-comparison.png)

*图4-3｜R六模型结果。本例使用AICc，Rust例使用AIC；两边还保留各自根处理和优化默认值，因此这里展示操作，不把两图当作已对齐设置的性能对照。*

数值、候选资格及后端版本见[本次比较结果](../results/README.md#geography)。
`NA` 表示不可用，不写成 0。某个小样本模型可能有分数却没有可用权重或排名。

## 4.4 有一个模型未收敛怎么办

先看合格候选数，例如 **5/6**。此时权重是对可比较候选的权重，不是完整六模型比较已经成功。
打开逐起点诊断，检查最优解、边界、迭代次数和停止原因；必要时增加迭代或调整合理初值后新跑。
不要仅因未收敛模型分数较差，就静默删除而不报告。
corHMM 等未返回原生收敛码的方法则显示 Not reported，不应改写为 Converged。

## 4.5 从比较结果进入树和历史

选定模型行后，Rust 提供 **Generate Result Tree...**；已有时变为 **Open Result Tree**。
它使用保存拟合生成节点概率，不重新优化来改变被比较的模型。
保存拟合还可继续生成随机历史。确认选的是哪一行，不要用另一模型的历史解释当前权重。

R 版按界面提供的单模型结果/BSM 操作继续。输出目录和原生拟合应随项目保存。

## 4.6 不要混用的比较条件

树及枝长、范围矩阵、最大范围、null、时期、约束、根先验、参数上下界都属于比较定义。
尤其是均匀根权重：全 1 和全 1/N 的相对比例一样，但对似然的归一化常数可以不同。
候选状态数不同时，错误混用会改变分数。不要仅凭界面都写“均匀”就认定可横向拼表。
