# PhyloWeave 真实数据目录与筛选记录

日期：2026-10-23。用途：当前 Weave 功能的真实输入集成测试，不是复现原论文结论。

## 已收集并实际运行

**57 个不同类群，来自 2 项研究，共 7,071 条树末端记录。** 这不是 57 项独立研究，也不保证不同数据集之间物种不重复。

目录有 58 个输入版本：56 个动物类群，加上 Cirsium 原始 63 末端版本和明确清理后的 62 末端版本。Cirsium 两个版本只算一个生物学类群；原始版本不满足完整性状匹配要求，未进入拟合。57 个可用版本全部完成测试。

- [逐类群测试表](/E:/RASP/_weave_evidence/real-data-20261021/datasets-tested.csv)：类群名、规模、性状、模型设置、lnL、收敛标记、结果和项目位置。
- [输入清单](/E:/RASP/_weave_evidence/real-data-20261021/catalog.json)：原始文件、转换规则、缺失数据、逐文件 SHA256。
- [来源完整性检查](/E:/RASP/_weave_evidence/real-data-20261021/source-integrity-report.json)：379 个动物源文件、10 个植物源文件及全部 58 个分布矩阵转换检查。
- [测试报告](/E:/RASP/docs/phyloweave-real-data-test-report-20261023.md)。

### 四足动物：56 个类群

来源：Weil 等，*Body size and life history shape the historical biogeography of tetrapods*。[论文](https://www.nature.com/articles/s41559-023-02150-5)，[Figshare 数据，版本 1](https://doi.org/10.6084/m9.figshare.21897003.v1)，[元数据 API](https://api.figshare.com/v2/articles/21897003)。

原数据包含时间树、地理分布和作者编码的性状。使用真实多区域分布文件 `*_geography.data`，没有把性状拟合用的单一区域占位文件 `*_geography1area.data` 当成地理数据。

| 项目 | 本轮采用方式 |
| --- | --- |
| 数据规模 | 56 个类群，7,009 条末端记录；单树 32–491 个末端，5–9 个区域 |
| 性状 | 作者的 BodySize 二态编码 Big/Small；Boidae 另测 LifeHistory |
| 树 | 有作者提供的 `*_tree_final_binary.nwk` 时使用该版本，否则使用 `*_phylogeny.nwk` |
| 标准化 | PHYLIP 转 CSV；保留区域顺序、原编码和物种名；精确匹配，不模糊改名 |
| 枝长 | 原样保留，不重新定年、不缩放 |
| 缺失值 | 不插补；不把不完整性状冒充完整输入 |
| 授权 | 数据元信息标示 CC BY 4.0；本轮没有加入安装包 |

涵盖 Anolis、Boidae、Bovidae、Chamaeleonidae、Cricetidae、Hylidae、Muridae、Primates、Psittacidae、Testudinidae 等。全部 56 个名称及各自实际规模见逐类群测试表。

原 ZIP 为 3,151,824,365 字节。本轮通过 HTTP Range 只读取所需输入及 ZIP 目录，没有下载数 GB 的历史结果。每个选中文件验证 ZIP CRC，并保存本地 SHA256。**未声称验证整个 ZIP 的 MD5**，因为未下载完整 ZIP。

原始下载和校验收据位于：

- [动物输入来源目录](/E:/RASP/_weave_evidence/real-data-20261021/sources/tetrapods)
- [逐文件下载收据](/E:/RASP/_weave_evidence/real-data-20261021/sources/tetrapods/receipt.json)

### Cirsium：一个多状态植物类群

来源：[作者公开仓库](https://github.com/carol-siniscalchi/cirsium)，固定提交 [c925d4af86160064448f794a9715f70b917a2786](https://github.com/carol-siniscalchi/cirsium/tree/c925d4af86160064448f794a9715f70b917a2786)。

使用 `biogeography/new.cirsium.tre`、`biogeography/geo.areas.data`、`traits/traits.csv`。仓库中的原始分析脚本只作为来源记录，未下载后直接执行。

核对发现：原始地理树有 63 个末端，但性状表缺少 `Cirsium_markaguntense`，另有不在这棵树上的 `Cirsium_vulgare`。没有猜测对应关系或补造性状。

1. 保留原始 `Cirsium` 版本，标记 `no_complete_trait`，作为缺失匹配的负例。
2. 单独建立 `Cirsium_matched62`：在任何引擎拟合之前，明确从树和分布表移除 `Cirsium_markaguntense`，忽略树外性状行 `Cirsium_vulgare`。
3. 剪枝保留累计枝长，Newick 用 17 位有效数字写出。两种性状引擎和地理引擎都使用同一个派生树，Weave 不做事后静默剪枝。
4. 使用四状态 `CorollaColor`，8 个区域；另有 8 个完整性状列可供以后扩展。本轮不声称这些未选列都已跑过。

多状态测试设置：phytools ER、corHMM ER 两类隐速率；地理 DEC、include-null、最大范围 3。该组只测试 State × State；当前二态 State × Event 没有被强行套到四态性状上。

没有在该仓库找到明确再分发许可证，本轮只作本地验证，不将其作为随软件分发的示例。

- [植物来源与校验收据](/E:/RASP/_weave_evidence/real-data-20261021/sources/cirsium/receipt.json)
- [明确清理后的输入](/E:/RASP/_weave_evidence/real-data-20261021/prepared/Cirsium_matched62)
- [真实运行结果](/E:/RASP/_weave_evidence/real-data-20261021/Cirsium-multistate/report.json)

## 找到但尚未纳入完整流程的候选

以下是可追溯的候选池，不计入上述 57 类群。网页列出某种文件，不等于已完成逐物种匹配；每项缺口均需先核实，不能自动补造。

| 来源 | 可测试的方向 | 尚需解决的问题 |
| --- | --- | --- |
| [Cryptoblepharus，Dryad](https://doi.org/10.5061/dryad.hf027dp)，[论文](https://pmc.ncbi.nlm.nih.gov/articles/PMC6571479/) | 栖息地特征、跨区域扩散；公开研究数据归档 | 约 309 MB 归档内的树、性状和分布逐物种匹配尚未完成 |
| [Annonaceae，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.2hd8b0s) | 234 种、15 项性状和树，适合多状态/果实性状测试 | 分类名称调整需对齐；尚未验证可直接使用的区域分布矩阵 |
| [Rhacophoridae，论文](https://www.nature.com/articles/s42003-022-03292-1)，[Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.2jm63xsk6) | 生殖方式与生物地理 | Dryad 所列主要是序列归档；需继续核验论文补充材料中的性状、区域和最终树 |
| [Cyrtandra，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.pk0p2ngtf) | 岛屿地理、分散矩阵、BSM 文件 | 独立于地理的性状表尚未确认；目前只能列为地理侧候选 |
| [美洲热带蕨类，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.n02v6wx88) | 56 类群、1,530 种的地理与 BSM 扩展测试 | 独立性状未确认，归档约 2.44 GB，部分原始出现记录有限制；不能另计为 56 个已就绪 Weave 数据集 |
| [全球植物生物地理，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.47d7wm3qp) | 公开示例类群、历史与分析流程 | README 指向示例数据，不能当成全部全球树；独立性状未确认 |
| [大西洋森林植物，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.2fqz612wm) | 1,052 种树及性状表 | 公开的 range-size 数值不是区域占有矩阵；仍缺适合本流程的地理编码 |
| [被子植物性系统，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.s1rn8pk7n) | 大规模性状输入、标签及缺失数据检查 | 尚未确认完整的逐物种树和分布矩阵；区域汇总不能替代物种分布 |
| [岛屿蚂蚁，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.rbnzs7h7v) | 97 种、33 岛、树和形态性状 | 性状主要为连续值；水库形成的近期群落岛屿不自动等同于宏演化地理区域，不应为跑测试随意二值化 |
| [雀形目，Dryad](https://datadryad.org/dataset/doi%3A10.5061/dryad.2vd01gr) | 树、分布及 BioGeoBEARS 输入 | 独立性状及三者的精确对应仍待核验 |
| [Orectolobiformes 作者仓库](https://github.com/Alexis-Marion/Orectolobiformes-Biogeography) | 地理、树及化石相关边界条件 | 独立性状未验证；不能仅凭有化石或范围文件宣称完整适用 |

另检索到 [Meliceae 数据线索](https://datadryad.org/dataset/doi%3A10.5061/dryad.dz08kps7q)，但页面内容本轮未成功核验，仅保留待查链接，不视作已确认数据集。

phytools 的 `anoletree` 和 corHMM 的 `primates` 原生真实示例也通过了性状拟合/随机历史回归；没有另配未经核实的地理数据，因此不计入完整 Weave 的 57 类群。

## 继续收集的准入条件

- 同时具有可对齐的树、真实末端性状和真实地理分布；仅有序列、性状或事件汇总表不够。
- 枝长、地理区域定义、性状编码和数据许可证可解释、可追溯。
- 缺失或同物异名必须显式记录；不自动模糊匹配，不为凑数生成随机生物学标签。
- 原始文件与派生文件分别保存，记录校验值和所有转换。
- 需要地理年代或分层模型的科学解释时，先核验其时间单位，不能把一般枝长自行称作百万年。
