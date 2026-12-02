# corHMM包内Primates示例

[数据目录](../README.md) · [corHMM教程](../../../docs/tutorials/zh-CN/11-corhmm.md)

`tree.nwk`和`traits.csv`是corHMM的`primates`示例数据的文本导出：60末端、58内部节点、一处分叉度大于2的节点、两列性状T1/T2。
不是Primates42脑大小数据，不能把两套表或树混用。
导出仅改变保存形式和列名，不补充观察值，不把未观察组合写成新的末端记录。

原包帮助说明数据来自BayesTraits示例，树枝长已按时间缩放，引用Pagel & Meade（2006），American Naturalist 167:808–825。
包帮助未给出本导出T1/T2的详细生物学释义，教程保持中性名称，不自行解释成社会性或脑大小。

数据随[作者corHMM源包](https://github.com/thej022214/corHMM)分发；包声明GPL (>=2)，本目录保留[GPL-2全文](COPYING)。原始数据与原包作者的引用要求继续适用。
这不是以RASP名义重新声明数据所有权。当前教程实际拟合使用作者版2.10.5，不沿用旧包拟合继续抽历史。
