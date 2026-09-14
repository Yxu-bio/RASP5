# 树图手动排版：文字位置与饼图大小

更新：2026-09-13。本功能只修改图形排版，不改变拓扑、枝长、支持度、祖先状态或概率。

## 使用方法

1. 打开树视图或结果树视图，点击工具栏 **Edit Layout**，右侧出现排版控件。
2. 打开需要的 **Tip Names / Branch Lengths / Branch Support**。放大到能看清文字后，直接拖动文字；也可以选中文字后输入 **X offset / Y offset**。没有原始支持度的树不会凭空产生支持度标签。
   批量调整时，在 **Text target** 选择 **All tip names / All branch lengths / All branch support**；环形树会显示径向、切向偏移，详见下方 2026-09-10 更新。
3. **Default pie size** 调整默认饼图直径，范围 25–300%。
4. 点击树上的节点，或从节点列表选择节点，再用 **Selected pie size** 单独调整该节点。单节点设置优先于默认大小；旁边的重置按钮恢复为默认大小。
5. 使用撤销/重做按钮撤回排版操作；拖动过程中按 Esc 取消。**Reset layout** 清除两种树形的手动位置和全部大小设置，也可以撤销。
6. 使用 **Save to Project** 保存图形布局，或直接导出 PNG / SVG / PDF。仅关闭窗口不等于保存到项目。

关闭 **Edit Layout** 后恢复普通树交互，但保留已调整的布局。普通矩形树与环形树分别记录文字偏移；饼图大小在两种树形间共用。偏移使用树画布单位，不随屏幕缩放改变。

没有概率饼图的普通树、连续性状树只能调整文字，饼图大小控件不可用。选择新来源或换一棵树会清除旧树的排版与撤销记录，避免把旧调整套到新数据上。

## 大树行为

- 保留原有 Auto / Overview / Detailed 策略，不因启用排版而强制生成全部细节。
- 拖动期间只移动当前文字，不逐帧重建整棵树；松开鼠标才记录一次撤销操作。
- 调整饼图只改变图形尺寸，中心仍位于原枝端，不移动节点、分支或已调整的文字。
- 缩放、标签开关、配色刷新和细节模式切换保留排版。渲染重建后根据节点对应的末端集合重新应用设置。
- 导出范围包含移动后的文字与放大的饼图；重置位置后画布范围也会收回。
- 1534 个名称不可能在一屏上全部清晰可读。应先定位、放大，再编辑局部。此功能不是自动避让工具；过大的饼图或用户拖入同一位置的标签仍可能互相遮挡。

## 实测记录（2026-09-08）

测试使用显示出来的 Windows Qt 窗口和 QTest 鼠标/键盘事件，而非仅检查源码。测试数据与输出全部位于 D 盘。

本轮使用小树，以及 Dore 的真实 1534-taxa 树拓扑配合合成状态结果，验证绘图交互；没有重新运行科学分析，也不将合成状态当作新的分析结论。

| 范围 | 结果 |
| --- | --- |
| 小树矩形/环形：名称、枝长、支持度拖动，撤销、重做、Esc | 通过 |
| 默认/单节点饼图缩放，枝端与饼图中心不变 | 通过 |
| 配色刷新、节点选择、标签开关保留排版 | 通过 |
| 图形保存信号、JSON 往返、在新窗口恢复、旧图形配置兼容 | 通过 |
| 同一窗口更换来源/渲染器，普通树及连续性状树的控件状态 | 通过 |
| 1534 taxa 的矩形/环形，以及两种 Detailed 模式拖动 | 通过 |
| PNG/SVG/PDF 导出时排版生效且未替换当前交互场景 | 通过 |
| 导出图元边界检查、独立 PDF 渲染与视觉检查 | 通过 |
| 既有普通树支持度、环形树注释回归 | 通过 |

1534-taxa 本机本轮记录：首次打开约 6.68 秒；测试中的最大拖动更新耗时约 71–83 ms，默认饼图缩放约 32–43 ms。它说明本例拖动没有逐帧重建造成的长暂停，不代表所有树或机器达到相同性能。

保存覆盖的是图形保存请求及其 JSON 在新结果窗口中的恢复；本轮未再做主窗口完整项目关机重启测试。独立代码复核未发现本次改动中可确认的缺陷，复核提出的更换来源、Detailed 矩形树和导出边界测试缺口已补测。

证据目录：

- `D:/Temp1/RASP5_Tree_Layout_20260908/final_layout3/`：`report.json`、`large_timings.json`、窗口截图及 PNG/SVG/PDF。
- `D:/Temp1/RASP5_Tree_Layout_20260908/final_rectangular/`：普通树支持度回归。
- `D:/Temp1/RASP5_Tree_Layout_20260908/final_circular/`：环形树注释回归。

复测命令（输出目录使用 D 盘新目录）：

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_tree_layout_editing_checks.py --workdir D:/Temp1/RASP5_Tree_Layout_Retest
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_rectangular_support_checks.py --workdir D:/Temp1/RASP5_Support_Retest
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_circular_tree_annotation_checks.py --workdir D:/Temp1/RASP5_Circular_Retest
```

## 开发定位

- `infrastructure/tree/tree_figure_layout.py`：稀疏布局数据、校验、文字偏移和图形缩放。
- `gui/widgets/tree_layout_editor.py`：排版面板、选择、拖动和撤销记录。
- `infrastructure/tree/ete_adapter.py`：显示及导出时重用布局，更新画布边界。
- `gui/widgets/tree_graph_panel.py`：渲染视图替换前后的编辑器交接。
- `gui/dialogs/result_view_window.py`：入口、来源切换和图形配置保存/恢复。
- `tools/run_tree_layout_editing_checks.py`：实际窗口交互与大树回归检查。

已有图形配置增加可选的 `tree_layout` 字段；未提供该字段时使用原有默认排版。此字段不属于科学引擎的输入或输出格式。

## 2026-09-10：按文字类别整体移动

在树窗口开启 `Edit Layout`，通过 `Text target` 选择：

- `Selected text`：保留原有单个文字的拖动和 X/Y 偏移。
- `All tip names`：整体调整全部末端名称。
- `All branch lengths`：整体调整全部枝长数字。
- `All branch support`：整体调整全部已有支持度；没有输入支持度时不可选。

普通树使用 X/Y 偏移，正值分别向右、向下。环形树的批量调整使用 `Radial offset`（正值向外）和 `Tangential offset`（沿每条枝的局部切线，正值顺时针），单位均为树画布单位，不随缩放改变。切向偏移是平移文字，不旋转整棵树或改变文字朝向。

批量偏移与单个偏移相加，不覆盖已经微调的文字。点击某个文字会回到单个编辑；输入框旁的重置仅清除此时选择的文字或类别偏移。`Reset layout` 清除全部排版，两者均可撤销。矩形和环形树各自保存偏移，标签开关、刷新和图形导出不会清除它们。

布局增加可选的 `tree_layout.group_offsets`，旧图形未包含它时按零偏移读取。没有更改科学分析输入、树枝长、支持度数值或节点概率。

新增回归入口为 `tools/run_tree_text_group_checks.py --workdir D:/RASP5_Group_Text_Retest`，加 `--large` 测试 Dore 1534-tip 树。检查覆盖真实 Qt 控件、批量与单个调整叠加、各自重置、撤销重做、旧图形兼容、图形 JSON 恢复和 PNG/SVG/PDF 导出；合成节点概率仅用于绘图验证。

本轮证据位于 `D:/RASP5_Group_Text_Layout_20260910/`，不在仓库或 C 盘存放测试数据。

## 2026-09-13：列表高度和初始饼图

- 修复长 Clade 说明与 Edit Layout 挤占 List / Legend 表格高度的问题。两张表各保留至少三行显示空间，可拖动中间分隔条调整比例。
- 节点说明限高并可滚动、选择复制；编辑控件独立滚动。滚轮经过未获得焦点的数值框或选项框时，只滚动面板，不修改数值或选项。
- 新打开的离散结果图，少于 500 tips 时饼图初始直径为旧版的 180%；500 tips 及以上保持原尺寸，不放大大树概览标记。仍可手动调整默认及单个节点大小。
- 已保存图形保留原有尺寸和文字位置；没有 tree_layout 字段的旧图形仍使用旧版 100%。Reset layout 恢复当前树的新图默认排版，且可撤销。
- 这不是自动避让：密集短枝上的饼图仍可能相邻或重叠，可以放大查看或单独调小。

用 Anolis 36-tip 的已有真实 DIVA 日志复现：修改前在开启编辑区后两表均只能显示一行；修改后普通窗口、小窗口、最大化窗口以及 150% DPI 均保持至少三行容量。测试未重跑科学分析、未写入原项目。

```powershell
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_result_view_spacing_checks.py --workdir D:/RASP5_Result_View_Spacing_Retest --project D:/RASP5_Demo_Anolis_20260910/Anolis_Island_Radiation
```

可加 `--scale 1.5` 复测高 DPI。证据目录：`D:/RASP5_Result_View_Spacing_20260913/`，其中 `final_100/` 与 `final_150/` 保存窗口截图和行数记录；`editing_regression_final/`、`group_regression/` 保存拖动、布局保存恢复及导出回归结果。大树使用真实 Dore 1534-tip 拓扑与合成状态，仅验证绘图。
