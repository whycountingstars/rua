# B8：真实4B语义对照与服务器EGL预检

2026-12-04。配合[A第八包](../A/plan-20261204-package8.md)。B已完成真实40次4B对照、服务器EGL预检和资源释放。B仅修改worker_b、B结果与B协作记录；A的benchmark、模型输入和旧环境只读。未验证的同机模型控制闭环单独列为限制。

## 真实4B结果：当前两种协议均拒绝部署

固定20条白名单输入，各做full/compact一次，共40次真实Coder4B推理。A/B独立评分一致。输入是指令和已有检测摘要，未传RGB、状态真值或评分标签；不是像素定位、控制回合或完整benchmark。

| 指标 | full JSON | compact |
|---|---:|---:|
| 请求完整/推理异常 | 20/0 | 20/0 |
| 严格格式正确 | 20/20 | 7/20 |
| route正确 | 14/20 | 4/20 |
| targets完整正确 | 16/20 | 5/20 |
| 联合语义正确 | 10/20 | 2/20 |
| 请求总时延p50 / p95 | 3.134 / 3.603 s | 1.407 / 1.657 s |
| 首生成token p50 | .586 s | .591 s |
| 首token后解码p50 | 2.505 s | .618 s |
| 输入token | 26592 | 26932 |
| 输出token | 584 | 172 |
| 总token | 27176 | 27104 |

两条件请求墙钟总和比为.421688，总token比.997351。compact丢掉8个原正确答案、无新增正确；2条两者均正确、10条两者均错。不能把少输出/无推理异常解释成可靠加速或总量降至.1。full本身只有50%联合正确，也不批准接管agent路由。

首对之后19条/条件热请求p50分别3.132/1.372s，首token .585/.583s。首条full总4.659s、首token2.097s。此处仅报告描述统计，20条来自10任务×2 seed，相关样本且已有历史暴露，不构成20个独立任务族。

![语义、时间与完整token](../../../runs/B8_semantic_review_20261204/semantic_comparison.png)

## 协议、输入与计时

输出前冻结[计划](../../../runs/B8_semantic_plan_20261204/plan.json)，输入text_requests.jsonl SHA256为`a51200c0003a258e692fd745a41c1f6ff95dd1ff1c7e5c220b57111ca89c4b85`。双条件使用相同20 payload，仅修改system中输出格式一句：full为route/targets JSON，compact为`route|target1,target2`，空目标`none`；六条route沿用A接口。temperature=0，输出预算192/96，交替条件顺序，无生成后修prompt或格式修复。

B最初草案包含未支持的finish/reacquire/relation，A在推理前指出不匹配，B已改成A六路由/目标列表并重新冻结；未运行原错误草案。A在查看模型输出前另发现book/black_book内部名称问题，追加[评分修订](../../../runs/A_benchmark_20261204_packets_v1/scoring_alias_amendment.json)，不改输入/原标签。报告同时保留严格原标签和别名归一化，实际都是10/20与2/20，因为书本响应漏掉目标，别名未改变分数。

运行节点207、显式PCI04、RTX3090，独立`rua-B8_semantic_20261204_r1`会话/1800s上限；BF16/SDPA，无训练。加载72.115s，loading_info无缺失/多余/不匹配权重。40/40完整、generated_ids与streamed_ids一致、无输出上限命中，模型自然退出。

计时为同节点同步仪器化墙钟，记录预处理、传输、首生成token、首token后解码与请求总量。首token包含prefill及第一生成步，**没有独立纯prefill计时**。token同步仪器有额外开销；不代表普通非仪器服务延时，也不含SSH/agent调度/机器人执行。模型加载、依赖安装、上传和失败不能从全链成本中抹去；未进行GPT基线、费用或端到端成功速度对照。

原console首行明确提示fast path缺少所需库，回退torch implementation，指向flash-linear-attention与causal-conv1d。当前只证明使用慢路径，未隔离量化其影响，不能把3.134s当作4B硬件下限或声称换kernel已经加速。按A要求本轮不改coder-env、不追加编译或模型试验。

## 错误与证据

compact真实输出含`direct_vla,[]`、仅`plan_sequence`漏目标、`plan_sequence|alphabet_soup|tomato_sauce|basket`错误分隔、把basket列为搬运目标等；不做宽松补全来提高分数。full也有路线误判、空目标和把容器作为目标的问题。结果仅否定本轮权重+提示+短协议组合，不据此归因所有4B或GRPO。

终态A复审发现共同审查遗漏：compact_system只替换输出句，但后文仍有“for a drawer or stove action alone use []”，与compact空目标`none`冲突。B确认原冻结prompt确有该冲突；不回改请求/响应/分数。本轮compact失败不能全部归因模型或短协议本身，当前组合仍拒绝部署；full50%的事实不变。下一轮先统一所有表示约定再冻结，不用已看20条充当新泛化集。

- [全部原响应及计时](../../../runs/B8_semantic_20261204_final/predictions.jsonl)，SHA256 `04d3a48e1fe8f3db3e2270821e40fe7519095587ea893208a0692dc872e1fa2d`。
- [B独立评分](../../../runs/B8_semantic_evaluation_20261204/summary.json)、[A独立评分](../../../runs/A_benchmark_20261204_semantic_review_v1/summary.json)。
- [40响应逐例表](../../../runs/B8_semantic_review_20261204/responses.md)、[冷热/完整usage](../../../runs/B8_semantic_review_20261204/review.json)。全部53524输入+756输出=54280 token，usage缺失0。
- [交A统一接口预测](../../../runs/B8_semantic_evaluation_20261204/predictions_for_A.jsonl)。评分标签只由离线评分器读取。

## 服务器仿真：真实EGL预检通过

语义实验先完成，原因是远端安装/传输慢；与原计划先sim后模型的顺序不同，不能把两个独立阶段写成同机控制回路。A最新要求不再追加模型请求，B聚焦EGL和资源收尾。

共享环境未升级。远端原env为NumPy2.4.6/MuJoCo2.3.7、缺robosuite/liberopro/bddl等；网络pip源失败、SCI_NET+pypi连接重置、工作站连接拒绝均保留历史。改为本机下载Linux cp311 wheels与官方robosuite1.5.2通用wheel，离线提取到独立`/home/wangxiaoyu/rua/worker_b8/sim_deps`，NumPy1.26.4/MuJoCo3.3.0。没有将Windows原生wheel当作Linux库。

LIBERO-PRO源码/BDDL/init及task0资产1651文件、17块42,247,099字节，远端逐文件SHA通过。[资产清单](../../../runs/B8_sim_package_20261204/files.json)。隔离依赖29块60,796,816字节全部SHA通过，另补Panda夹爪及XML69文件753,886字节。living_room资产由独立overlay链接，未改本机external。初次导入因缺future失败，[原日志](../../../runs/B8_sim_check_20261204_r1.json)保留；后续以独立纯Python补包修复。

真实sim r1在env_wrapper顶层matplotlib.cm导入失败，未执行reset，不是EGL失败；[结果](../../../runs/B8_sim_20261204_r1/result.json)保留。补官方Linux matplotlib3.10.8及依赖共7块16,924,274字节、SHA全过，不用假模块、不改A external，亦未采用A提供的可选lazy-import补丁。

**r2真实EGL预检通过**：[完整结果](../../../runs/B8_sim_20261204_r2/result.json)、[控制台](../../../runs/B8_sim_20261204_r2/console.log)。207 runtime PCI `0000:04:00.0`，GL vendor NVIDIA Corporation、renderer NVIDIA GeForce RTX3090/PCIe/SSE2、OpenGL4.6/NVIDIA595.84，已排除仅配置EGL但未渲染的情况。

object_swap/task0/seed0初始化，reset+初态设置15.279s；双256×256×3 RGB标准差38.09/63.37、双256×256×1深度全部有限。执行`[.05,0,0,0,0,0,-1]`一动作，墙钟5.360s，sim time从0推进到.050s，EEF x变化约.000225m。native_success=false，未测完整任务成功或稳定控制速度。首次动作含冷启动开销，不能把5.36s外推稳定步频；本轮没有为改善数字追加热动作。

已实看[agentview](../../../runs/B8_sim_20261204_r2/agentview_image.png)和[wrist](../../../runs/B8_sim_20261204_r2/robot0_eye_in_hand_image.png)，均为真实机器人/物体场景；像素SHA与result逐项核验。只取日志和两张小结果图回本机，未进行大图RPC往返。

同节点分阶段模型和仿真均可运行，但**未验证sim→loopback模型→动作闭环、模型与仿真并存显存或网络节省**。按A终态要求不再追加模型请求，保留这些未测项；不能仅据同节点目录/两个独立阶段称同机闭环完成。[运行入口](../../../deployment/worker_b/B8-README.md)可供下一包基于合格模型继续。

## 验证与资源交接

2026-12-04 16:33:40上海时间[最终远端probe](../../../runs/B8_final_remote_probe_20261204.json)：207/PCI04显存1MiB、利用率0%，无compute app、无tmux、B8精确路径Python进程为空；语义和sim作业均自然退出。没有模型服务/隧道驻留，本机B8工具退出后无B Python/SSH匹配进程。未停止其他人的进程，独立资产/日志保留复现。

已执行B8源码Ruff、compileall、严格协议测试、源AST（含probe内嵌Python）、冻结输入SHA、全部40请求ID/usage/总token和文档相对链接检查；最终清单[validation](../../../runs/B8_final_validation_20261204.json)。原联网安装、初probe、future和matplotlib失败均保留，不把失败算0成本。B的详细维护记录与交A信息见[maintence](maintence.md)和[requests](../../../coordination/B/requests.md)。公共索引由A汇总。
