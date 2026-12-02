# PhyloWeave 真实数据与全模块功能测试

日期：2026-10-23。测试系统：本机 Windows，当前 RASP5 工作区。仅修改本地代码与测试，不生成或更新安装包。

## 结论与计数口径

当前已实现的性状历史、历史对齐、State × Event、State × State、研究用条件零模拟、任务生命周期和保存重开流程完成了一轮实测。

| 检查 | 结果 |
| --- | --- |
| 真实生物学类群 | 57 个，来自 2 项研究；7,071 条树末端记录，单树 32–491 末端 |
| 输入版本 | 58 个，其中 57 个可用并全部跑通；原始 Cirsium 缺失性状版本单独保留 |
| 完整真实数据情景 | 58 个通过：每个可用类群一个，加 Boidae 生活史/隐速率扩展情景 |
| 独立 State × State 数值检查 | 1,856 对历史；逐单元格共存时长与独立全区间两两求交实现比较，实测最大绝对差为 0 |
| 全模块回归 | 10 个阶段、115 组检查通过，各阶段进程退出码均为 0 |
| 真实数据 R 后端补测 | 新双核拟合、16 条 BSM、两种性状后端 × 两种 Weave 模式全部通过 |
| 研究用条件零模拟 | 真实数据 4 次接受后的重拟合/历史/统计量流程通过；另做读取旧 R BSM 的补测 |
| 真实 GUI 重开 | 3 个项目、6 个结果对象；全部结果表可切换，禁用引擎启动仍可读取 |

“组”是测试脚本报告的检查组，不是 115 个独立生物学实验。1,856 对来自 58 情景 × 2 性状后端 × 16 配对，重复抽中的历史不等于独立进化重复。

**上述结果不证明假阳性率已校准、不证明 Rust/R 拟合与抽样分布完全相同，也不复现来源论文的结论。** 当前正式显示仍为描述性关联和研究用零模拟。

## 数据、环境与参数

[完整来源与筛选目录](/E:/RASP/docs/phyloweave-real-data-catalog-20261023.md)记录下载来源、许可和待核验候选；[逐类群结果表](/E:/RASP/_weave_evidence/real-data-20261021/datasets-tested.csv)记录实际参数、lnL、收敛标记和可重开的项目目录。

本轮主流程使用 56 个四足动物真实类群的 BodySize 编码，以及 Cirsium 的四状态 CorollaColor。Cirsium 原始树的一个缺失性状末端被明确移除，保留 62 末端派生版本；没有让 Weave 对两棵不一致的树静默取交集。

| 方面 | 实际设置 |
| --- | --- |
| Python | 本机已配好的 RASP5 测试运行时，3.6.13 |
| R | 内置 R 4.5.3，2026-03-11 ucrt；显式使用内置 site-library |
| BioGeoBEARS | 1.1.3，含本地已有补丁；本轮未升级包、未改似然或抽样算法 |
| Rust | `biogeo-rs 0.1.7-dev.20260930` |
| exe SHA256 | `8f58ac28a8e611efb5e94734e921ffc2fdd92cc3661806d40615fd96229019b9` |
| 动物地理主流程 | DEC、exclude-null、最大范围 `min(区域数, max(2, 观测最大范围))`；优化上限 1000，其他设置来自引擎默认模板并持久化 |
| 性状主流程 | phytools ER；corHMM ER、1 隐类别、2 起点、3000 次评估上限 |
| 随机历史 | 每个后端 16 条性状历史，seed 37，2 workers；保存拟合产生 16 条 BSM，seed 29，2 threads |
| Weave 配对 | 每种组合 16 对，seed 43；独立有放回配对，保存实际选中样本编号 |
| 额外组合 | Boidae LifeHistory，ARD、corHMM 2 隐类别，DIVALIKE+J、include-null |
| 植物组合 | Cirsium CorollaColor 四态，corHMM 2 隐类别，DEC、include-null、max-range 3 |
| 批量执行 | 最多 3 个类群进程并行，内部引擎使用 2 workers/threads，非单核串行跑全批 |

源论文的时间分层、地理修饰和性状依赖模型未在全部真实类群上复现。上述固定设置是功能测试的实验设计，不是对这些类群的最佳模型建议。

原始输入 389 个文件及 58 个标准化分布矩阵通过完整性检查。动物大 ZIP 采用部分读取，核对各文件 CRC 和 SHA256，没有声称核对未下载的整个归档散列。

## 全模块覆盖

报告：[suite-report.json](/D:/RASP5_Weave_WholeSuite_20261023/suite-report.json)。

| 阶段 | 检查组 | 主要覆盖 |
| --- | ---: | --- |
| trait-histories | 16 | phytools 原生历史、直接同 seed 重放、ER/SYM/ARD、根先验、字面 F/T/0、失败与取消、导出 |
| corhmm | 14 | 原生拟合、隐类别、节点与根映射、串并行重现、结果树、包与项目保存 |
| corhmm-histories | 10 | 保存拟合生成历史、hidden/observed 两视图、原生重放、次数上限与真实取消 |
| corhmm-histories-gui | 6 | GUI 入口、日志归属、导出取消、输入认证、源状态被调换时拒绝执行 |
| alignment | 15 | R/Rust 树与节点对齐、旋转允许、异拓扑/异枝长拒绝、事件选择、链接持久化 |
| weave | 17 | State × Event 的 N/T/E/U/RR、零机会和无穷值、事件守恒、六模型与存储格式、保存失败回滚 |
| state-state | 9 | 二态与多态、完整范围/null、未访问状态、独立区间划分与原生 Map.Overlap/calcD 对照 |
| state-state-storage | 3 | 27 套保存的真实引擎 BSM 输出、分析包完整性、中文路径迁移后离线重开 |
| null | 15 | 双态条件筛选、拒绝记录、重拟合失败不替换、尝试上限、串并行相同、逐统计量重放、取消 |
| null-gui | 10 | 研究标识、未完成状态、所有尝试可见、后台任务、失败/取消/最终保存失败不发布成功 |

其中 27 套 BSM 是已有小型引擎审计数据上的输出，覆盖六模型、include/exclude、R/Rust、full/compact/分片；不是额外 27 个真实生物学数据集。

取消测试启动真实引擎后中止，核对没有残留计算进程或成功结果对象。项目保存失败会回滚新结果引用。未知格式、损坏文件、矛盾状态区间、变更枝长或字典均检查显式失败；没有静默换引擎。

## 真实数据独立对照与 GUI

主批次调用现有生产服务，不另建任务系统；每个类群保存独立项目、请求、源输入、引擎输出、日志与分析结果。

- State × State：生产代码的区间扫描结果与测试中的 O(n*m) 两两区间求交逐单元格对照，同时核对总时长等于整树枝长总和。1,856 对实测差值为 0，不是宣称所有输入上数学误差永远为 0。
- State × Event：逐配对核对 `N0 + N1` 等于原始历史的范围扩张事件数，`T0 + T1` 等于总枝时；不把 founder 路线候选数当成多个事件。
- 所有主批次结果经过项目重新打开及载荷一致性检查，该步骤禁止启动子进程。
- Testudinidae 重新双核运行原版 R 拟合和 16 条 BSM，再分别接入 phytools、corHMM 的 State × State 与 State × Event。另对已经保存的 R 历史重放，未重新优化。
- 在 Cricetidae（491 末端）、Cirsium 四态和 Testudinidae R/零模拟项目中打开真实 Qt 界面，切换全部结果表。6 个结果对象均可读取，未捕获异常数为 0；已人工查看截图，内容非空、表格和提示没有重叠。

[真实 GUI 检查与截图](/E:/RASP/_weave_evidence/real-data-20261021/real-gui-final/report.json)。这些截图验证结果浏览；后台响应、运行中取消和导出由全模块 GUI 测试覆盖。

## 发现并修复的问题

### R BSM 节点年龄舍入与严格树校验冲突

真实 R 数据暴露出此前小型树没有触发的问题：BioGeoBEARS `prt(..., time_bp_digits=7)` 把 `time_bp` 保留到小数点后 7 位，但 `edge.length` 和枝内 `event_time` 仍保存更高精度。Weave 原来要求舍入后的节点年龄严格满足完整枝长，因而拒绝部分有效 R 历史。

修复仅限 R BSM 适配：

1. 用完整枝长构造精确的公共树年龄。原生值须与完整年龄吻合，或满足 7 位小数网格及半个最小小数单位的舍入误差上限（另计机器浮点运算误差），而不是假设 Python 的 `round` 总与 R 相同。
2. 用原始 `event_time` 定位事件，检查 `abs_event_time = 原生子节点年龄 + brlen - event_time`，并核对枝长、有限值和有效区间。
3. 不同历史的原生节点年龄必须一致；超出已知舍入模式的差异仍拒绝。
4. 保存时间重建方式和最大校正量，不修改原始 R 文件，不重采样、不缩放枝长、不改变似然。

修改：[analysis_link_service.py](/E:/RASP/application/services/analysis_link_service.py) 和 [history_sources.py](/E:/RASP/infrastructure/weave/history_sources.py)。通用/Rust 树匹配规则未放宽。

证据：5 组针对性回归；真实 R 输出 69 个节点、16 条历史、356 个事件全部验证；最大节点年龄舍入差 `4.9199997853577315e-08`。另读取当前安装包函数体核对 7 位精度与时间公式，并由原生 R 生成 5 个边界夹具验证，包括实际存在的 R/Python 半位舍入差异。

- [舍入回归报告](/E:/RASP/_weave_evidence/real-data-20261021/r-time-regression.json)
- [安装包原生时间契约](/E:/RASP/_weave_evidence/real-data-20261021/r-time-native-contract.json)
- [重新拟合与 BSM 的最终 R 补测](/E:/RASP/_weave_evidence/real-data-20261021/r-null-fresh-final.json)
- [复用保存历史的补测](/E:/RASP/_weave_evidence/real-data-20261021/r-null-replay-final.json)

### 独立复核后的兼容补充

独立审阅发现两个边界遗漏，已修复：

- 旧 R 事件链接保存的是 CSV 解析出的原始绝对时间，与按完整枝长重建的时间可能相差几个浮点末位。来源验证现在兼容源记录中那个**精确的原始时间**，其他事件字段仍须完全一致；不采用宽泛的近似事件匹配，不改写旧链接。
- `1.00000015` 这类半位输入在原生 R 与 Python 中可能朝不同邻居舍入。校验改为上述限定的精度网格/误差界；通用树校验不变，偏离网格或超界仍拒绝。

用本任务前备份代码生成真实 R 事件的旧版链接载荷，写盘、重新打开项目后由当前代码验证通过，且禁止启动引擎。分别修改时间、事件类型、样本编号、来源范围都被拒绝。测试不修改该源项目。

[独立复核后专项证据](/E:/RASP/_weave_evidence/real-data-20261021/r-time-reviewed-verification.json)。初次回归中的 4 组测试记录保留，最终为 5 组单元检查，加原生 R 边界夹具及旧载荷重开验证；没有把这些额外检查混入之前的 115 组全模块计数。

两个修正完成后，受影响流程重新执行并通过：

- [事件链接、真实 GUI 与保存重开回归](/D:/RASP5_Weave_ReviewedAlignment_20261023/report.json)：15 组，进程退出码 0。
- [真实 R 历史接入与条件零模拟](/E:/RASP/_weave_evidence/real-data-20261021/r-null-reviewed-verification.json)：6 组，进程退出码 0，复用保存拟合/BSM，没有重新抽取地理历史。
- 本次 Python 源码在项目实际 Python 3.6.13 中编译通过。115 组全模块回归在这两个边界补充前完成；补充后按受影响范围复测，没有重新执行全部无关阶段。

### 测试程序清理与失败记录

corHMM 历史检查曾完成所有断言后在 Qt 退出阶段以 `0xc0000005` 结束。测试补上窗口关闭后的 `deleteLater` 和事件处理；单独复测及整套重跑退出码均为 0。这是测试生命周期修复，不据此声称用户程序存在同样的崩溃。

测试程序自身的对象类型、默认 R 包路径、零模拟子目录及 GUI 选择顺序问题已纠正。失败日志保留，不计入成功情景。

还观察到两类未完全定位的环境失败：

- Pipridae、Primates 的项目暂存目录重命名各发生一次 Windows `WinError 5`，换新的运行目录后通过；没有证据确定占用者，本轮未修改生产项目创建逻辑。
- 一次 R 双核启动提示端口 `11133` 不能打开；随后在新运行目录同样用双核重新拟合与 BSM 通过。未确认端口占用来源，不能声称此环境问题永久消失。

上述失败和最终复测分开保留。不能把“重试通过”写成“最初没有失败”或“所有问题已根治”。

## 仍存在的范围限制

- **统计校准未由本轮完成。** 4 次真实数据内层模拟只证明流程可用；1200 个已知历史控制也不替代重新估计 Q 的完整外层校准。此前真实 Q/估计 Q 对照项目是另一项工作，本报告不代其下结论。
- 当前 State × State 是离散性状与完整地理范围状态的共存，不是任意两个性状通用接口。
- State × Event 当前针对二态性状与沿枝单区域扩张；不把全部事件类型都宣称已支持。
- corHMM 历史可用于两种描述性分析；corHMM 对应的重新拟合条件零模拟尚未接入，GUI 明确阻止，不替换为普通 Mk。
- Event × Event、滞后/方向性推断、独立起源统计和完整统计校准不在本次“通过”的功能范围内。
- 真实类群设置没有穷举全部分层/地理修饰组合，也没有在所有真实数据上重跑六模型及两种后端；六模型/存储格式覆盖来自明确列出的引擎审计输入。
- 本轮只验证本机 Windows；未测试 Linux/Slurm，也未重新生成发行安装包。

## 复现入口

证据根目录：[real-data-20261021](/E:/RASP/_weave_evidence/real-data-20261021)。名称保留最初开始日期；最终复测在 10 月 23 日完成。历史失败目录不删除。

```powershell
$py = 'D:\RASP5_Test_Build_20260930\build\stage\RASP5-5.0.0-dev.20260930-windows-x86_64\runtime\python\python.exe'
$root = 'E:\RASP\_weave_evidence\real-data-20261021'

# 重新核验已下载原始输入与转换结果，不下载、不拟合。
& $py E:\RASP\tools\run_weave_public_data_checks.py --root $root

# 必须使用不存在的新输出目录；示例单类群真实引擎测试。
& $py E:\RASP\tools\run_weave_real_data.py --catalog "$root\catalog.json" --dataset Boidae --workdir E:\RASP\_weave_evidence\Boidae-new-run

# 全模块回归依赖已保存的引擎审计数据，并使用新的 D 盘目录。
& $py E:\RASP\tools\run_phyloweave_suite.py --workdir D:\RASP5_Weave_WholeSuite_new --audit-root D:\RASP5_Rust_R_Full_Audit\20260929
```

不应覆盖旧证据目录。各阶段完整实际命令、退出码和日志均保存在 suite-report；每个真实类群的实际请求和引擎指纹保存在其项目运行目录。
