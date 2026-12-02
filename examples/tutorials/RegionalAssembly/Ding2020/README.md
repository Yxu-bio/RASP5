# Ding2020：西藏—喜马拉雅—横断山植物输入

[完整实跑教程](../../../../docs/tutorials/zh-CN/26-regional-ding2020.md)

来源：Ding, Ree, Spicer & Xing (2020)，[Science论文](https://doi.org/10.1126/science.abb4484)，
[Dryad数据，2020-08-13版本](https://doi.org/10.5061/dryad.k6djh9w3s)。
Dryad发布数据采用CC0，依据其[数据条款](https://datadryad.org/terms)；请引用论文和数据作者。
这里只提供数据输入，不转载论文PDF，也没有把作者分析脚本套成本项目软件许可证。

## 文件

- [clades.csv](clades.csv)：18个类群、端点数、树/矩阵的相对位置及是否纳入。
- [source-manifest.json](source-manifest.json)：54个源文件在原ZIP中的位置及SHA256。
- 每个类群目录：原时间树、`range.csv`、`biome.csv`，逐字节复制，未改名、删物种或修改枝长。

地理列：H横断山、Y喜马拉雅、T高原内部、O其他地区；值为0/1。
生境列：A高寒、a非高寒，可以同时为1。本次地理案例只使用`range.csv`，保留生境数据但未用它筛选或拟合。

Primuloideae含两条负枝长，`clades.csv`标记为不纳入。不要因为它也保存在本目录就把它加进本轮批量计算。
其余17类群共3377物种；不是原文18类群联合生境模型复现。

没有可直接分发的作者后验树集合，本例每类群只用一棵输入树。
原树末端极小年龄差尚未统一，累计地理事件可读，恰好0 Ma的居民数不能当作现生物种数。

输入由`tools/prepare_ding2020_tutorial.py`从已校验的公开包生成，不含运行日志、依赖、缓存或安装包。
