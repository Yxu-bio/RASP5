# RASP5 完整使用教程

**[进入中文教程与总目录](zh-CN/README.md)**

**[打开图文阅读版](guide/index.html)**：下载后双击HTML即可阅读，含章节目录、内嵌截图、图注和图片放大；GitHub网页直接阅读上面的Markdown版。

按准备数据、运行分析、解读结果、编辑导出和保存复现组织。
教程针对本地收尾版本的现有入口，配有真实引擎运行结果和界面图。
公开安装包若较旧，可能没有文中部分功能；本次文档更新不代表安装包已更新。

- [案例数据与下载位置](zh-CN/01-data.md)
- [实际运行结果](results/README.md)
- [检查范围、已修问题和复现方式](zh-CN/20-verification.md)
- [区域组装五章：植物与动物论文的输入、参数、结果解释](zh-CN/21-regional-assembly.md)
- [新增真实植物全流程：17类群、3377物种](zh-CN/26-regional-ding2020.md)

2026-11-11新增区域组装图文教程。动物篇提供可直接运行的真实事件CSV及核对结果；植物篇提供已发表参考值与多树操作流程，原始时间树和分布输入缺失的部分明确标注，不冒称完整复现。

2026-11-14新增Ding2020统一地区植物输入及真实DEC分析，含54个原始文件、九类指标的实际图表及批量设置复用。
这是独立地理分析，不替代原文联合生境模型；原2017资料缺口仍单独保留。

## 早期教程存档

下面的英文教程保留早期实验记录。操作入口以新版中文教程为准；
历史数值和长链诊断不应被误认为本次重新计算。

For each [bundled dataset](../../examples/tutorials/README.md), the table lists inputs,
applicable methods and original sources. Private datasets and development projects are not required.
Older walkthroughs below
still contain historical menu names, including the retired ape/S-ape entries.

These tutorials use fixed datasets distributed with the RASP5 application
package. Paths are relative to the RASP5 installation or source directory.

- [Psychotria ancestral-range reconstruction](Psychotria_end_to_end.md)
- [BayArea DISTANCE NORM multi-chain convergence](BayArea_distance_norm_convergence.md)
- [Primate trait reconstruction](Primate_trait_end_to_end.md)
- [Dore Ponerinae spatial and BSM workflow](Dore_spatial_bsm_end_to_end.md)

The tutorials distinguish a short workflow check from a scientific production
run. A preview or reduced stochastic-map count is not a substitute for the
documented production settings.

Every new engine run writes `rasp5_provenance.json` beside its native outputs.
Keep this file with exported tables and figures.
