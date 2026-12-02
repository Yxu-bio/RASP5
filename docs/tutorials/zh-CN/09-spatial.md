# 9. 空间数据、坐标归区与区域构建

[总目录](README.md) · 上一章：[BSM](08-bsm.md) · 下一章：[离散性状](10-discrete-traits.md)

## 9.1 先分清三个对象

- 点位：某个物种的一条经纬度记录。
- 区域：一个有代码、名称、颜色和多边形的分析单元。
- 范围矩阵：每个物种在哪些区域出现。

坐标归区只是把点落入多边形后形成矩阵。它不会补足没有采到的区域，也不会鉴定物种名是否可信。

## 9.2 安乐蜥空间案例

使用 Anolis36 中 `areas_4_regions.geojson` 和 `occurrences_gbif.csv`。
论文范围文件 `ranges_4_regions.csv` 单独保留，不让演示编码覆盖它。

1. **Data > Spatial Data Manager...**。
2. 在 Import and Encode 页加载区域 GeoJSON，再加载点表。
3. 核对 4 个区域代码与名称；本例 A/B/C/D 分别对应 Cuba、Hispaniola、Jamaica、Puerto Rico。
4. 查看 369 条输入点位、物种匹配目标和导入 QA。点击表格行检查地图高亮。
5. 点 **Encode Matrix**，等待后台归区完成。
6. 查看未归区点、空范围和导入问题；回到原行检查坐标、边界与名称。
7. **Export Encoded CSV** 另存演示矩阵；确认后才能用 Apply Encoded Matrix 登记为分析输入。

![Map Preview中的真实点位与四个区域](../assets/guide-spatial-map.png)

*图9-1｜切到Map Preview，勾选Areas、Occurrence points和Area labels。图中为Anolis的369条点位与四个区域；点位密集不等于该区域分布记录完整。*

经纬度必须是 WGS84 十进制度。0,0 有时是真实位置，有时是缺失占位，软件警告后仍需要研究者判断。
同一物种同一坐标重复记录不应被解释成更高分布概率。

## 9.3 QA 怎么用

| 类别 | 可能原因 | 建议 |
| --- | --- | --- |
| Unassigned coordinate | 点在海中、区域覆盖不全或坐标错 | 看原行和地图，不能直接丢弃 |
| Empty range | 当前保留点未落入任何区域 | 不等于真实灭绝或 null 末端 |
| Name mismatch | 同物异名、空格、标本后缀 | 明确映射并保留原名 |
| Multiple matches | 区域重叠或点在边界 | 先核对区域定义，不随意留第一项 |

修改区域代码或边界后必须重新 Encode；旧矩阵不会自动证明新定义仍一致。
导出 QA/audit 表，便于写明哪些点被排除、为什么。

## 9.4 Region GeoJSON Builder

入口 **Data > Region GeoJSON Builder...**。

1. 载入基础地图及字段，例如国家/行政区标识。
2. 选择预设或导入映射表，定义哪些单位归入哪个区域。
3. 对跨边界单位使用明确分区规则，而不是仅凭国家名归一个区。
4. 预览生成区域，检查无效几何、空区、重叠和缺少映射的单位。
5. 导出 GeoJSON 和规则，回到 Spatial Data Manager 导入并检查。

可直接复做的短例：Custom input files选Anolis的`areas_4_regions.geojson`，Mapping CSV选同目录`area_codebook.csv`；value、area及GeoJSON match fields都填`area_code`。
设置输出位置后点Build，应得到A–D四个区域。这是原区域的原样映射，用来先确认操作；之后再按研究需要改变归组。

![Region Builder实际生成四区域](../assets/region-builder.png)

*图9-2｜Region Builder的四区域结果。使用公开示例的区域代码表，不凭多边形的显示颜色替代正式区域编码。*

规则、基础地图来源和输出必须同时保存。一个漂亮的多边形不是作者原始生物地理边界的证明。
简单国家归组预设用于展示流程，不自动成为推荐科学区域。

## 9.5 大树 Ponerinae 案例

使用[已整理的配套输入](../../../examples/tutorials/Ponerinae/README.md)。
树应为作者的 `Ponerinae_MCC_phylogeny_1534t_short_names.tree`，不是带标本后缀的另一棵同规模树。
新示例用明确短区域代码映射，矩阵与多边形同步转换；原文件不改。
另有一条经作者两版树位置和枝长核对的名称映射，保存在`taxon_name_map.csv`；不是模糊匹配。1534 个名称必须全部匹配后再启动地理模型。

5000 点预览不替代完整范围表。大数据时先看汇总和筛选结果，不必一次展开全部点位表。
历史上已完成 1000 条 BSM 的大型检验；其论文专用时期规则与本教程普通操作不同，见[历史记录](../Dore_spatial_bsm_end_to_end.md)。

## 9.6 地图与重建的边界

同一个区域字典贯穿矩阵、拟合、历史和网络。改显示名可以美化，改区域成员却改变分析。
网络中有边不代表地理上画出的直线就是迁移路线；曲线只是来源区域与目标区域的连接示意。
底图、GBIF 点和研究数据各自保留引用及许可，不能一律标成软件自有数据。
