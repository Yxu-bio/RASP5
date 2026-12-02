# 欧洲蝴蝶48种

[数据目录](../README.md) · [BayesTraits教程](../../../docs/tutorials/zh-CN/10-discrete-traits.md)

三套公开来源按物种名配套的教学子集，不代表整个欧洲。表中的国家范围来自专家清单，不是由少量坐标点推导。

| 文件 | 内容 |
| --- | --- |
| reference_MCC_48.tree | 48种时间参考树 |
| posterior_100_48.trees | 配套100棵树 |
| traits_discrete.csv | Overwintering_stage和Univoltine；前者E=卵、L=幼虫、P=蛹、A=成虫 |
| traits_continuous.csv | 雌雄翅长原数值尺度；这里不擅自补充未经核对的单位 |
| ranges_5_countries.csv / area_codebook.csv | 五国分布及代码 |
| taxon_provenance.csv / screening.csv | 性状数据库ID、清单行号和筛选依据 |
| posterior_source_indices.csv | 树抽样索引 |

来源与许可：

- 时间树：Wiemers等，发表于2020年的研究，[Zenodo原数据](https://doi.org/10.5281/zenodo.3531555)，CC BY 4.0。这里按48种剪枝，并抽取100棵。
- 国家清单：Wiemers等（2018），[ZooKeys数据及论文](https://doi.org/10.3897/zookeys.28712)，CC BY 4.0。这里选择五国并编码为存在/缺失。
- 性状：Middleton-Welling等（2020），[Dryad数据](https://doi.org/10.5061/dryad.6m905qfx6)，CC0。保留原数据库标识及数值，整理为CSV。

[CC BY 4.0许可条款](https://creativecommons.org/licenses/by/4.0/)。使用、修改或传播本教学子集时保留以上作者署名、来源及改动说明，不暗示作者认可此教程。
原本地演示的简化底图许可仍待独立核对，因此不随本目录公开；空间演示使用Anolis案例。
