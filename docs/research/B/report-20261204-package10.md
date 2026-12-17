# B10：有限实体LoRA与新任务指令配对

2026-12-04。配合[A第十包](../A/plan-20261204-package10.md)。B已完成固定100步实体LoRA、438次配对推理、适配器取回/校验和资源释放。合成新test改善至110/113，benchmark仅17/20，当前不批准动作，也未实现时延或总token下降。A负责数据和本机第二任务家族预检。

## 冻结条件与隔离

有效数据为`runs/A_entity_20261204_package10_data_v2`；首版生成失败目录保留、不使用。464训练、54验证、113合成新test，另有20个benchmark指令（robosuite原生6环境各2条＋LIBERO90 8任务）。这些是文本实体提取，不输出路线、位置、实例身份或任务完成。robosuite原生与LIBERO共享物理后端，不是两个独立仿真平台。

[B训练包](../../../runs/B10_training_bundle_20261204/plan.json)只有train/validation与精简固定训练plan，去掉test对象/模板/评分metadata；test输入与所有scoring文件未上传trainer。测试输入冻结在[B评估计划](../../../runs/B10_frozen_eval_20261204/receipt.json)，候选权重固定后才独立推理。原plan SHA `384a908e9b527dd22d479218babe6be20e9d0f0e20b90a8f532f67d5dd28216a`。

[独立数据审计](../../../runs/B10_data_audit_20261204.json)：train/validation指令精确去重、模板和搬动物体词组无交集，assistant监督与targets一致，system SHA一致；模型输入只取system/user，不含assistant目标。合成数据的结构泛化不等于现实任务成功，仍须分颜色/多物体/未知类别和benchmark报告。

## 资源与实现

现场207/204无可见GPU，记录于[B初probe](../../../runs/B10_initial_probe_20261204.json)与[204](../../../runs/B10_initial_probe204_20261204.json)。[200现场](../../../runs/B10_initial_probe200_20261204.json)可见7张空闲11264MiB RTX2080Ti；B只guard认领PCI1A，显式CUDA_VISIBLE_DEVICES后runtime再次核验PCI，不按旧index或UUID认领。A没有远程占用，本机仿真A独占。

旧torch2.7.1/CUDA12.6、transformers5.3.0/coder-env只读，PEFT/bitsandbytes未安装。本轮复用既有手写LowRankLinear的独立B副本，[来源SHA](../../../runs/B10_source_provenance_20261204.json)保留，排除vision、只在最后8个language层的实际投影模块挂LoRA，模块表/可训练参数由运行时记录。该格式不是PEFT adapter，须用[b10_adapters.py](../../../deployment/worker_b/b10_adapters.py)恢复。没有升级旧环境、没有FLA、没有下载新模型。

BF16/SDPA、r8/alpha16/dropout0、lr1e-4、batch1/累积4、seq256、seed20261204，固定100 optimizer步末权重为唯一候选，训练内1800s上限、独立job3600s容纳验证。最多400微批次，首epoch按seed洗牌464训练行，只用400条，不把整个训练集写成已遍历。若上下文超限直接失败，不截断困难答案；若OOM按实记录，不盲重复。

system/user前缀labels全-100，仅assistant JSON+聊天EOS监督；两项CPU回归实际验证标签变化不改变输入、监督遮罩、长度拒绝，以及LoRA零初始化/基座冻结/开关。首次测试因本机缺transformers导入失败，随后将batch构造与模型依赖解耦后通过，未为测试安装本机依赖。test标签不参与checkpoint选择。

[运行源码快照](../../../runs/B10_source_snapshot_20261204/manifest.json)。候选100步保存后从磁盘重载并逐tensor比较；baseline通过同模型禁用LoRA得到，candidate启用同adapter，固定模板/EOS/max96/temperature0/同PCI/同仪器化计时。先验证54×2，独立eval再测test113＋bench20；A在输出前又冻结历史32回归作为独立组，不当新test、不选ckpt。新建不覆盖原计划的evaluation_with_regression_plan共165×2，合计438请求若完整才报告完整配对。推理异常/截断/usage缺失单列，不当0成本。纯prefill尚未独立隔离，TTFT含首生成步，不是普通服务或完整具身任务时延。

## 当前阶段

`B10_train_20261204_r1`已自然完成100步及验证108生成，训练668.427s、初载176.384s、总job936.505s，seq256未降低、无OOM/非有限梯度。可训练3,809,280参数，训练峰值9259.645MiB。最后step100 loss .0000612仅训练诊断，未据此选择其他权重。实际400微批次/464可用训练行，不声称全数据完整epoch。

固定适配器SHA `e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5`，15,271,475字节；远端保存后已重载核验tensor一致，本机[adapter_final.pt](../../../runs/B10_adapter_20261204/adapter_final.pt)完整取回并与远端整SHA一致。[训练/验证原证据](../../../runs/B10_train_20261204_r1/complete.json)、[模块表](../../../runs/B10_train_20261204_r1/adapter_config.json)。

验证集实体完整正确从48/54→54/54，新增6条、丢失0，格式双方54/54。基线/适配器p50 .761/.807s，请求总43.254/44.838s，总token8755/8762；没有验证推理时延或总token收益。全108条无推理异常/截断/usage缺失。该组是冻结合成验证，不替代新test/任务成功。[独立B评分](../../../runs/B10_validation_evaluation_20261204/summary.json)。

A独立核验采样和监督token一致：400个不同训练行、64836处理token/3496监督token、实际最大175token，50个语言投影模块；seq256是上限，没有填充到256或降低条件。验证日志未逐行存body SHA、开关/adapter SHA，需凭冻结输入+源码+顺序核验；验证顺序固定baseline后adapter，第一条基线含冷启动。训练optimizer只含LoRA且基座requires_grad=False，但没有全基座tensor训练前后整SHA审计，不能把代码约束写成已执行该审计。独立test/bench/历史eval已补逐行body SHA和adapter开关/SHA并交替顺序。

候选固定之后才独立上传无标签165输入，`B10_eval_20261204_r1`同200/1A完整330/330自然终态，baseline/adapter交替、逐请求body SHA/adapter开关/SHA全匹配。

## 新集终态：质量改善，benchmark仍未过门槛

| 分组 | baseline实体完整正确 | step100 adapter | 新增/丢失正确 | adapter p50 | 同组请求总时延比 |
|---|---:|---:|---:|---:|---:|
| 合成validation |48/54|54/54|+6/0|.807s|1.0366|
| 合成test |71/113|110/113|+39/0|.735s|1.0178|
| 新benchmark指令 |15/20|17/20|+2/0|.717s|1.0801|
| 历史32回归（既有别名） |28/32|32/32|+4/0|.793s|1.0712|

合成test97.35%，描述性Wilson95%区间92.48%～99.09%，仅对这组生成器样本；共享模板/短语的相关性不允许据该区间推断现实总体。新benchmark85%（描述区间63.96%～94.76%），其中LIBERO90双方8/8，robosuite原生从7/12→9/12；未达到跨任务新benchmark>90%的门槛。14个环境由A真实preflight通过，也不是模型完成了这些任务。没有视觉输入、动作或原生成功评估，不接动作。

benchmark归一化与严格字面分均15→17；历史回归使用输出前冻结的旧别名后28→32，严格字面是23→25，不能把别名处理当成新模型预测的变化。所有438生成均EOS正常、输出预算上限未触发、无推理异常或usage缺失；baseline新test格式107/113、candidate113/113，格式改善仍需与语义错误区分。

剩余6条candidate错误完整保留：test_0003在stove_then_carry漏tool，test_0030/test_0105在stack把jar/ramekin参照物混入；benchmark的Stack两指令多报green_cube、ToolHang_0漏frame和tool。这表明生成模板中高分还不能覆盖物体角色在新的动作表达中的判断，不因高合成分删去这些失败，也不据本轮已看test修改标签/提示或另选checkpoint。

[新集原响应](../../../runs/B10_eval_20261204_r1/predictions.jsonl)、[B评分/置信区间/逐组指标](../../../runs/B10_eval_evaluation_20261204/summary.json)、[逐例错误与配对](../../../runs/B10_eval_evaluation_20261204/details.json)。独立A评分器复核四组8个条件，数字一致；完整scoring SHA保留未变，不追溯修订别名。

![训练诊断、质量与时延](../../../runs/B10_final_review_20261204/comparison.png)

## 全账本与资源收尾

[全账本](../../../runs/B10_final_review_20261204/accounting.json)：438真实推理=验证108＋新test226＋benchmark40＋历史64；68074输入+3841输出=71915token，usage缺失0。两条件各总token35955/35960，没有总量节省。训练额外处理64836token，其中3496是监督token子集，不能两者相加或当作API费用。训练668.427s、初载176.384s、eval另外加载与每次推理墙钟保留在各run；安装、SSH、工件取回和agent开销不当0成本，本轮无GPT调用。

全部物理动作0、位置训练0、FLA新试验0。原权重/env只读，手写LoRA仅个人目录；两个job自然退出，未停止别人的进程。2026-12-04 **18:31:26上海时间**[最终200probe](../../../runs/B10_final_remote_probe_20261204.json)：PCI1A为1MiB/0%，无compute app、无tmux、B10精确路径进程为空，data仍仅plan/train/validation。源脚本/原controls SHA已记录，本机无B Python/SSH残留。

已完成5项CPU训练/评分边界测试、Ruff/compileall、所有B10源码AST、438 suffix/stream/usage、100步有限梯度/样本顺序、adapter形状/有限值/完整SHA、eval330 body SHA及开关/adapter SHA、文档链接核验。图已实看，所有失败和原始输出保留。[最终检查](../../../runs/B10_final_review_20261204/validation.json)、[A评分器/源SHA独立复查](../../../runs/B10_final_review_20261204/independent_crosscheck.json)、[438原响应表](../../../runs/B10_final_review_20261204/all_responses.md)。复跑与格式说明见[B10入口](../../../deployment/worker_b/B10-README.md)，公共索引由A汇总，B不覆盖A目录。
