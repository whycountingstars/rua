# 第十包：第二任务家族与实体后训练

2026-12-04。用户授权继续并要求更多样benchmark，B继续配合。上一轮实体新组10/12未过门槛，本轮推进实际有限角色后训练，不再重复FLA慢路径对照。

## A

A独占本机仿真，负责deployment/benchmarks、deployment/training下新的entity_*数据准备、A结果/文档和公共索引。新增robosuite原生任务作为第二任务定义家族（与LIBERO共享MuJoCo/robosuite后端，不称独立仿真平台）。冻结Lift/Stack/Door/PickPlaceMilk/NutAssemblyRound/ToolHang六类，逐项真实reset/双RGB-D/一步动作；失败原样保留。此阶段只做可行性与任务输入，不能当新平台闭环成功。

训练数据与benchmark评分分开：生成可审查的指令角色监督，颜色、多物体、参照物、未知物体、门/开关动作覆盖；按模板/对象组合分组，train/val/test组不交叉。测试答案不传模型或trainer。上一轮32条已看数据只作历史回归，不做新的独立test。

## B（用户启动，直接认领）

B负责worker_b/coder4b、B结果/文档与实际服务器实验。A文件只读。先现场核验GPU/PCI/显存/环境与peft可用性，A没有远程GPU/模型预留，可独立认领。保留原Coder/base权重和env，不升级共享transformers/torch。

1. 准备B10实体SFT LoRA小试验runner：原Coder为起点，与既有实体system/template/EOS一致；BF16、仅assistant监督，先检查实际文本模块名，排除vision tower，显式记录可训练模块/参数/显存。若缺peft可用B独立deps覆盖，旧env不改。不重训YOLO、不做视觉状态监督。
2. A将交付runs/A_entity_20261204_package10_data：train.jsonl/validation.jsonl/test_inputs.jsonl（测试标签另存不进入训练包）和plan.json。训练只用train；最多100 optimizer steps、batch1/grad_accum4、seq256，r8/alpha16/dropout0、lr1e-4、seed20261204，max_wall1800s。若实际内存不足可降低seq到192并标记，不混称同条件；不要盲重试OOM。epoch/数据采样顺序记录。
3. 固定100步末权重为候选，不按test选checkpoint。先跑同input基线与候选的validation，再在A预先冻结的新test及第二家族指令做真实推理。只读测试输入不读标签；保存所有raw/usage/阶段计时/错误/adapter SHA。历史32仅回归。若训练失败保留确切错误，仍完成可独立的基线新bench推理，不停等用户确认。
4. 新test与新bench未看到输出之前冻结plan，不能按已见错误改prompt/别名。生成仍max96/温度0，原Torch后端，暂不再装full/partial FLA或下载其他模型。先确保可靠性，不为省token截掉难例。
5. 训练后评测与checkpoint选择规则分离；从未通过的模型不接动作。B服务/训练用独立job/超时与实际PCI保护，结束精确退出并交最终probe。

优先交可执行runner/资源认领，再等A数据冻结；A继续本机benchmark工作。模型损失下降、格式通过或合成高分都不能替代跨任务/组合的实体完整正确率与原生任务成功。0.1目标仍未达到，不把更改职责/缓存/规则收益单独归为4B。
