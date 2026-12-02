# 区域组装输入模板

[返回区域资料](../README.md)

模板只有表头，**不是论文原始数据，也不是可直接运行的空分析**。列名、顺序保持不变，保存为UTF-8 CSV，数字使用英文小数点。

| 模板 | 对应入口 | 填表说明 |
| --- | --- | --- |
| [dated-events.csv](dated-events.csv) | Regional Assembly / Dated events | [第22章](../../../../docs/tutorials/zh-CN/22-regional-animals.md) |
| [candidate-nodes.csv](candidate-nodes.csv) | Regional Node Randomization | [第24章](../../../../docs/tutorials/zh-CN/24-regional-node-control.md)，须完整候选池 |
| [node-mapped-events.csv](node-mapped-events.csv) | Regional Node Randomization | 同上；事件与候选节点一一核对 |
| [geographic-predictors.csv](geographic-predictors.csv) | Regional Geographic Predictors | [第25章](../../../../docs/tutorials/zh-CN/25-regional-predictors.md)，一行一个类群×地区 |

软件界面也能导出同样的表头模板。不要用均值补齐未知年龄、用0代替未知路线、用整树枝长替代概率加权的地区谱系时间。
