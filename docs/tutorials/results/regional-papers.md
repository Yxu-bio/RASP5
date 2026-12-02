# 区域组装：两篇论文示例与验证记录

[总目录](../zh-CN/README.md) · [动物实跑](../zh-CN/22-regional-animals.md) · [植物流程](../zh-CN/23-regional-plants.md)

日期：2026-11-11。此页区分真实论文输入实跑、论文已发表参考值和软件工程检查。没有更新安装包。

## 动物论文的真实运行

输入为 Jiang 2026 SI S16/S17，经[可追溯转换](../../../examples/tutorials/RegionalAssembly/Jiang2026/README.md)得到1066条地区角色，558个原始ID。参数固定为1 Ma格、完整输入时间范围、5格居中平均。直接通过应用界面工作线程运行，保存后新窗口离线重开。

![本次动物论文迁出结果](../assets/regional-jiang-emigration.png)

*图：QTP迁出区间支持度，原样导出本次结果，不是原论文图片。*

| 结果 | CSV | 矢量图 |
| --- | --- | --- |
| QTP本地分化区间支持度 | [数值](regional-papers/jiang-qtp-insitu.csv) | [SVG](regional-papers/jiang-qtp-insitu.svg) / [PDF](regional-papers/jiang-qtp-insitu.pdf) |
| QTP迁入区间支持度 | [数值](regional-papers/jiang-qtp-immigration.csv) | [SVG](regional-papers/jiang-qtp-immigration.svg) / [PDF](regional-papers/jiang-qtp-immigration.pdf) |
| QTP迁出区间支持度 | [数值](regional-papers/jiang-qtp-emigration.csv) | [SVG](regional-papers/jiang-qtp-emigration.svg) / [PDF](regional-papers/jiang-qtp-emigration.pdf) |
| QTP累计中心年龄本地分化 | [数值](regional-papers/jiang-qtp-cumulative.csv) | [SVG](regional-papers/jiang-qtp-cumulative.svg) / [PDF](regional-papers/jiang-qtp-cumulative.pdf) |
| 全部地区、大类、指标 | [全量summary](regional-papers/jiang-summary.csv) | 按教程筛选 |

[有效设置与运行证据](regional-papers/run-evidence.json)。其中366是QTP可用中心年龄的累计本地分化事件数，不是原表总数367；被省略中心年龄的事件仍进入区间分析。

## 与S18全部曲线核对

[逐点差异](regional-papers/point-comparison.csv)共768行，12条曲线各64点；[汇总](regional-papers/summary.csv)和[核对记录](regional-papers/audit.json)包含全部曲线，没有只展示相符部分。

| 地区 | 类型 | 相同点数/64 | 最大绝对差 |
| --- | --- | ---: | ---: |
| QTP | 本地分化、迁入、迁出 | 各64 | 0 |
| TP | 本地分化 | 61 | 0.6 |
| TP | 迁入 | 64 | 0 |
| TP | 迁出 | 42 | 1 |
| HDM | 本地分化 | 6 | 18.2 |
| HDM | 迁入 | 64 | 0 |
| HDM | 迁出 | 38 | 1 |
| HIM | 本地分化 | 8 | 7.2 |
| HIM | 迁入、迁出 | 各64 | 0 |

7条完整一致，5条有差异。仅QTP标签的分化不分摊到子区，方向集合不猜确定路线；需要作者映射和脚本才能继续判定剩余差异来源，不通过改规则去拟合S18。

## 植物资料的状态

Xing & Ree 2017 本次只有正文参考结果。[已发表中位数](../../../examples/tutorials/RegionalAssembly/Xing2017/published-benchmarks.csv)与[数据缺口](../../../examples/tutorials/RegionalAssembly/Xing2017/README.md)单独保存。没有原始树集合与分布矩阵，因此没有该论文的RASP重跑结果、收敛表或历史曲线。

动物随机节点及地理因素步骤同样缺少完整原始输入。本版教程给出完整操作和字段解释，但不把构造检查数据称为论文数据。

## 本次软件检查与修正

- 事件ID跨地区复用时，年龄、类群及大类必须一致；冲突与无效数值报到具体CSV行。
- 导入页只读预览前200条，明确显示预览与全部记录数量；分析仍覆盖全部1066条。
- 随机节点输入和地理模型输入的数值问题也报具体行；手动输入偶数平滑宽度会在启动前被拒绝。
- 地理模型输出中的精度参数页更名为 Precision parameters，避免将精度误读为方差。
- 真实论文CSV导入、四种指标的SVG/PDF/PNG/CSV导出、新窗口无引擎重开全部通过。
- 17项完整工作流检查通过：真实三树并行Rust拟合/历史/来源、节点随机化、原生R-INLA、独立R调用核对、取消、失败、输入快照、中文路径与保存重开。
- 独立直接R-INLA核对的系数/区间最大绝对差约0.000221，为对应后验标准差的0.000518倍。它是实现核对，不是原论文回归复现。
- 原区域汇总回归19项通过，包含真实R/Rust历史、记账与时间边界、罕见未知来源、取消/失败、篡改拒绝和新窗口重开。
- 图文阅读版71页、25章、82处嵌图与706个唯一链接通过检查；390、1280、1440、1920宽度下无页面溢出，图片放大、目录筛选和打印布局正常。
- 12份公开数据/模板的SHA256与从原始材料重新整理的文件全部一致；没有将测试日志、运行缓存或完整论文PDF复制进示例。
- 独立审查发现CSV含空行或跨行字段时行号偏移，已改用文件实际结束行号，并对事件、候选节点、节点映射事件和地理表四类输入补测。修正前后完整论文汇总CSV逐字节一致。

工程检查沿用明确标识的构造算例和已有引擎检查数据，仅留本机证据；不复制到论文示例目录。

## 维护者如何复跑

普通读者直接用配套CSV即可，无需Python。以下为维护者命令；`<application-python>` 是应用运行环境，`<pdf-python>` 需要pypdf。工作目录均用新的D盘目录。

```powershell
$work = Join-Path (Get-PSDrive D).Root ("regional-check-" + [guid]::NewGuid().ToString("N"))
& '<pdf-python>' tools/prepare_jiang2026_regional_example.py --supplement '<supplied-SI.pdf>' --output "$work/extracted" --omit-inconsistent-central-ages
& '<pdf-python>' tools/prepare_regional_paper_tutorial.py --animal-source "$work/extracted" --plant-pdf '<supplied-Xing.pdf>' --output "$work/inputs"
& '<application-python>' tools/run_regional_tutorial_checks.py --data "$work/inputs" --workdir "$work/gui"
& '<pdf-python>' tools/audit_regional_paper_curves.py --source-tables "$work/inputs/Jiang2026/source-tables.json" --result '<path in actual-result-path.json>' --output "$work/audit"
& '<application-python>' tools/run_regional_completion_checks.py --workdir "$work/completion" --part all
```

完整工作流检查依赖开发机已有的原生引擎和历史检查材料；不是要求普通用户复制D盘测试目录。公开的事件表流程不依赖它们。图文版构建与浏览器检查见[维护说明](../../../tools/tutorial_reader/README.md)。
