# 区域组装功能：现成树与分布矩阵清单

更新：2026-11-13。只收集现成输入，不从序列重新建树或定年，不恢复
PhyloWeave 开发。本文是数据准备记录，不是新的分析结果或教程。

**后续范围纠正：** 下列全球数据是软件测试库，不作为随意拼接的地区研究案例。
真实案例改为先定西藏—喜马拉雅—横断山，使用Ding等2020研究的统一地区数据；
用户已提供完整包，18类群输入核验见[专门记录](regional-ding2020-reference.md)。

## 本次完成

- 重新检查已有的56套四足动物数据，共7,009个末端记录。
- 重新检查安乐蜥36种、欧洲蝴蝶48种、猛蚁亚科1,534个末端的参考树与分布表。
- 从 BioGeoBEARS 公开仓库新增下载 Psychotria19 和 Cyrtandra59 两套候选输入。
- 共61套参考树与矩阵通过物种名对应、名称唯一、二值分布、非空分布、
  非根枝长有限且为正的检查；没有多分叉或单子节点。
- 全部参考树的根到末端距离差在 `max(1e-5, 树高 × 1e-5)` 容差内。
  这是数值检查，不代表已核实每套树的定年方法、单位或根的位置。

新下载和本次逐文件核验结果在：

`D:/RASP5-Regional-ReadyData-20261113/`

其中 `input-audit.json` 保存61套数据的绝对路径、物种数、区域列、枝长检查、
树高范围和文件 SHA256。已有数据不重复搬运。本次没有运行模型拟合或随机历史。

## 优先使用的现成数据

| 数据 | 规模 | 现成文件位置 | 用途与注意点 |
| --- | --- | --- | --- |
| 安乐蜥 Anolis36 | 36种、4岛、参考树及100棵树 | `examples/tutorials/Anolis36/` | 小规模全流程、树集合不确定性；冠群约缩放至50Ma，保留作者尺度，不视为独立精确定年 |
| 欧洲蝴蝶 Butterflies48 | 48种、5国、参考树及100棵树 | `examples/tutorials/Butterflies48/` | 多树汇总；国家范围来自专家清单，但现代国界不等同于古地理区域 |
| 四足动物56类群 | 合计7,009个末端 | `D:/RASP5-Tutorial-Data-20261109/02_tetrapods/` | 批量真实数据测试；区域定义因类群而异，不能直接合并数字代码 |
| 猛蚁亚科 Ponerinae | 1,534个末端、7区 | `examples/tutorials/Ponerinae/` | 大树输入及计算负载测试；已有地区字典与一条经过核实的名称映射 |

安乐蜥用 `reference_MCC.tree`、`ranges_4_regions.csv`；蝴蝶用
`reference_MCC_48.tree`、`ranges_5_countries.csv`；猛蚁用 `tree.nwk`、`ranges.csv`。
三者均有 `area_codebook.csv`。表中仓库相对路径以 `E:/RASP` 为根。
两个100棵树集合本次未重新逐树验证；本次核验结果只覆盖参考树。

四足动物每个文件夹均有 `tree.nwk`、`ranges.csv` 和来源说明。可先用：

| 类群目录名 | 末端数 | 区域数 |
| --- | ---: | ---: |
| Pachycephalidae | 32 | 8 |
| Testudinidae | 35 | 8 |
| Cracidae | 39 | 7 |
| Psammophiinae | 39 | 5 |
| Pipridae | 41 | 5 |
| Hynobiidae | 46 | 8 |

这只是优先测试的小数据，不按拟合结果筛选。区域多时状态组合仍然较多，
不能仅凭末端少就保证计算很快；最大范围大小应明确选择并记录。
56类群之间无重复末端名称，但这不自动保证它们的区域定义适合联合分析。

## 新下载的植物候选

位置：`D:/RASP5-Regional-ReadyData-20261113/BioGeoBEARS-public/`。

| 文件对 | 数量 | 当前状态 |
| --- | --- | --- |
| `Psychotria_5.2.newick` + `Psychotria_geog.data` | 19末端、4区 | 输入检查通过；K/O/M/H 对应 Kauai/Oahu/Maui-Nui/Hawaii，字典另存 |
| `Cyrtandra.newick` + `Cyrtandra_geog.data` | 59末端、7区 | 输入检查通过；A–G 地理含义及树的时间单位尚未核实，不用于真实地区联合汇总 |

来源固定为 [BioGeoBEARS 提交 e7813b6](https://github.com/nmatzke/BioGeoBEARS/tree/e7813b628a4885bc8de9ca6f95a0452c406c3160)。
每个下载文件有 `.receipt.json`，记录完整源网址、SHA256、字节数和获取时间。
`Psychotria_5.2_ultrametric.newick` 与普通命名文件字节相同，不计为另一棵独立树。
新增候选数据的原研究数据许可需进一步核对，暂只本地保存，不加入公开分发包。

## 来源与许可

- 四足动物：Weil 等（2023），[论文](https://doi.org/10.1038/s41559-023-02150-5)，
  [Figshare v1](https://doi.org/10.6084/m9.figshare.21897003.v1)，CC BY 4.0。
  本地原输入和提取凭据在
  `_weave_evidence/real-data-20261021/sources/tetrapods/`；旧目录名不代表继续该模块。
  原研究明确按类群分别划分生物地理区域。本地CSV由原分布文件转换，未改变0/1值。
- 安乐蜥：Mahler 等（2013），[Dryad](https://doi.org/10.5061/dryad.9g182)，CC0。
  当前是已有教学子集，保留物种筛选和树抽样索引，不声称完整论文复现。
- 蝴蝶树：Wiemers 等，[Zenodo](https://doi.org/10.5281/zenodo.3531555)，CC BY 4.0；
  分布：[2018年专家清单](https://doi.org/10.3897/zookeys.28712)，CC BY 4.0。
- 猛蚁：[Dore 等（2025）](https://doi.org/10.1038/s41467-025-63709-3)，
  [作者仓库](https://github.com/MaelDore/Ponerinae_Historical_Biogeography)，
  仓库MIT许可原文保存在教学数据目录。名称和区域编码转换规则见原README。

## 跨类群汇总的准入条件

单套树与矩阵配对成功，还不等于多套数据可以直接相加。联合前必须有：

1. 明确的时间单位与现在对应的时间原点；不依据树高猜单位。
2. 明确的共同地区定义；不把不同文件中的同字母或同数字当作同一区域。
3. 无重复类群计数；同一类群的后验树是替代历史，不是额外类群。
4. 保存后的完整重建结果及事件信息；输入检查不替代真实引擎测试。

当前剩余数据准备重点是找到或核实具有共同地区含义的类群组合。
56套数据足以进行各类群流程测试，但其自动区域划分不能靠改列名强行统一；
若地区边界不兼容，另选成套资料，不为此重启上游建树工作。
