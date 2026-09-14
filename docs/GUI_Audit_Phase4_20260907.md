# RASP5 GUI 审计 Phase 4 收尾

日期：2026-09-07。状态：**F14–F19 已完成，Phase 4 收尾。**

这是 2026-09 GUI/UX 审计的视觉一致性阶段，不是旧任务书的空间开发 Phase 或同名 F 编号。本次只整理收尾记录并复跑现有检查，不新增界面功能、不推进 Phase 5、不提交 GitHub 或重建安装包。

## 完成清单

| 编号 | 已完成 | 保留行为 |
| --- | --- | --- |
| F14 | 紧凑矩阵行高、名称与区域列宽分配、完整值提示 | 手动行高/列宽、列选择和矩阵内容不变 |
| F15 | 可选的树 PNG 全局图例，图例在树右侧 | 默认仍只导出树画布；SVG/PDF/CSV 不随此项改变 |
| F16 | Time 控件滚动、Values 表格、保留 Raw Text、轴名与图例整理 | 不改变计算，不将启发式权重称为概率密度或 BSM |
| F17 | 统一界面字体角色及英文文案，保留旧内部节点标记兼容 | 用户中文数据、名称和旧原始日志不翻译；语言切换延期 |
| F18 | 加深空间分区边界，缩放时保持线条可辨认 | 区域颜色、填充、几何和分区语义不变 |
| F19 | 空闲/完成任务条紧凑化，长消息省略与提示、侧边停靠修复 | 运行进度、取消、失败文字和任务记录入口保留 |

模型比较说明中的小于号也已正确转义，支持区间可以完整读出，阈值未改。Phase 1–3 的 F01–F13 已完成对应回归；S01 的 442 行原始 BSM 表与 252 个事件之差来自 190 行末端非事件记录，不是漏算。

## 用户确定的规则

1. 当前版本使用英文界面，中英文切换作为后续独立任务。
2. 直接点击 **Export PNG** 仍导出树画布；点旁边下拉箭头选择 **Tree with global legend...** 才包含全局图例。
3. 不为视觉一致性更改科学算法、模型、数值默认值、分析结果或数据格式。

## 验证与证据

证据保存在本机 D 盘，不把大型运行结果和截图复制进源码仓库。其他电脑需要相应测试数据和 Windows Qt/引擎运行环境，下面的 D 盘路径不是仓库自带文件。

| 检查 | 证据目录或报告 | 覆盖 |
| --- | --- | --- |
| 收尾英文复验 | `D:/RASP5_GUI_Phase4_Closeout_20260907/english/report.json` | 167 个源码文件文案检查、18 个非 GUI 文件仅文字差异、真实 DEC 结果页、旧节点标记、中文用户文本、错误提示；19 张窗口截图 |
| 收尾视觉复验 | `D:/RASP5_GUI_Phase4_Closeout_20260907/visual/report.json` | 19/1534 taxa 矩阵、Time、空间边界、任务状态与侧边停靠、三种配色 PNG |
| 150% Qt 缩放 | `D:/RASP5_GUI_English_20260907/english_final_150/report.json`；`D:/RASP5_GUI_Phase4_20260907/final_scale_150/report.json` | 英文长文案、控件布局和任务条等实际截图与断言 |
| 真实分析及项目回归 | `D:/RASP5_GUI_English_20260907/regression_1/workspace/summary.json` | DEC 实算一次，选择/日志隔离、失败记录、项目重开、1534 taxa 矩阵与树预览 |
| 既有工作流回归 | `D:/RASP5_GUI_Phase4_20260907/workflow_1/report.json` | F06–F13：路径、配置、QA、网络曲线保持、结果摘要、图包导出/删除/重开 |

Time 新旧实现使用相同 120 个采样点，Event/Area、父节点位置及时间反向组合的行与点完全一致。可选图例 PNG 内的树区域与默认 PNG 像素相同；取消不写出，无效路径报错，模拟渲染失败不覆盖已有文件。

此前视觉与英文实现分别经过独立复核，发现的任务条高度和 Time 提示问题已修正；英文最终复核没有新增可行动问题。收尾文档另核对完成范围与测试证据，不以文字检查代替运行结果。

## Phase 5 保留项

- 用户在收尾时新提出 New Project 的交互问题：原先选择一个目录并将其直接初始化为项目，项目名来自目录名，没有自动建立命名子目录的创建表单。此项不算作 Phase 4 原范围；随后单独修复为 Project name / Location / Create 流程，自动建立独立子目录，默认名称自动避开重名。取消或创建失败不切换当前项目。
- 原生鼠标持续拖动、滚轮、分隔条、快速连续操作及运行中交互的完整真实使用验收。
- 多显示器移动、实际 Windows DPI 切换及不同屏幕分辨率；150% Qt 进程缩放不等于此项完成。
- 大树含图例导出、连续性状等本轮未全面覆盖的结果类型，以及文件锁/磁盘满等导出失败情况。
- 针对后续发布制品重新打包，并由另一台无开发环境的 Windows 电脑和外部用户按教程验收。

没有重新运行所有分析引擎、1000 次 BSM 或 BayArea 长链。GUI 使用真实 Windows Qt 窗口、QTest/控件操作和 QWidget.grab()；已知 Computer Use 环境故障没有作为 RASP bug，也未重新排查。Windows 系统对话框和外部程序原始输出仍可能采用各自语言。

New Project 的实际目录框截图、取消和创建位置验证保存在 `D:/RASP5_GUI_Phase4_Closeout_20260907/new_project_observation_2/`；这份记录是问题复现证据，不是修复通过证据。

New Project 后续修复的真实窗口测试、截图和报告单独保存在 `D:/RASP5_New_Project_20260907/`；可用 `tools/run_new_project_checks.py --workdir <D盘新的测试目录>` 复测。

## 复跑入口

现有检查脚本：

- [英文界面检查](../tools/run_gui_english_checks.py)
- [视觉一致性检查](../tools/run_gui_visual_consistency_checks.py)
- [窗口与真实 DEC 项目回归](../tools/run_gui_audit_extended_checks.py)

前两个脚本为本机审计回归工具，依赖保留的 D 盘原审计项目及旧实现备份，不是无需数据准备的独立发行测试。

在仓库根目录、已验证的 RASP Python 环境运行，每次使用新的 D 盘目录：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python tools/run_gui_english_checks.py --workdir D:/RASP5_GUI_recheck/english --baseline D:/RASP5_GUI_English_20260907/baseline --source-project D:/RASP5_GUI_Audit_20260905_2333/projects
python tools/run_gui_visual_consistency_checks.py --workdir D:/RASP5_GUI_recheck/visual
```
