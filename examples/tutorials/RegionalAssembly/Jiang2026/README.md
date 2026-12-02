# Jiang 2026：青藏高原动物事件示例

[返回区域资料](../README.md) · [直接操作教程](../../../../docs/tutorials/zh-CN/22-regional-animals.md)

来源：Jiang et al. (2026), *Sources and sinks: Geoclimatic dynamics shaped the assembly of endemic fauna in the world's Third Pole*, PNAS，[DOI](https://doi.org/10.1073/pnas.2602323123)。数据来自用户提供的 `pnas.2602323123.sapp.pdf`，具体为表S16、S17、S18；不复制整份PDF或作者原图。

## 可直接输入

**[jiang-regional-events.csv](jiang-regional-events.csv)**：UTF-8 CSV。选择 `Regional Assembly... > Dated events`，1 Ma格，5格平滑。

- S16：367个本地分化事件。
- S17：191个扩散事件。
- 合计558个源记录ID，展开成1066个地区角色。
- 四个焦点范围：QTP、HDM、HIM、TP。QTP表示HDM/HIM/TP的整体，不能再与子区相加。
- 五个大类标签按原表保留。原始类群/树身份缺失，`clade`留空。

## 原表、变换和核对

| 文件 | 用途 |
| --- | --- |
| [source-S16.csv](source-S16.csv)、[source-S17.csv](source-S17.csv) | 原始表行的数值与地区/路线摘录，未修正原表数字 |
| [reference-S18.csv](reference-S18.csv) | 原文12条平滑曲线的64个时间点，作为外部核对，不参与计算 |
| [source-issues.csv](source-issues.csv) | S16-284、S17-138的中心年龄10.95不在11.76–21.2区间内；可运行输入仅省略中心年龄，保留区间 |
| [source-tables.json](source-tables.json) | 原PDF SHA256、全部源行、异常处理、提取工具与地理转换说明 |

原始ID保留为 `S16-001` 等形式。同一源事件在各地区使用同一ID。仅标QTP的事件不猜子区；集合到集合的路线无法唯一判断时保留 `unresolved`，不均分到地区对。

本章输出及与论文S18的全部差异见[结果记录](../../../../docs/tutorials/results/regional-papers.md)。7条曲线逐点相同，5条仍有差异；不能说整篇论文已复现。

## 不具备的原始数据

本目录不是原始序列、Newick时间树、完整BSM历史、候选节点池或地理预测变量表。原提供的Dataset S1/S2是结果树PDF。S20/S21是残差、S22是模型摘要，不可替代地理因素模型输入。

事实表按原文归属引用，不另行宣称作者原始数据为本项目CC0/GPL资产。下载后保留此来源说明和数据指纹。
