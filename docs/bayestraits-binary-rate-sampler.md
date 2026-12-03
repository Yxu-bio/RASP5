# BayesTraits 二态性状：改进抽样，不更换模型

在单树 BayesTraits 的 **MultiState → MCMC → Rate sampler** 选择 **Mixed-scale (binary only)**。它适合一个二态性状、两个自由转变速率、原生默认先验。最大似然、树集、连续性状、化石约束、自定义先验/命令和多状态模型不在这个选项的范围。旧设置以及未选此项的新分析仍使用 **BayesTraits standard**。两个选项都不合并多条链：结果树展示第一条，另外的链用于检查结果是否稳定。

符合核对条件时，混合尺度和随附的标准抽样器都提供 **Transition rate estimates**（各方向的积分均值和各链保存的均值）及 **Node probability check**（逐节点对照积分与显示值）。树上的节点概率仍来自原生第一条链。为什么两列可能差别很大、哪些情况可用，见[两套真实数据的独立验证](bayestraits-external-validation.md)。

### 实测：灵长类 T1

同一棵 60 个末端的树，同一性状，同一组种子（2611301、2611302、2611303），每链 505 万步、预烧 5 万步，每 1 万步保存一次。沿用官方日志的采样代数，每链 501 行。两个速率各自使用原来的 0 到 100 均匀先验，枝长、根权重、节点定义和命令文件不变。

| 58 个内部节点 | 原版 | 混合尺度 |
| --- | ---: | ---: |
| 链间不一致的节点（split R-hat > 1.05） | 49 | 0 |
| 至少一条链的有效样本数低于 100 的节点 | 54 | 0 |
| 所有节点、所有链中最低的估计有效样本数 | 8.6 | 441.1 |
| 结果树实际展示的第一条链，相对独立积分的最大节点误差 | 5.57 个百分点 | 1.34 个百分点 |
| 节点 85 的状态 1 概率，三条独立链 | 98.20%、99.99%、85.62% | 91.51%、94.11%、92.21% |

节点 85 的独立积分参考值为 **92.63%**。有效样本数估计的是保存的 501 次结果里，有多少相当于相互独立的信息；这里比较的是**相同步数下的抽样质量**，不是声称程序每秒可运行更多步。两个转变速率和对数似然也通过同样的链间和有效样本数检查。同一个新编译程序关闭开关后复现了原版的上述指标。

### 它改了什么

改动的是构造新速率对的步骤，而不是计算树似然、根权重或节点状态的代码。每次按固定概率选择一种走法：两个速率同时在原尺度上作全范围提议（1/8），在对数尺度上独立作全范围提议（1/4），同步放大或缩小（1/4），或在对数尺度上分别作局部移动（3/8）。这样既能在低速率附近细看，又有机会直接到达高速率区域。

原生下限为 1e-8，上限为 100。越界提议记作拒绝，不在边界内反复重抽。原尺度均匀提议无需校正；对数尺度的三种提议向原生接受步骤传入两个速率的 log(新/旧) 之和，以保留原尺度下的目标密度。原始程序和旧结果没有被替换。

### 如何复核

参考值不依赖另一条 MCMC 链。[验证脚本](../tools/check_bayestraits_binary_moves.py) 用二态转移概率的解析式，自末端向根计算似然；按后代集合对应各个原生 AddNode 的条件概率。根的两项权重都是 1（原生 Pis None，不是两个 1/2）。在两个对数速率方向各用 160 点和 240 点积分，并加上将密度还原到原尺度的权重。两次计算的最大节点差小于 0.000001 个百分点；另外在两种引擎的实际样本速率上对照原生日志。此参考计算针对 T1 的模型和数据。

```powershell
python tools/check_empirical_bayestraits.py binary runs/t1-standard --iterations 5050000 --burnin 50000 --frequency 10000
python tools/check_bayestraits_binary_moves.py runs/t1-standard runs/t1-mixed engines/bayestraits/BayesTraitsV5-mixed.exe --same-build-control
python tools/check_bayestraits_sampler_wiring.py
```

使用新目录。第二步写入各链的原生命令、输出以及 `mixing_report.json`；第三步检查界面设置、旧预设、三条链的实际引擎、结果表、拒绝不兼容配置和 stepping-stone 运行。检查相同的命令文件时，原生调用是 `BayesTraitsV5-mixed.exe trait.trees trait.dat --rasp-binary-moves`，并从标准输入传入 `trait.ini`。每条新链在启动时记录实际程序的 SHA-256 和额外命令行参数。`--check-existing` 复核这些记录；无同期程序指纹的旧链不会被归到当前程序。

### 本地构建

本开发版旁路安装了经修改的可执行文件；它不是官方发布物，也没有替换官方二进制或加入发行包。对应的 [BayesTraits 5.0.2 源码](https://github.com/AndrewPMeade/BayesTraits-Release/tree/20e40f395c000fb354672159c0bab1e276df72e9)、[修改补丁](patches/bayestraits-5.0.2-binary-moves.patch)和[构建脚本](../tools/build_bayestraits_binary_moves.ps1)可供检查。Windows 下使用 Rtools45 静态工具链、GSL 和 NLopt，例如：

```powershell
./tools/build_bayestraits_binary_moves.ps1 -SourceCheckout D:/src/BayesTraits-Release -ToolchainBin E:/Rtools/rtools45/x86_64-w64-mingw32.static.posix/bin
```

构建脚本只使用指定提交，不读取检出目录的未提交改动。实测使用的修改版 SHA-256：`CFF248907944EF16F84824387303B0B7991271D49CB26F7D1B56FE15FAF21293`。比较使用的官方 Windows 程序：`CAF64A7979E20B81DB3DBFB603CE3333C0CF8B5620A518EB7629D59350A4F997`。
