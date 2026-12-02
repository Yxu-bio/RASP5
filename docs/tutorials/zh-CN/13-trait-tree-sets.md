# 13. 性状树集合

[总目录](README.md) · 上一章：[连续性状](12-continuous-traits.md) · 下一章：[随机历史](14-trait-histories.md)

## 13.1 共用输入

参考树、同一物种集合的多棵树、同一性状表。
类别 **Traits - Tree Set** 下有 **S-phytools** 和 **S-BayesTraits**。
前缀 S 表示这次使用树集合，不等于“多抽几条历史”。

## 13.2 S-phytools 离散案例

1. 导入 Anolis36 参考树、`posterior_100.trees` 和 `traits_discrete.csv`。
2. 设置本例使用5棵；查看读取与选择数。
3. S-phytools，Ecomorph，Discrete: ace (ER)，4工作进程。
4. 完成后看节点状态与每个支系的实际支持树数。
5. 与同数据的单树结果分别保存，不用集合图覆盖单树图。

![S-phytools实际离散树集合结果](../assets/s-phytools-discrete.png)

*图13-1｜安乐蜥5棵树的离散汇总。先看哪些参考支系有贡献树，再解释相应的状态分布。*

## 13.3 S-BayesTraits 离散案例

1. 使用 Butterflies48 的参考树、100棵树集合和 Overwintering_stage。
2. 选择5棵，MultiState + ML，20 tries，seed 29。
3. Nodes 选择全部内部节点，核对类别编码。
4. 看拟合是否完成、哪些参考支系匹配不到，以及每节点的汇总分母。

本次两个离散树集合真实运行见[结果表](../results/README.md#traits)。

## 13.4 连续树集合

S-phytools 选择 fastAnc 或 fastAnc + 95% CI，变换与单树保持明确一致。
S-BayesTraits 的完整连续重建选择 Model A/B + MCMC + Continuous ASR。
每棵选择树都运行原生两阶段；Parallel trees 控制同时处理几棵，避免同时开过多大任务。

本次 Primates 5棵例完成41个参考内部节点的汇总。
注意其树集合枝长尺度与参考时间树不同：这是原始集合上的性状工作流演示，**不是73 Ma时间尺度下的全套多树定年分析**。
需要统一年代解释时使用真正同尺度时间树集合；不能按显示参考树的轴给每棵树的速率贴单位。

![S-BayesTraits实际连续树集合结果](../assets/s-bayestraits-continuous.png)

*图13-2｜S-BayesTraits完整连续节点汇总。这里是多树结果，不能把41个参考内部节点误解为运行了41棵树。*

## 13.5 如何解释不确定性

聚合依赖完全匹配的后代集合。没有对应支系的树不会凭空贡献节点样本。
S-BayesTraits 连续模式对贡献树等权，保留每树样本后再形成混合摘要，不只是平均上下限。

结果表至少保留：选择树数、成功树数、失败原因、每节点贡献树数和没有对应支系的计数。
只复制均值列会丢掉这些重要信息。

## 13.6 常见混淆

- 原始100棵、抽样5棵、每棵MCMC保留151样本，是三个不同数量。
- 一条参考树上的汇总不是原始树集合本身。
- 从这个汇总结果点DTT，使用的是参考树节点摘要；要逐树传播DTT变化，用独立 S-DTT 入口。
- 某树失败不能算作该树“支持零概率”；全部失败时不会发布成功汇总。
