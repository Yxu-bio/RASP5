# New Analysis: DEC 同窗配置试用

日期：2026-09-08。对应操作逻辑收敛方案的第一轮，不代表全部方法和外围菜单已经迁移。

## 怎样试用

1. 使用更新后的源码启动 RASP5，创建或打开项目。空项目也可以点击 **New Analysis...**。
2. 选择 **DEC**。在 **Inputs** 选择项目中的树和矩阵，或使用对应字段旁的 **Import...**。
3. 确认使用列，点击 **Check Matching** 查看匹配情况；点击 **Parameters** 或同名页签进入参数页。
4. 在同一个窗口修改原有 DEC 参数。使用 **Back to Inputs** 或 **Inputs** 页签返回。
5. 输入没有变化时，参数原样保留。输入变化且已经修改过参数时，软件询问是否重置；选择 No 返回输入页，原参数仍在。恢复原输入后可以继续使用这些参数。
6. 点击 **Run DEC** 启动独立分析。缺失引擎、输入检查或参数检查失败时，在配置窗口显示原因。
7. 从已完成分析的 **New Analysis with These Settings...** 进入，可复用该分析的输入和参数，再运行产生另一条记录。

取消配置不会创建分析，不会改变主窗口的活动输入。已经导入项目的数据保留，可以供下次使用。仅浏览其他项目数据也不会替换配置中的输入。

参考数据：`data/benchmarks/psychotria/Psychotria.tree` 和同目录 `distribution.csv`。

## 本轮范围

- DEC 的输入、参数和运行确认合并到一个配置窗口；复用已有 DEC 参数表单、校验与引擎工作线程。
- 新建分析里的树、矩阵、树集合和性状数据支持就地导入。树和矩阵的项目登记与外围导入共用入口，不依赖修改全局活动数据。
- 同一窗口内缓存相同树/矩阵的物种匹配报告，避免大树返回参数页时重复匹配。
- 从设置文件或历史分析载入的未在表单中显示的 DEC/S-DEC 字段，在收集参数时保留；普通默认配置与原表单一致。
- 小窗口使用参数区滚动条，Run、返回和取消始终位于外层窗口底部。

未实施：外围菜单收拢、其他方法的同窗参数页、底部 View Task 的替换、整体视觉统一。其他方法仍通过 **Configure Analysis...** 进入原参数窗口。没有修改科学算法、引擎、默认数值、分析文件格式或项目结构，也没有重新打包安装版。

## 验证

`tools/run_analysis_flow_checks.py` 在显示的 Windows Qt 窗口中使用 QTest 点击和键盘事件。文件选择返回值由测试注入，文件解析、项目登记、配置、主窗口入口和引擎执行均使用真实实现。

通过的检查：

- 空项目进入；无输入时无法继续；无效树、空表格、取消导入、重复导入；取消后没有分析记录或活动输入变化。
- Inputs / Parameters 来回切换；编辑 DEC 后切换 DIVA 再切回；参数保留与重置确认；无效参数、缺失引擎；普通、小尺寸、最大化窗口；参数控件内 Esc 取消。
- Psychotria 19-taxa 数据的两次真实 DEC 分析；运行前和运行中查看其他数据；重新分析不覆盖第一次的参数和结果。
- 设置文件专有字段保留，Reset 同时恢复可见与隐藏字段的默认值；树集合、性状方法的原有输入交接。
- Dore 1534-taxa 真实树与配套七区域矩阵进入参数页并返回，没有运行这份大数据分析。

本机两轮记录：1534 taxa 首次进入参数约 6.0–7.3 秒，同一组输入返回约 0.09–0.11 秒。首次匹配仍是同步执行并显示等待状态，这不是后台匹配，也不保证所有机器具有相同性能。

最终证据：`D:/Temp1/RASP5_Analysis_Flow_20260908/final/`，包含 `report.json`、输入/参数/运行/完成状态的 PNG/JPEG，以及真实运行项目。

原有 `tools/run_project_workspace_checks.py` 已适配新的 DEC 窗口入口，并额外完成一次真实 DEC、失败记录与日志隔离、1534 行矩阵和树预览、项目移动后重开检查。证据：`D:/Temp1/RASP5_Analysis_Flow_20260908/workspace/summary.json` 及截图。

独立代码复核指出 Reset 未同步重置隐藏设置的问题，已修复并通过实际窗口回归；复核提出的方法切换测试也已补充。源码改动前的本轮基线位于证据根目录的 `baseline/`，不包含或回退其他开发中的修改。

复测新流程：

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_analysis_flow_checks.py --workdir D:/Temp1/RASP5_Analysis_Flow_Retest
```

请使用新的输出目录，测试会在该目录创建项目和结果。

## 开发位置

- `gui/dialogs/project_analysis_inputs_dialog.py`：可复用输入页、就地导入、匹配报告。
- `gui/dialogs/project_analysis_dialog.py`：第一轮配置容器、DEC 参数页、返回和运行确认。
- `gui/dialogs/sdec_config_dialog.py`：复用参数校验、保留未显示字段。
- `gui/main_window.py`：无活动状态副作用的输入登记；配置确认后才应用输入并交给原有 DEC 运行过程。
- `gui/widgets/project_explorer.py`：允许空项目新建分析。
