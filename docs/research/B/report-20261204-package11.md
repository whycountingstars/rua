# B11：角色补强与独立LoRA合并对照

2026-12-04，配合[A第十一包](../A/plan-20261204-package11.md)，本包完整交付。新角色warm-start候选在新test与历史回归均退步，拒绝采用；固定B10的独立内存合并在旧32条保留全部输出，节点模型总墙钟比.92135，只是有限部署工程证据。100步训练与634推理完整保留，GPU已释放，0机器人动作；B10候选/原权重/旧环境保持。

## 输出前冻结

有效数据是A的`A_entity_20261204_package11_data_v3`；首data/v2生成唯一性失败的空目录保留。训练400=200条旧训练逐字回放＋200条新角色，验证32；新test64、挑战24，历史113合成＋20任务描述＋32实体回归共165另标historical，不冒称新泛化。新角色八family各25条由明确动作槽位监督，不采用模型答案作标签。挑战改写对应已有六类robosuite环境，不算24个新环境。

[B训练包](../../../runs/B11_training_bundle_20261204/plan.json)仅train/validation/精简plan，去掉test/challenge对象模板与评分SHA；模型/训练器不接收scoring。A原plan SHA `0336aa4d9d3a77a5571211cf3b98987bef616a0bea22d88233bb88334b6176b8`。[B独立数据核验](../../../runs/B11_data_audit_20261204.json)检查400唯一ID/指令、200旧回放、train/val原SHA、输入/assistant目标隔离、新eval253输入和旧merge32输入完整性。

[冻结新评估与merge计划](../../../runs/B11_frozen_plans_20261204/receipt.json)在候选输出前保存。所有模型请求保持原ENTITY_SYSTEM、完整JSON targets列表、max96/temp0，同原Torch/BF16/SDPA，评分文件只在推理后离线读取；新test/挑战用严格字面，历史bench/实体按其提前冻结profile单列。

## 继续训练与配对

现场[200 probe](../../../runs/B11_initial_probe200_20261204.json)七张2080Ti空闲，B只新guard认领PCI1A并runtime复核，A无远程预留。独立worker_b11/tmux，训练1800秒内边界、总job3600秒上限。不能据旧B10 probe认领，也不将2080Ti与3090比较当训练收益。

从B10完整SHA `e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5`加载手写LoRA，恢复后才创建优化器，继续100步、400条恰好一遍；r8/alpha16/dropout0、末8语言层、lr5e-5、batch1/累积4、seq256、seed20261204，基座冻结且排除vision。assistant JSON+EOS监督、system/user遮罩，固定末step100，不据val/test换checkpoint。

[源码快照](../../../runs/B11_source_snapshot_20261204/manifest.json)。B11 adapters独立源自B10；restore只核验参数key/shape后复制，去掉旧实现每次为检查keys而额外复制整个adapter回CPU的步骤，实际恢复时间另记。不改变旧B10源码。训练config中仍保留`b10_adapters.py required`来源说明字符串，启动后未为该说明覆盖活动脚本；本包实际复现使用B11副本。

验证32输入×prior/candidate，候选固定后独立新/历史253输入×2；prior与candidate均启用对应适配器，交替顺序，逐条body SHA/adapter身份/raw/usage/stream/EOS/TTFT/总墙钟/错误完整保存。切换状态`adapter_restore_s`独立于生成`latency_s`；该试验切换不是生产单候选服务的每次开销，亦不能被抹为零。

## 合并速度独立实验

输出前选择**固定B10 adapter＋全部旧32输入**，不按速度/正确样本筛选，不叠加B11训练因子。CPU三项回归已验证float32公式、原基座不变、维度/非有限值拒绝，并构造BF16舍入改变输出的反例。公式为`BF16(float32(W)+(alpha/r)*B@A)`，与原`BF16(Wx)+BF16(scale*B(Ax))`存在舍入/算序差异，不能先验保证token一致。

CPU反例首次写法遗漏实际支路update转BF16的步骤，不能作为真实LowRankLinear反例，A审查指出后保留更正。测试已改直接调用真实layer.forward；固定W=1、A=.003、B=1、rank=alpha=1、BF16输入3，原支路3.015625、合并3.0，另有固定seed多维实际forward反例。仅改本机CPU测试与文档，没有改活动训练或远端条件。

合并只在独立进程内存逐模块进行，保存50个模块的原权重/FP32 delta/合并BF16全tensor SHA、形状、改变元素数、最大delta及舍入误差，合并tensor身份由全部SHA的有序汇总确定。原基座文件不覆盖；不把内存合并写成已导出完整模型文件。

同一模型按交替顺序切换原权重＋启用FP32支路，与合并BF16权重＋禁用支路，共64生成；每次`weight_switch_s`另记，CPU合并/首次加载成本也另记，结束恢复原内存并全tensor SHA核验。所有原响应保留，先判质量再讨论速度；本轮不是完整服务/网络/agent/机器人E2E对照。

## 固定训练与验证结果

[训练终态](../../../runs/B11_train_20261204_r1/complete.json)：100步、400不同样本各一次，处理65843 token、监督3348 token，实际最大长度182；训练746.418秒，初载153.539秒，可训练3809280参数，峰值9279.948MiB，loss/grad全部有限，无OOM/降seq。候选完整SHA `8ba18d3158263e22c4db90f0b2e58f04778fa1946a4dd6f4601f9a4b266e822d`，固定末权重而非验证选择。基座冻结由参数状态/优化器范围约束，不声称训练前后逐tensor完整基座SHA审计。

[验证评分](../../../runs/B11_validation_evaluation_20261204/summary.json) prior29/32→candidate27/32，新增1、丢失3，两方格式32/32。丢失的0002/0003/0010均涉及把teal/purple/orange修饰词归入frame/tool。新训练的低loss没有带来本验证集质量改善；不据结果重训、换检查点或改提示/别名。

节点本地仪器墙钟p50 .765→.722秒、p95 1.152→1.090秒、总25.809→24.859秒，比.96318；总token5309→5305。adapter恢复另计.384/.396秒。64条usage/stream/EOS正常，没有异常或预算截断。上述局部时间略降不能覆盖质量回退，也不是总体费用或端到端加速。

5项CPU回归通过；系统python无ruff的首次检查失败后，改用已有独立.venv的ruff检查通过，没有安装或升级共享依赖。读取不存在的load.json/training_summary.json属于本地检查路径错误；实际加载记录在adapter_config.json、训练摘要在training_complete.json，原运行日志不改。

## 独立新集与历史回归

[原始506响应](../../../runs/B11_eval_20261204_r1/predictions.jsonl)和[B独立评分](../../../runs/B11_eval_evaluation_20261204/summary.json)齐全，无异常/usage缺失/非EOS/截断，所有条件格式正确。候选未改善新角色理解且损伤部分旧能力，**不采用B11候选**；B10原权重保留，但其原有质量限制仍然有效。

| 分组 | prior正确 | candidate正确 | 新增/丢失 | p50秒 prior→candidate | 全量模型时间比 | 总token prior→candidate |
| --- | ---: | ---: | --- | --- | ---: | --- |
| 新test64 | 41/64 | 39/64 | 0/2 | .811→.790 | .9732 | 10741→10732 |
| 新挑战24 | 18/24 | 17/24 | 0/1 | .689→.675 | .9895 | 3887→3885 |
| 历史合成113 | 110/113 | 108/113 | 0/2 | .805→.819 | .9995 | 18797→18798 |
| 历史bench20 | 17/20 | 15/20 | 0/2 | .735→.742 | .9846 | 3186→3181 |
| 历史实体32 | 32/32 | 32/32 | 0/0 | .829→.831 | .9925 | 5215→5215 |

新test为60.94%、挑战70.83%，新/历史共丢7条且新增0，不满足质量要求。历史实体32/32使用提前冻结旧别名，严格字面两方均25/32，不把别名分误作字面全对。各组Wilson描述区间在评分JSON中；模板派生样本并非独立同分布真实任务，不据区间宣称总体显著收益。

全部新增错误：新test0001/0017把blue_brick漏成空集；新挑战0019与历史test0017把round_nut泛化成nut；历史test0087把参照物ramekin多报；历史NutAssemblyRound两描述一条丢round限定、一条漏成空集。保留原响应，不事后把nut增入别名。训练loss低、JSON全对和输出略短均不能代替动作角色/修饰词质量。

[工件本机审计](../../../runs/B11_adapter_20261204/audit.json)确认15,271,475B、100个FP32有限tensor、3809280参数，keys/shape与B10相同，100tensor均有变化、完整SHA与远端一致；A已独立得到相同结果。

## 固定B10合并终态

[合并64原响应](../../../runs/B11_merge_20261204_r1/predictions.jsonl)、[评分](../../../runs/B11_merge_evaluation_20261204/summary.json)与[50模块清单](../../../runs/B11_merge_20261204_r1/merge_manifest.json)齐全。原支路/合并均32/32旧别名正确、严格字面均25/32；32对raw与生成token ID全部相同，格式/EOS/usage正常。这里只证明旧32回归未受损，没有测试合并后的新任务总体质量，不能把CPU反例不存在于本样本解释成数值必等价。

| 节点本地指标 | unmerged | merged |
| --- | ---: | ---: |
| 32次模型墙钟合计 | 24.304秒 | 22.393秒 |
| 模型墙钟p50 / p95 | .771 / .994秒 | .717 / .898秒 |
| 请求到首token p50 | .315秒 | .310秒 |
| 首token后decode p50 | .383秒 | .385秒 |
| 输入 / 输出 / 总token | 4945 / 270 / 5215 | 4945 / 270 / 5215 |
| 试验切换权重合计（另计） | 9.877秒 | 9.987秒 |

全量模型时间比.921348，约7.87%降低；单次交替实验包含首请求，不筛慢样本，没有多次重复估计，不称十倍或机器人E2E收益。首token后decode中位也未改善，不能只凭总比归因全部阶段。切换时间不是生产单候选的逐请求成本；本轮合并构造块45.821秒（包含CPU计算/统计/SHA及tensor传输），独立首次加载70.035秒，均不包含在上述生成计时内，也不称纯CPU微基准。

50模块均有权重变化，共567641044元素；最大delta .001007824、最大BF16舍入误差 .000450686。合并身份`9800858ff6293ac079aff3a599c4e64bcb554d22108b9080a6fa288e9de2b0f3`来自50个合并tensor的完整SHA有序汇总，64行逐行携带同身份；[终态](../../../runs/B11_merge_20261204_r1/complete.json)确认恢复原内存且逐tensor SHA相符。完整合并模型未导出，没有留下在线服务或执行动作。

## 总账、复核与释放

[634总账](../../../runs/B11_final_review_20261204/accounting.json)：99300输入＋5381输出＝104681推理token，缺失/推理异常/非EOS/输出截断全部0。训练65843处理/3348监督token另计；746.418秒训练、模型加载153.539/67.759/70.035秒、634请求仪器墙钟507.528秒、adapter恢复7.255秒、合并权重切换19.865秒、合并构造块45.821秒分别列出。没有新增GPT请求、新权重下载、FLA或机器人动作。token是本机模型序列计数，不当网关计费或全项目成本。

[最终验证](../../../runs/B11_final_review_20261204/validation.json)与[A评分器交叉复核](../../../runs/B11_final_review_20261204/independent_crosscheck.json)：14组条件分数/全部634逐条valid-correct、严格字面/原profile统计一致；三计划body/候选身份/stream/usage通过，400条种子洗牌与实际顺序一致，prior整SHA仍相同。13源码AST通过，5项CPU测试与已有.venv Ruff/编译通过；远端8活动源码全程与启动snapshot SHA一致。报告图已实际查看，全部原响应见[表](../../../runs/B11_final_review_20261204/all_responses.md)与[图](../../../runs/B11_final_review_20261204/comparison.png)。

本机首次系统Python绘图因重复libiomp5md.dll失败，之后交叉检查因validation尚未生成失败，图查看也相应失败；[原部分产物/失败原因](../../../runs/B11_final_review_20261204_failed_omp/failure.json)保留。改用已有隔离.venv后完整成功，无OpenMP强行放行变量、无安装/升级依赖、无模型重跑。最终检查用冻结regression profile核对旧merge，未修改原scoring文件或别名；少量本地路径检查/行长lint错误已修复，不改变模型条件。

[19:38:06上海最终probe](../../../runs/B11_final_remote_probe_20261204.json)：200/PCI1A 1MiB/0%，无compute、tmux或B11精确路径进程；三job均自然退出，训练data仍仅plan/train/validation。随后本机B Python/SSH驻留为空。原依赖/权重/失败保留，资源释放，不新增条件；公共索引与A统一报告由A汇总。
