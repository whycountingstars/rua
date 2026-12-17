# B7：真实Pi0.5服务、无损传输与agent交接复核

2026-12-04，已完成。配合[A第七包](../A/plan-20261204-package7.md)，B恢复真实Pi0.5服务并交A做仿真，补无损relay和独立评测审核；B自身0控制动作。固定两个开发任务中hybrid成功2/2、VLA-only成功1/2；唯一双方成功pair控制时延比.75323，**未达到0.1，未证明泛化成功率提升**。A完成后已明确交接，B服务/GPU/relay/隧道全部释放。

## 已交可用服务

模型：`RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT` revision `6222623f635769bfc73c9472e29fab9b7fd8e027`，原RPent `openpi_pytorch`/libero，不是旧JAX服务。复用`/mnt/conda/wangxiaoyu/rua/env`（torch2.7.1、transformers4.57.6、rpent-openpi0.2.2、rpent-rlinf0.3.0），不升级旧环境或替换权重。

204/PCI B2，进程399319，`CUDA_VISIBLE_DEVICES=5`，运行内libcudart核验实际`0000:B2:00.0`、仅一CUDA卡。原始smi启动stdout非零UUID与落盘零UUID不一致，保留历史矛盾，只认PCI核验，不宣称有效UUID绑定。A定位器3D独立，B不停止A进程。

独立`/home/wangxiaoyu/rua/worker_b7/B7_pi05_20261204_r2`，tmux `rua-B7_pi05_20261204_r2`，HTTP远端loopback18927，本机B隧道同端口。服务7200秒硬上限含加载。模型load102.811秒，未用synthetic warmup，保留真实首请求冷耗时。A使用期保留，14:58明确交接后由B精确释放；现在这些端点不再可用。

主权重7,473,091,464字节全SHA `4d9089c941793f170b625c2ed0ac7a3aa09b6f103e52dbbc82e67301529d6683`，metadata全SHA `8eba92f1159903755c6f529320913033a142a691bb148f90a96db0b6b91d6528`，匹配原固定manifest；无源SHA的小文件只校验size，不能称它们全部有独立来源摘要。首轮r1在JuiceFS整文件读取出现EIO、未载模型，失败保留；r2按8MB重开并有限retry完成全SHA后才加载，不绕过完整性。原权重不写入。

完整协议：[交接文档](B7-vla-handoff.md)。`HttpRpcClient`＋`Pi05VLAClient(embodiment='libero')`，healthz是POST `/call` RPC。单环境双HWC uint8 RGB、8维机器人state（xyz/axis-angle/双gripper qpos）、英文任务字符串；客户端自动batch，服务[1,5,7]去batch为float32[5,7]。动作经原环境控制解释，不是世界xyz，5步不是5次模型调用；无reset_session、sessions关闭、options只mode。原生predict客户端120秒timeout，不等于模型取消。

## 真实输入计时

使用已保存真实LIBERO-PRO task0/seed0最初双256 RGB与同步机器人state（[原数据](../../../runs/vla_smoke_20261201_191806/states.json)），不读对象GT位置构造动作。输入主图SHA与A本轮开发baseline初图相同。四次原生RPC全部返回有限float32[5,7]，actions原数组保留；本轮模型eval仍随机，重复输入不要求动作完全相同。末维可能略超[-1,1]（本组约-1.017），按原环境裁剪/控制语义处理，不擅自修改模型，不凭finite/shape批准任务成功。

| 请求 | server模型墙钟，秒 | 本机RPC墙钟，秒 |
| --- | ---: | ---: |
| 首次冷请求 | 2.595 | 7.354 |
| 热1 | .968 | 6.988 |
| 热2 | .953 | 16.517 |
| 热3 | .976 | 11.163 |

模型计时含CUDA同步、原predict动作回CPU，不含HTTP/SSH/排队；RPC含原客户端编码/传输/返回。热样本仅3，不以其p95认证服务SLO；峰值allocated7290.83MiB。网络与A的ONNX取回并发干扰存在，不能把本组直接当之后的公平性能基线。原输入/输出：[B原生请求](../../../runs/B7_real_rpc_20261204_r1/summary.json)，server原记录：[初始记录](../../../deployment/records/B7_initial_20261204/requests.jsonl)。

## 独立无损relay

原18927不改，新增远端/本机18929。B本地收完整原HTTP字节，zlib level3压缩成长度帧，经独立SSH通道转给远端；远端恢复原字节后调用18927，响应同样无损压缩。无JPEG/图像改色/量化/模型参数变化，原native客户端可直接换endpoint。

两次真实请求HTTP524935B→215376B，比例0.41029；本地与远端原HTTP SHA逐条相同（另有health一条），证据[本地relay日志](../../../runs/B7_relay_local_20261204.jsonl)、[远端日志](../../../deployment/records/B7_relay_20261204/relay_requests.jsonl)。两次RPC4.616/3.479秒，server.967/.950秒；时段和网络竞争不同，没有足够配对证明端到端加速比。B阶段“约130KB”估计有误，实值215376B已在requests更正。CPU原字节roundtrip/分段HTTP/损坏与截断拒绝测试通过。

A成对两臂统一18929，以免把传输改动归为hybrid路由收益。B在A独占模型窗口不发预测，只在A明确baseline结束窗口提交这两次；B总预测6次、0动作、0planner/4B调用。A请求单独计入共享server记录；不能把B计时或A全部集成成本当零。终态195模型请求＝B6＋A开发baseline34＋A固定四回合155，server已知模型墙钟合计192.061秒，全部有限[1,5,7]；含baseline3最后一次已推理但动作被丢弃请求。原生predict与relay各自记录，不双计模型调用。加载/驻留/hash/网络/仿真/agent成本不在该模型墙钟内，未定价。[最终账本](../../../runs/B7_accounting_final_20261204.json)。

## 原动作块长度核查

只读取回远端RLinf与RPent源文件，base64保存精确字节、6文件全SHA匹配。原文本方式因CRLF换行校验失败，两个失败目录保留；一次内嵌脚本缩进失败，修正后取回到新目录，未影响模型。

已确认`pi05_libero action_horizon=10`，模型生成完整10步；RPent设置`action_chunk=5`，RLinf output_transform后只返回前5。`num_steps=5`是denoise步数，不是生成长度。最小独立候选是保留horizon10、返回chunk10；20/25需改生成horizon，不是恢复原本被截的25步。未改变运行服务/权重/归一化，未用重复/插值动作伪造长序列。提案与源码入口：[chunk说明](B7-chunk-proposal.md)，本轮A保持5步完成原对照。

## 独立路由与评测复核

B只读调用A接口的四组合反例通过：远处丢失即便有overlap也拒绝交VLA；近处无支持overlap拒绝；近处近期位置＋kinematic overlap仅发agent请求，不报告抓握；重复dispatcher只调用一次，native false回REACQUIRE。[原结果](../../../runs/B7_router_review_20261204/summary.json)。这些是合成契约检查，不是机械臂遮挡分类准确率。

代码审查发现原run_vla仅RPC前检查预算，可能RPC跨截止时间后仍执行5动作，已通过B/requests交A；A增加consume_chunk，在RPC后和逐动作核active request/时间/步数/native success，并回归迟到整块和途中耗尽。B未改A文件。幂等request_id与timeout不重发/弃旧动作是交接条件；离开视野、闭爪、模型口述均不能替代native predicate。

A已报告原端点开发baseline原生成功170步、34RPC、control225.281秒；这属于A实际仿真，仅开发且有ONNX传输竞争，不是B0动作推理结果。后续公平pair正在执行，B只读审查同初图/state/endpoint/预算、全部action与RPC计数、native判分、失败与迟到丢弃；不以0动作或失败提前停止制造收益。

第一组task0已双方原生成功：baseline131步/27RPC/99.985秒，hybrid127步/22RPC/75.312秒（17非VLA动作、1agent交接），ratio .75323。初图/state/预算/端点及动作/RPC/native一致，B独立审查errors为空。task3 hybrid已成功188步/25RPC/94.125秒，baseline仍运行，不能据此先算第二组提升。两hybrid真实事件均为可见预抓取区主动交接，疑似机械臂遮挡分支仅合成支持，不能宣传已有真实视觉遮挡确认。

执行期间7个控制关键文件与输出前主计划SHA一致。最后baseline3源快照中两个非控制文件有字节差异：run_paired仅换行且原AST相同；benchmark_locator除换行还有局部变量l→local_prediction重命名，原AST并不相同，按此特定变量重命名归一化后AST相同。初版B审核异常目录保留，修订目录明列字节/AST差异，不冒称全源不变；该benchmark脚本不在episode控制导入链。

## 四回合独立终态审核

| 固定开发任务 | VLA-only | hybrid |
| --- | --- | --- |
| task0 native success | true | true |
| task0 控制步 / VLA请求 | 131 / 27 | 127 / 22 |
| task0 控制墙钟 | 99.985秒 | 75.312秒 |
| task3 native success | false，预算结束 | true |
| task3 控制步 / VLA请求 | 400 / 81 | 188 / 25 |
| task3 控制墙钟 | 302.125秒 | 94.125秒 |

输出前固定顺序baseline0→hybrid0→hybrid3→baseline3，seed0、600steps/120chunks/300s，主plan SHA `201b12ce58fcba87f1a7962ab7e12bf56d67c36a2edff2040e4dd52ab79f786d`。B核对全部4终态、每pair初图/state、同端点/预算/7控制源SHA、env动作与VLA执行计数、native success与动作日志、幂等交接全部匹配，最终审核errors空。非控制源差异按上节明确保留。

hybrid分别17/66个非VLA步（含确认），4/11次感知，各一次agent交接。baseline3第81次RPC返回跨deadline，5个动作全丢弃、0执行，仍计入请求与耗时；302.125超过300来自等待RPC完成，不是额外控制。hybrid两成功与baseline一成功只描述两个历史开发任务；模型随机/顺序/网络时变，不能当统计显著或新族泛化。只有task0双方成功可报告.75323；不把task3失败302秒当慢成功或算.311加速。所有4回合均保留，无4B/GPT请求，收益不归因4B。

![两个固定开发任务完整对照](../../../runs/B7_final_figures_20261204_v2/paired_control.png)

完整审核：[B最终复核](../../../runs/B7_all_pairs_review_20261204_final/summary.json)、[A原四回合计划](../../../runs/A_hybrid_20261204_paired_v1/plan.json)。图中明确baseline3失败，不能由柱高解释为该任务速度比。控制墙钟不含reset/load/health，冷启动全链0.1更未证明。

## 资源与最终验证

14:58 A明确不再需要任何B请求，B核对PID399319与独立b7_serve.py/out argv后SIGTERM；按精确b7_relay.py remote argv结束relay，再关闭本机18927/18929两个通道。15:00:58上海时间probe确认204/B2回1MiB/0%，compute为空、无tmux/精确任务脚本，本机B相关Python/SSH和18927/18929监听为空。A3D不干预，也不把此时空闲当未来长期资源保证。证据[远程终态](../../../runs/B7_final_probe_20261204/remote204.txt)。

最终完整服务/relay请求日志、ready/设备/校验在[归档目录](../../../deployment/records/B7_final_20261204/ready.json)，r1 EIO在[失败console](../../../deployment/records/B7_failed_r1_20261204/console.log)。结束本机旧隧道时曾输出之前健康探测连接拒绝的线程日志，服务未ready时的失败不改写为成功；通道现已退出。精确stop脚本内嵌NUL转义自检发现后改bytes([0])，实际停止成功，不调用旧通用stop。

原生客户端batch/timeout/5×7测试1项、无损relay/损坏截断测试2项、独立路由4case通过；worker_b Ruff/compileall和10个B7源码AST检查通过。评测脚本初审非控制AST差异后作明确变量重命名核验，初审产物保留。已实际查看最终图，报告/协议/状态链接最终检查通过。无训练、无A文件修改、无权重覆盖。

后续建议保留当前5步结果，独立10步候选另做同初态/同总步数预算验收；真实机械臂遮挡分支和更多独立任务族仍需实测。B协议与数据已交A汇总公共索引，无需用户逐步确认。
