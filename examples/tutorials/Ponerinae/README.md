# Ponerinae1534：名称一致的输入

[数据目录](../README.md) · [空间与大树教程](../../../docs/tutorials/zh-CN/09-spatial.md)

| 文件 | 内容 |
| --- | --- |
| tree.nwk | 作者Ponerinae_MCC_phylogeny_1534t_short_names.tree原字节复制；1534个短名称 |
| ranges.csv | 原范围矩阵，七个区域列名转换为短代码，并应用一条核实过的名称映射 |
| taxon_name_map.csv | 一条作者两版树之间的明确标签对应关系 |
| area_codebook.csv | 新代码与原地名一一对应 |
| areas.geojson | 同步换代码的近似七区多边形；不是论文官方精确边界 |

A=Afrotropics，B=Australasia，C=Indomalaya，D=Nearctic，E=Neotropics，F=Eastern Palearctic，G=Western Palearctic。
**这些是本教学包代码，不是旧1000条BSM报告使用的字母。**
本目录没有改变几何边界、树枝长或存在/缺失值。范围表中`NewGenus_bucki_EX2455_DZUP549431`明确对应短名树的`Neoponera_bucki`。
核对依据是作者两版树全部3067个节点的有序子节点数和枝长一致，该标签位于相同位置；不是仅凭相似名字猜测同物异名。
映射单独保存，原文件不改，manifest记录源文件哈希及转换规则。

树和范围数据来自Dore等（2025），[论文](https://doi.org/10.1038/s41467-025-63709-3)、[作者数据仓库](https://github.com/MaelDore/Ponerinae_Historical_Biogeography)。
作者仓库MIT许可全文保存在[LICENSE-source.txt](LICENSE-source.txt)，署名MaelDore；教学转换保留原署名和许可。
多边形由Natural Earth公开地图及明确划区规则派生，其元数据保留原来源、特殊规则和“非官方边界”标记。

这套文件解决教程的名称/区域代码匹配，不自动复现论文的七时期约束。
不要把本包A–G矩阵与旧字母体系的时期修饰矩阵直接混用。若研究需要那些修饰，必须按同一codebook完整转换并验证。
大型拟合可能耗时；本次只校验这套公开输入，不把此前其他设定的1000条历史冒充新结果。
