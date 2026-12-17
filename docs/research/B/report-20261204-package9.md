# B9：语义职责、输入压缩与隔离FLA后端

2026-12-04，配合[A第九包](../A/plan-20261204-package9.md)。B已完成268次真实4B请求、隔离后端对照、全账本和资源释放；A负责冻结输入、评分与规则agent。当前所有候选均未批准接入机器人动作。

## 原后端：协议消融与新任务screening均未通过

旧20条开发输入三个条件共60次，12个screen任务两个条件共24次，全部真实生成/无推理异常/无usage缺失。输出统一完整JSON、temperature0、192token预算；修改提示与输入压缩是独立条件，原prompt/预测不回改。原original_full20条与B8 full逐字一致，不能据重复性解释正确。

| 数据与条件 | 格式 | route | 全部目标 | 联合正确 | 输入token | 输出token | 总token |
|---|---:|---:|---:|---:|---:|---:|---:|
| 开发 original_full |20/20|14/20|16/20|10/20|26592|584|27176|
| 开发 policy_full |18/20|10/20|18/20|10/20|30412|560|30972|
| 开发 policy_compact_input |19/20|9/20|19/20|9/20|18158|552|18710|
| screen policy_full |10/12|3/12|8/12|3/12|18648|363|19011|
| screen policy_compact_input |10/12|4/12|9/12|3/12|11057|375|11432|

输入压缩仅将框坐标取1px/置信度取.01，保留相机、类别、数量、顺序与anchor；没有删除失败样本。新POLICY改善目标列表，但route与格式退化；不能说修复已成功，三条件均不接入动作。screen12任务9项有历史视觉训练暴露，且都属于LIBERO-PRO同家族，不代表真实世界或跨平台泛化。

开发请求总墙钟original60.151s、policy58.313s、压缩55.104s，同policy比.94497；screen36.308→34.920s，比.96177。开发p50分别3.282/2.883/2.759s，首token .614/.663/.527s。输出格式保持不变、输入量减少，但仍未实现语义保持或.1总token/完整任务成本目标。

原84请求总输入104867、输出2434、总token107301，缺失0。计时来自原同步streamer，纯prefill未独立隔离、没有GPT调用、没有机器人动作或完整任务成功测量。

证据：[开发原始输出](../../../runs/B9_semantic_original_20261204_r1/predictions.jsonl)、[开发B评分](../../../runs/B9_semantic_original_evaluation_20261204/summary.json)、[screen原始输出](../../../runs/B9_screen_original_20261204_r1/predictions.jsonl)、[screenB评分](../../../runs/B9_screen_original_evaluation_20261204/summary.json)。A独立逐项评分一致，见[A复核](../../../runs/A_semantic_20261204_package9_review_v1)。

## 冻结与隔离

[B冻结输入](../../../runs/B9_frozen_plans_20261204/receipt.json)：开发60 SHA `33af2179639fb01715e9777eee59d5d06c9ebf0ed16af2f3e59fd22d945db7a3`；screen24 SHA `3deeaf5a449e244bd323f54babc831f1c602a8924361932825fb8cdbcb513df3`。模型构造器只读jobs，不读评分文件。未知/书本/白黄杯别名由A在输出前冻结，原标签及严格分保留。

207现场仅PCI04 RTX3090、起始1MiB；实际CUDA runtime再次核验PCI。旧coder-env Python3.11.14、torch2.7.1/CUDA12.6、transformers5.3.0、triton3.3.1；无nvcc，torch ABI为TRUE。源码SHA与环境见[只读核查](../../../runs/B9_backend_probe_20261204.json)、[提取源码](../../../runs/B9_backend_source_20261204/environment.json)。旧环境不升级、不改权重。

Qwen3.5的fast-path总提示要求conv_fn、conv_update、chunk、recurrent四函数全存在；各运算实际分别选择可用实现。B将官方FLA0.3.2/fla-core0.3.2/einops0.8.2部署到独立`worker_b9/fla032_deps`，实际chunk/recurrent/FusedRMSNormGated导入可用，conv仍Torch。叫**partial FLA**，不称full-fast。最新FLA0.6.1要求transformers>=5.6.2，未拿它覆盖旧5.3.0。

初次CPU探针主动隐藏CUDA，Transformers可用性检测返回False；取消该探针条件后实际导入三函数通过，[r1](../../../runs/B9_fla_import_20261204.json)/[r2](../../../runs/B9_fla_import_20261204_r2.json)均保留，这不是FLA已安装却永远不可用。

官方conv1d1.5.4发布提供cu12/torch2.7/cp311/x86_64/ABI TRUE wheel，远端直连range返回206、SCI_NET代理连接重置。独立190s下载只取到33,554,432/151,335,834字节后174.289s有界退出，未安装损坏包，不把“无nvcc”误写成绝无可用wheel。[网络探针](../../../runs/B9_conv_network_20261204.json)、[失败证据](../../../runs/B9_conv_status_20261204_r3.json)。A要求不因151MB阻塞当前实验，本轮不反复下载。

## partial FLA冷缓存：首条截断，整体变慢

原84先终态，再运行同60jobs的partial FLA，60/60调用完成/无异常，不代表答案有效。首请求98.757s、后两条30.276/22.301s含Triton JIT，后续新长度再次编译，不能简单去掉首3条就叫完全热态。首请求实际遇90s max_time，仅生成一个左花括号/token90、无EOS；非输出预算命中，保留为错误并计入20分母。[冷审计](../../../runs/B9_fla_cold_audit_20261204.json)。

| 冷partial条件 | 联合正确 | 原后端 | 冷墙钟总比 | 原响应逐字相同 |
|---|---:|---:|---:|---:|
| original_full |8/20|10/20|4.166|18/20|
| policy_full |9/20|10/20|4.075|15/20|
| policy_compact_input |9/20|9/20|3.383|15/20|

全部冷墙钟674.592s，75162输入+1657输出=76819token；没有删除编译慢样本。除首条截断外仍有输出差异，不能把后端当作纯时间变化。当前未证明整体加速。runner的warm字段仅表示序号>=3，正确解释是post_initial_group，不是真正JIT全部预热。[冷原响应](../../../runs/B9_semantic_fla_20261204_r1/predictions.jsonl)、[评分](../../../runs/B9_semantic_fla_cold_evaluation_20261204/summary.json)、[逐输入配对](../../../runs/B9_backend_cold_comparison_20261204/summary.json)。A独立复核一致。

## 指令一次提取：Coder与基础模型对照

A另冻结targets_only32条（旧20＋screen12），只给原指令，模型仅输出搬动物体列表，固定规则agent负责route；这属于职责/输入/输出同时变化的组合，不是原路线任务的单因素加速，也非视觉理解。B收到时partial60已启动，按约自然终态后再串行原后端32，prompt不改、0动作。entities计划SHA `29caa66a6915997768a8b19ea2acca5a1150356131689c1630f7c8efaa0149dc`。

Coder32完整：开发18/20格式/目标/联合正确，新screen格式12/12、目标/联合10/12；规则route分别18/20和12/12。中位1.046/1.279s；输入3088+1857=4945、输出158+110=268，总5213token，usage缺失0，全部EOS正常。不是逐帧视觉理解、实例消歧、物理执行或总体90%保证。新screen10/12仍不足以批准动作。

[Coder原输出](../../../runs/B9_entities_coder_20261204_r1/predictions.jsonl)、[B独立评分](../../../runs/B9_entities_coder_evaluation_20261204/summary.json)。A追加复用已有`checkpoints/B2_qwen35_4b`基础Qwen3.5-4B同32原后端，现有两权重分片/index738keys可读，不重新下载。[现场核查](../../../runs/B9_base_probe_20261204.json)。为控制权重因素，两者显式共享Coder processor/template/generation_config，EOS `[248046,248044]`，tokenizer.json/tokenizer_config/chat_template三个SHA完全相同：[兼容证据](../../../runs/B9_tokenizer_controls_20261204.json)。所有实际控制SHA、模型路径与加载keys记入各run/load.json，不能无记录沿用不同stop。

基础模型32已完成：dev18/20、screen10/12，32条raw及generated IDs与Coder全部一致，总token同为5213，没有观察到换权重收益，也不能由相同答案推断权重相同或GRPO因果。基础模型加载108.317s，keys检查无缺失/多余/不匹配。dev/screen请求墙钟21.746/13.920s，合计对Coder比.98081，样本时延差异不作因果收益。

[base原输出](../../../runs/B9_entities_base_20261204_r1/predictions.jsonl)、[B评分](../../../runs/B9_entities_base_evaluation_20261204/summary.json)、[权重候选输出配对](../../../runs/B9_entities_model_comparison_20261204/summary.json)。Coder的4个错误：两条`akita black bowl`含空格未遵循下划线协议，两条把双色杯拆成white_mug/yellow_mug；基础模型完全复现。不能仅放宽评分后声称模型本身已修复。

## partial FLA缓存重放：局部更快，全量仍变慢

最后完整60重放已终态，初条18.992s、后两条6.605/6.288s，已有磁盘缓存也有新进程/首次使用开销，不称全部纯热态。所有请求保留，不按速度阈值删除，未追加fullconv下载或其他条件。

| 缓存partial条件 | 联合正确 | 对原全量墙钟比 | 成对时延比中位 | 原响应相同 |
|---|---:|---:|---:|---:|
| original_full |9/20|1.4753|.9544|19/20|
| policy_full |9/20|1.4467|.9272|15/20|
| policy_compact_input |9/20|1.3164|.8392|15/20|

全60缓存重放245.643s、75162输入+1687输出=76849token，EOS全正常。部分请求的中位配对比小于1，不抵消全量首次使用成本，不能称当前方案整体加速或保持语义可靠性。原完整后端dev10/10/9与缓存9/9/9（每项20）仍不足门槛，浮点/运算实现变化会改变确定性生成，不能只比较速度。

[缓存原响应](../../../runs/B9_semantic_fla_cached_20261204_r2/predictions.jsonl)、[评分](../../../runs/B9_semantic_fla_cached_evaluation_20261204/summary.json)、[逐输入配对](../../../runs/B9_backend_cached_comparison_20261204/summary.json)。本轮没有改无仪器计时条件，没有纯prefill/GPT/真实任务对照，不把同步streamer结果称普通服务性能。

## 完整账本、验证与释放

[全账本](../../../runs/B9_final_review_20261204/accounting.json)：268请求=原dev60＋screen24＋FLA冷60＋Coder32＋base32＋FLA缓存60；265081输入+6314输出=271395token，usage缺失0。全部六job自然终态，推理异常0、输出预算命中0；首冷时间截断1条仍计成本/分母。加载合计147.380s、请求仪器墙钟1237.063s；未包含安装/依赖下载/SSH/agent操作，不能作为完整费用或端到端总成本。GPT请求0、训练0、机器人动作0。

![质量与完整成本](../../../runs/B9_final_review_20261204/comparison.png)

已实看结果图，标注entity职责变化与当前不批准部署。[268原响应索引表](../../../runs/B9_final_review_20261204/all_responses.md)保留每条内容。原/新两个runner快照分别在B9_source_snapshot_20261204与_r2；增加model/controls记录发生在冷job终态后，没有运行中覆盖脚本。旧coder/VLA env和原权重未升级，FLA只有独立PYTHONPATH覆盖，conv部分文件未安装。

2026-12-04 **17:21:37上海时间**[最终远端probe](../../../runs/B9_final_remote_probe_20261204.json)：207/PCI04显存1MiB/0%，无compute app、无tmux、B9精确路径进程为空。无新服务/隧道，本机B工具亦退出，未停止其他用户进程；个人隔离依赖/缓存/全部失败保留，不预留GPU。

Ruff、compileall、18份B9源码AST、全部268输入body/plan SHA与生成/stream IDs/完整usage、四组最终评分器重新计分、文档链接均通过。[最终验证](../../../runs/B9_final_review_20261204/validation.json)，复跑见[B9入口](../../../deployment/worker_b/B9-README.md)。A/B独立评分、后端/权重条件复核通过后由A汇总公共索引，B不覆盖A文件。
