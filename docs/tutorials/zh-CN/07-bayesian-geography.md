# 7. BBM、BayArea 与链诊断

[总目录](README.md) · 上一章：[高级设置](06-geographic-settings.md) · 下一章：[BSM](08-bsm.md)

## 7.1 链是什么

这类方法不是优化一次就结束，而是让算法反复抽取参数或状态，组成一条链。
前段可能仍在接近稳定区间，通常作为 burn-in 舍弃；留下的样本也可能彼此高度相关。
所以进度达到 100% 只说明规定的步骤完成。

## 7.2 BBM

1. 用 Psychotria 树和范围矩阵，新建地理单树 **BBM**。
2. 最大范围 4，明确 null 设置；查看根分布 Null/Wide/Custom。
3. Fixed (JC) 将每个地区“缺失／存在”的平衡频率固定为 0.5/0.5；Estimated (F81) 则从数据估计频率。它们都不是根节点的地区概率。速率变异可选 Equal 或 Gamma。
4. 在节点列表选择需要重建的节点；教程选择全部内部节点。
5. 运行后查看原生采样日志、节点结果和警告，保存分析。

本次演示使用 50,000 cycles、每 100 次采样、舍弃 100 个样本、4 chains。
**Discard samples 是样本个数，不是 cycles。** 这里相当于舍弃前 10,000 cycles 对应样本。
四条加热/耦合链也不等于四次独立重跑；正式分析仍需要独立重复及混合诊断。

BBM 根分布选项属于该方法，不要按名称猜测成 BioGeoBEARS 的 Include null。
结果见[实际运行表](../results/README.md#geography)；该短例只演示流程，不发布已收敛结论。

![BBM实际节点结果](../assets/bbm.png)

*图7-1｜2026-11-10 的旧版 BBM 结果。旧界面记录为 Fixed (JC)，实际由引擎估计频率。图和[原始结果表](../results/bbm.md)只用于认识输出；要得到固定频率的结果，须在当前版本重新运行。*

## 7.3 BayArea：必须先有真实区域坐标

1. 新建 **BayArea**，模型选择 **DISTANCE NORM**，点 Recommended settings。
2. Geographic table 中 Load `coordinates.csv`。
3. 文件列顺序为 `area,latitude,longitude`，一行一个区域代表坐标；本例文件没有表头，第一行 A 也是数据，不能跳过。
4. 检查 A–D 与范围编码一致，至少两个区域位置不同；不能全部保留 0,0。
5. 教程短例：100,000 cycles、每 100 次采样、burn-in 20,000、4 独立链、4 并发链、seed 29。
6. 开始后查看任务；完成后在 Tracer View 看曲线，再 Calculate 重建舍弃 burn-in 后的结果。

INDEPENDENCE 为兼容保留，目前不推荐作为新研究主线。不要把 BAYAREALIKE 与 BayArea 当成同一引擎同一模型。

本例四区坐标为 A `(22,159.5)`、B `(21.5,158)`、C `(20.8,156.5)`、D `(19.5,155.5)`，顺序为纬度、经度。
本次短链 split-Rhat：lnL 1.064、gain 1.137、loss 1.164、distP 1.078，软件明确报告未收敛。
[实际节点表和有效设置](../results/bayarea.md)用于演示如何识别这个警告，不作为正式推断。

## 7.4 Tracer View 怎么读

分别看 lnL、gain、loss、distP，确认不同链没有持续漂移、互相分离或长时间卡住。

| 诊断 | 意思 | 本项目使用的初筛参考 |
| --- | --- | --- |
| ESS | 折算成较独立的有效样本数 | 每链至少 100，最好更高 |
| split-Rhat | 各链是否像来自相同分布 | 不超过 1.05，最好接近 1.01 |
| 前后半均值差/标准差 | 是否仍随运行漂移 | 不超过 0.25 是初筛线 |

这些是检查信号，不是单个达标数字就保证所有节点可靠。
改 burn-in 后点 Calculate，软件重新读取各链并更新汇总；不只是隐藏曲线前半段。
运行结束但诊断差时，延长链并保存新运行，不能删掉“不合群”的链让指标好看。

![BayArea四条真实链的Tracer View](../assets/guide-bayarea-trace.png)

*图7-2｜本次四条短链的真实轨迹。用底部Trace选择参数，Burn-in规定舍弃量；图中这次运行仍有收敛警告，不作为最终祖先重建结论。*

## 7.5 长链已有案例

历史上同一 Psychotria 数据已运行 4 × 5,000,000 cycles，sampling=1000、burn-in=500000、seed=20260829。
该记录的 split-Rhat 为 1.002–1.004，最小每链 ESS 276.6，最大半链漂移 0.249 SD。
这是**以前保存的长链证据**，不与本次短演示混写。
完整设置和检查标准见[长链教程](../BayArea_distance_norm_convergence.md)。

## 7.6 Distance Effect：保存链还能回答什么

1. 打开 BayArea DISTANCE NORM 结果树，点 **Distance Effect**。
2. 先看状态，再看 Comparison、Chains、Bandwidth Sensitivity 和 Diagnostics。
3. 新版结果自动记录；旧结果可 Recalculate，读取同一原生链，不重跑 MCMC。
4. Export Report 导出 JSON/CSV，与原结果一起保存。

这里比较距离指数自由变化与固定为 0，使用同一组 gain/loss 先验。
BF > 1 支持距离效应一侧，< 1 支持零距离效应一侧；不是“距离存在的概率”。
原理是比较参数在零点的先验与后验密度，称 Savage–Dickey 比值。

历史长链例 BF 约 **1.184**，接近 1，区分能力很弱。
Provisional estimate 表示诊断仍需注意；Insufficient samples near zero 时不显示可靠数值，不应自行把空值改成极大 BF。
支持范围和带宽含义见[距离效应详解](../BayArea_distance_effect_comparison.md)。
