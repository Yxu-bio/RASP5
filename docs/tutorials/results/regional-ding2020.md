# Ding2020真实区域案例结果

[第26章完整操作与解读](../zh-CN/26-regional-ding2020.md) · [原始输入](../../../examples/tutorials/RegionalAssembly/Ding2020/README.md)

17个类群、3377物种，统一DEC、exclude null、最大范围4、equal根先验。
17个拟合均收敛；每类群100条历史，100次联合汇总。不是原文联合生境模型复现。

![按地区展示本地增加、迁入和对外贡献](../assets/ding2020-process-panels.png)

*新版展示示例：2格平滑、25%–75%分位范围。红色本地增加、蓝绿色迁入用于理解当地积累；紫色迁出表示对外贡献，不是当地增加的第三个来源。图中每居民指标先在各联合历史内计算，再汇总。*

## 先读结论，再核对数值

| 观察区域 | 全历史累计本地增加中位数 | 全历史累计迁入中位数 | 本轮结果的直接含义 |
| --- | ---: | ---: | --- |
| 横断山 | 763.0 | 344.5 | 本地增加贡献较高 |
| 喜马拉雅 | 169.0 | 435.0 | 迁入贡献较高 |
| 高原内部 | 53.5 | 407.0 | 迁入贡献较高 |
| HYT整体 | 1045.5 | 385.0 | 整体的本地增加贡献较高；不能与子区相加 |

这些是已采样类群、所用地理模型条件下的历史贡献，不是现生物种起源比例，也不是原论文联合高寒生境模型的结果。操作步骤、分母及解释示例见[第26章](../zh-CN/26-regional-ding2020.md)。

## 图形与数据

下面保留原始运行的未平滑、5%–95%分位导出，便于追溯；它们不等同于上方新版视图的显示设置。新版图形导出的`.view.json`另行记录显示窗口、平滑和分位范围，不覆盖原始分析的`summary.csv`。

| 指标 | CSV | SVG | PDF |
| --- | --- | --- | --- |
| 累计本地增加 | [数据](ding2020/cumulative_in_situ.csv) | [矢量图](ding2020/cumulative_in_situ.svg) | [PDF](ding2020/cumulative_in_situ.pdf) |
| 累计迁入 | [数据](ding2020/cumulative_immigration.csv) | [矢量图](ding2020/cumulative_immigration.svg) | [PDF](ding2020/cumulative_immigration.pdf) |
| 累计迁出贡献 | [数据](ding2020/cumulative_emigration.csv) | [矢量图](ding2020/cumulative_emigration.svg) | [PDF](ding2020/cumulative_emigration.pdf) |
| 每格本地增加 | [数据](ding2020/in_situ.csv) | [矢量图](ding2020/in_situ.svg) | [PDF](ding2020/in_situ.pdf) |
| 每格迁入 | [数据](ding2020/immigration.csv) | [矢量图](ding2020/immigration.svg) | [PDF](ding2020/immigration.pdf) |
| 每格迁出贡献 | [数据](ding2020/emigration.csv) | [矢量图](ding2020/emigration.svg) | [PDF](ding2020/emigration.pdf) |
| 本地增加比例 | [数据](ding2020/in_situ_fraction.csv) | [矢量图](ding2020/in_situ_fraction.svg) | [PDF](ding2020/in_situ_fraction.pdf) |
| 每谱系每Ma本地增加 | [数据](ding2020/in_situ_per_lineage_ma.csv) | [矢量图](ding2020/in_situ_per_lineage_ma.svg) | [PDF](ding2020/in_situ_per_lineage_ma.pdf) |
| 每来源谱系每Ma迁出 | [数据](ding2020/emigration_per_source_lineage_ma.csv) | [矢量图](ding2020/emigration_per_source_lineage_ma.svg) | [PDF](ding2020/emigration_per_source_lineage_ma.pdf) |

[有效设置和引擎指纹](ding2020/settings.json) · [全历史累计总量分位数](ding2020/whole-history-totals.json) · [实际检查记录](ding2020/verification.json)

## 验证范围

原始批量运行关闭计算进程后重新读入保存项目，重算结果与保存值一致；52个任务均完成。
GUI恢复17个类群的批量设置不自动启动任务，不更改已保存请求；缺失对象和超限数值拒绝，取消覆盖保留当前编辑。
九类指标四格式导出，逐行核对73600个联合时间格的记账、比例和速率分母。

后续另存的5年现今时间容差汇总未重做拟合。0 Ma居民数为横断山914、喜马拉雅438、高原内部301、HYT整体1220，与分布矩阵一致；73600条联合时间格的事件及累计贡献统计与原运行一致。新版展示另检查了平滑分母、分位范围、低有效数标记、坐标、图表导出和源结果不变。

## 使用边界

Primuloideae两条负枝长保留但排除。每类群只用一棵输入树，分位带不是树定年或参数后验区间。
原始严格读取下，树末端距今微小差值影响恰好0 Ma的居民数；上述容差汇总解决的是已确认现生末端的舍入问题，不把较老末端解释为现生。原始文件与旧结果均保留，详见第26章26.6。
未做生境转变、原文完整复现、节点随机对照或地理因素实证回归。
本页验证说明计算与保存流程正确，不代表已经检验跨模型、替代树或不同类群组成下的结论稳健性。
教程仅分发必要输入、设置、结果与图形，不带引擎、日志、运行缓存或完整项目目录。
