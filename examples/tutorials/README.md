# 教程配套输入

[返回完整教程](../../docs/tutorials/zh-CN/README.md)

这里只放教学所需的输入与来源说明，不含引擎、测试日志、缓存、私人数据或安装包。
在GitHub可打开单个文件后下载Raw文件；需要保留整套目录时下载仓库ZIP。不要把网页HTML保存成树或CSV。

| 案例 | 规模 | 用途 | 来源与处理 |
| --- | --- | --- | --- |
| [Anolis36](Anolis36/README.md) | 36物种、4岛、100棵树 | phytools、性状历史、S-DTT、空间数据 | CC0论文数据的教学子集；保留来源索引 |
| [Butterflies48](Butterflies48/README.md) | 48物种、5国、100棵树 | 四状态BayesTraits、树集合 | 多个公开研究按名称配套；不含许可待核底图 |
| [corHMM Primates](corHMM_Primates/README.md) | 60物种、两列性状 | corHMM普通/隐藏/多性状及历史 | GPL包内示例的文本导出，保留包和原始引用 |
| [Ponerinae](Ponerinae/README.md) | 1534物种、7区 | 大树导入、区域映射 | 作者短名树；区域代码和一处矩阵名称显式映射，树不改 |
| [区域组装：植物与动物论文](RegionalAssembly/README.md) | 动物558个原始事件、1066条地区角色；植物2区参考中位数 | 跨类群地区时间曲线、多树流程说明 | 动物SI原表可追溯转换；植物尚缺树/矩阵，参考值不是实跑输入 |

原已随仓库提供的[Psychotria](../../data/benchmarks/psychotria/)与[Primates42](../../data/benchmarks/primate/Trees_States/)仍在原处，不重复复制。
这两套旧示例的独立数据授权和完整原始引用尚待补齐，不把软件许可证自动套用于原始数据。
用户提供的Rosa、Cirsium等数据不在此发布。

每套数据README说明修改、单位和限制。[manifest.json](manifest.json)记录首批数据逐文件SHA256和来源标识；新增区域论文资料使用独立的[paper-data-manifest.json](RegionalAssembly/paper-data-manifest.json)。
CSV的Name和树末端逐字对应；改变名称、区域成员或枝长都应另存并记下理由。
