# 区域组装：植物与动物论文资料

[返回完整教程](../../../docs/tutorials/zh-CN/README.md) · [区域组装五章](../../../docs/tutorials/zh-CN/21-regional-assembly.md)

## 应该先打开哪个文件

| 目录/文件 | 性质 | 用法 |
| --- | --- | --- |
| [Jiang2026](Jiang2026/README.md) | 真实动物论文补充表的可追溯整理 | 导入其中 `jiang-regional-events.csv`，按第22章实际运行 |
| [Xing2017](Xing2017/README.md) | 植物论文公开参考数值与缺失输入说明 | 用于第23章读图；不是可重新拟合的原始树/矩阵 |
| [Ding2020](Ding2020/README.md) | 同一区域18类群原始树与地理/生境矩阵 | 第26章用其中17类群实际完成地理分析；负枝长类群明确排除 |
| [templates](templates/README.md) | 四种输入表的空表头 | 为自己已有的原始资料填表，不含假造论文数据 |
| [dated-events.csv](dated-events.csv) | 早期合成记账小例，仅供手算检查 | 非论文示例，非本系列主线 |

动物示例共有558个原始事件，展开为1066条地区角色。一条扩散在来源地为迁出、目标地为迁入，不能计为两个原始事件。地区 QTP 与三个子区重叠，不能相加。

这里不分发引擎、日志、完整论文 PDF 或私人资料。动物事件表是对 Jiang 等补充表的转换，不是作者的原始脚本；原文章版权属于作者，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，见[论文版权与补充材料](https://pmc.ncbi.nlm.nih.gov/articles/PMC13732247/)。各案例分别保留原作者、来源和修改说明，不把论文数据标为软件许可证或 CC0。

## 校验和复现

[paper-data-manifest.json](paper-data-manifest.json)给出这次整理的12份数据/模板文件的SHA256；README为另行维护的说明，不在此数据指纹清单中。动物来源PDF指纹和变换规则见 [source-tables.json](Jiang2026/source-tables.json)，植物正文指纹见 [provenance.json](Xing2017/provenance.json)。公开记录只保存文件名，不含本机用户名或绝对路径。

可用 `tools/prepare_jiang2026_regional_example.py` 从合法取得的动物SI重新提取，再用 `tools/prepare_regional_paper_tutorial.py` 整理发布数据。输入原PDF不被修改。默认提取遇到年龄矛盾会报错，本次明确选择只省略两条矛盾中心年龄、保留区间。

## 早期手算例的边界

根目录 `dated-events.csv` 保留原CC0合成小例：Mountain共2次本地分化、2次迁入、1次迁出；Lowland共1次本地分化、1次迁入、1次迁出。它不是来自这两篇论文，不用于宣称生物学发现。
