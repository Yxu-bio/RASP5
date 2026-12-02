# Anolis36

[数据目录](../README.md) · [离散性状教程](../../../docs/tutorials/zh-CN/10-discrete-traits.md)

36种加勒比安乐蜥，作为原研究100种的教学子集。不是完整论文复现，也没有根据本次结果筛选物种。

| 文件 | 内容 |
| --- | --- |
| reference_MCC.tree | 36种参考树 |
| posterior_100.trees | 同一批物种的100棵树，来源索引另存 |
| traits_discrete.csv | Ecomorph，六种生态类型，释义见ecomorph_codebook.csv |
| traits_continuous.csv | Log_SVL、Log_Femur、Log_Tibia，已取自然对数，Transform选None |
| ranges_4_regions.csv | 原研究四岛分布；不以稀疏GBIF点重新编码覆盖 |
| areas_4_regions.geojson | Natural Earth派生岛屿多边形 |
| occurrences_gbif.csv | 369条点位演示，逐行保留提供者、记录链接和许可 |
| taxon_provenance.csv / screening.csv | 名称对应和子集筛选记录 |
| posterior_source_indices.csv | 树抽样来源 |

A=Cuba，B=Hispaniola，C=Jamaica，D=Puerto Rico。原作者树的冠群约缩放至50Ma；这里保留原尺度，不宣传为独立精确定年。

数据与树来自Mahler、Ingram、Revell、Losos（2013），[Dryad数据](https://doi.org/10.5061/dryad.9g182)，CC0；[原论文](https://doi.org/10.1126/science.1232392)。
多边形基于[Natural Earth公有领域数据](https://www.naturalearthdata.com/about/terms-of-use/)。
点位按GBIF记录中的CC0或CC BY许可再分发，引用时保留记录中的dataset_name、dataset_key、record_url和license。
子集、CSV整理、区域编码和地图生成是RASP教学处理，不能当作作者原始文件名或额外独立研究。
