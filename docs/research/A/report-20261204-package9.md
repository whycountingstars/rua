# 第九包：4B职责与后端拆分实验

2026-12-04。用户授权继续，B继续配合。A负责协议、任务、评分与独立复核，B负责实际4B请求及隔离后端。当前已接受定位器不重训，未让不可靠语义输出接动作。

## 新任务与观测

在本轮新模型输出前冻结12任务/seed29，四swap套件分别2/3/3/4任务；与第八包10任务的scene_signature没有交集。9任务有历史视觉训练/validation暴露，3任务无匹配历史，全组仅称新语义筛查，不是完全未见视觉泛化。

12/12实际reset、双640RGB-D和一步动作通过，24图支持类别可见选点106/108=98.15%，指令目标类别27/28=96.43%。这不证明同类实例身份或任务成功。spatial_t1腕视角只见另一个碗，spatial_t6单候选也可能未命中目标，说明唯一检测不足以批准接近。所有漏检留在分母，未按输出换任务。

原始模型输入与评分严格分开。黄色白色杯子采用预输出别名yellow_and_white_mug/white_and_yellow_mug=white_yellow_mug，避免强求模型未获知的内部类名；同时保留严格分和目标数量检查。

## 同后端开发60请求

原Coder4B/3090、BF16/SDPA，三条件同JSON字段route/targets、192输出预算、温度0，逐packet顺序轮换。原完整协议与新policy_full仅改system；policy_full与policy_compact_input仅bbox舍入1px/conf到.01，不删候选/类别/anchors/相机。

| 指标 | original_full | policy_full | policy_compact_input |
| --- | ---: | ---: | ---: |
| 有效格式 | 20/20 | 18/20 | 19/20 |
| 路线+全部目标正确 | 10/20 | 10/20 | 9/20 |
| 总token | 27176 | 30972 | 18710 |
| 节点本地p50 | 3.282s | 2.883s | 2.759s |

新policy改善搬动物体提取，但单目标经常误判direct_vla，空间任务误判plan_sequence，甚至将规则编号“6”复制进枚举，整体无改善。压缩相对同policy token比.60409、总墙钟比.94497，却损失1条原正确；相对旧原完整总token比.68848。不能据小token收益批准质量退化方案，尚未达到.1。

## 冻结新screen24请求

同一policy在开发输出前已经冻结，用于12新任务的policy_full/compact配对；运行期间未改提示。两者联合都3/12=25%，格式均10/12，目标列表8/12与9/12；总token19011与11432，节点本地p50 3.001与2.833秒、总墙钟比.96177。两方案均拒绝接入，开发50%不能外推新任务。

上述是指令/检测文本路线分类，不是视觉实例识别或机械臂成功率。原生完整任务回合0。无大模型API对照、费用或端到端十倍声明。

## 职责收窄：Coder和基础4B实测

开发输出显示目标提取较路线更稳，A在查看新screen任何输出前冻结targets_only32请求（旧20开发＋新12screen）。输入只有原指令，输出只含搬动物体短语列表，通用别名映射与agent路线规则提前固定。模型不再输出控制路线、坐标、实例身份或完成状态；这是一项职责/输入/输出组合试验，不能直接和旧全路线任务称单因素同质量提速。

Coder真实32/32请求：开发实体+规则agent组合18/20=90%，新screen10/12=83.33%，仍未超过新组90%门槛。开发两例输出空格分隔的akita black bowl违反冻结格式；新组白黄杯被简化为yellow_mug或额外加入white_mug，不能靠新增别名掩盖错误。

开发token3246、新screen1967，总5213；节点本地p50为1.046/1.279秒。相对旧原完整开发27176token比.11944，旧50%→90%仅该开发组合；新screen1967/19011=.10347，但原新screen路线任务25%和实体+规则83.33%属于不同职责组合，不能当单因素4B提速/十倍视觉理解。总体28/32=87.5%，没有真实总体90%证据，也没有机器人动作。

窄语法规则基线独立实测：旧20中处理10且10正确，新12处理3且3正确，其他转模型/规划器。规则不做视觉识别、不执行动作；其低成本不能归因4B。后续实体实验也只允许离线/只读验证。

新增InstructionEntityCache作为只读建议组件，绑定完整指令、权重清单身份和支持类别；变更失效、格式失败不入缓存、返回副本、LRU有界，任何缓存项actionable=false并要求当前视觉身份，位置/完成状态不缓存。5项回归通过。用Coder实际32响应离线顺序回放，9次命中、23次miss、2格式失败不缓存、组合28/32不变；本次回放实际0模型调用，23只是若按此序列使用缓存的查询数，不是已经测得在线省9调用或10倍收益。

## partial FLA冷运行已完成，缓存重放待验

B只读查明torch2.7.1/CUDA12.6/transformers5.3.0/triton3.3.1，fla/conv/flash_attn缺失，无nvcc。0.6.1 FLA需更高transformers，未升级旧env；独立FLA0.3.2/core/einops导入成功，3个FLA函数可用、conv仍缺，只称partial FLA。接下来同完整60job配对，实际生成成功、冷JIT、质量与耗时均需核验；不能由import成功宣称加速。另有官方conv预编译候选，兼容性/下载仍在核查。

运行中已确认partial首请求98.757秒、只有左花括号，被90秒生成时限截断而非192token预算耗尽。后续新输入长度仍产生约20秒JIT；runner的首3之后warm标记不代表所有形状已预热，A审计明确改称post-initial-group。完整冷编译和失败保留；后续同全量计划新job重放用于评估缓存后表现，不能删除旧慢请求。conv下载在约33.55MB/151MB有界超时，未装完整快速路径，也未改活动依赖目录。

冷60请求已全部终态，A/B评分一致：original_full/policy_full/compact_input联合8/20、9/20、9/20，原后端10/20、10/20、9/20；逐字相同18/20、15/20、15/20。同输入SHA/PCI/版本/计时模式无异常，但完整冷墙钟比4.166、4.075、3.383，当前冷路径没有整体加速。输出变化不能仅解释为时间优化，重放需再次验质量，不只看p50。

同60请求的磁盘缓存重放也已完成：三个条件联合均9/20，逐字相同19/20、15/20、15/20，无EOS截断。全量墙钟比1.475、1.447、1.316，首组之后仍非纯热态；部分中位数变小不能抵消重启/shape初始化尾部开销。此partial FLA部署方式仍拒绝，不能据中位数宣称整体加速或十倍。完整conv未安装，结论不推广其他引擎/完整快速路径。

## 基础模型对照没有改善

旧B2基础Qwen3.5-4B权重现场存在，已与Coder跑同targets_only32计划/原后端，不下载新模型。显式共享Coder processor/template/generation_config，两侧tokenizer/template SHA兼容、EOS同[248046,248044]、加载无缺失键，实际模型路径不同且记录；基础加载108.317秒、Coder6.861秒分别保留，不混入常驻调用时延。

A独立核对32个请求body SHA、共享配置/PCI/版本均无异常，base与Coder原响应及生成token 32/32完全一致；得分、总token相同。base/Coder模型调用墙钟总比.9808属描述性单次小差异，不证明换模型收益。本结果不能推出两套权重相同：旧B2审计曾发现233视觉张量与3个抽样语言张量不同，也不能从本轮文本响应一致推断GRPO有害或无效。

## 证据

- [本轮分工](plan-20261204-package9.md)
- [开发60请求冻结计划](../../../runs/A_semantic_20261204_package9_plan/plan.json)
- [输入单因素核验](../../../runs/A_semantic_20261204_package9_plan/input_integrity.json)
- [新任务清单](../../../runs/A_benchmark_20261204_package9_plan/plan.json)
- [12真实环境结果](../../../runs/A_benchmark_20261204_package9_preflight/results.json)
- [24图静态覆盖](../../../runs/A_benchmark_20261204_package9_packets/summary.json)
- [实例与帧绑定审计](../../../runs/A_benchmark_20261204_package9_audit/audit.json)
- [真实任务画面](../../../runs/A_benchmark_20261204_package9_audit/task_gallery_v2.png)
- [开发独立复核](../../../runs/A_semantic_20261204_package9_dev_review/summary.json)
- [新screen独立复核](../../../runs/A_semantic_20261204_package9_screen_review/summary.json)
- [targets_only提前冻结计划](../../../runs/A_semantic_20261204_package9_entities_plan/plan.json)
- [新任务规则基线](../../../runs/A_semantic_20261204_package9_rules_screen/summary.json)
- [开发原完整协议20条逐token复现](../../../runs/A_semantic_20261204_package9_dev_review/package8_reproduction.json)
- [开发/新screen质量与开销图](../../../runs/A_semantic_20261204_package9_review_v1/quality_token_latency.png)
- [partial FLA冷60独立配对](../../../runs/A_semantic_20261204_package9_backend_cold_review/summary.json)
- [Coder实体+agent独立评分](../../../runs/A_semantic_20261204_package9_entities_coder_review/summary.json)
- [基础4B实体+agent独立评分](../../../runs/A_semantic_20261204_package9_entities_base_review/summary.json)
- [换权重同输入/停止配置核对](../../../runs/A_semantic_20261204_package9_entities_base_review/model_pair_audit.json)
- [只读建议缓存离线回放](../../../runs/A_semantic_20261204_package9_cache_replay/summary.json)
- [partial FLA缓存60独立配对](../../../runs/A_semantic_20261204_package9_backend_cached_review/summary.json)
- [最终远端资源probe](../../../runs/B9_final_remote_probe_20261204.json)

本轮实际模型请求268＝原60＋新screen24＋partial冷60＋Coder实体32＋base实体32＋partial缓存60；机器人任务回合0、模型训练0。所有原权重、旧环境、失败与冻结输入保留。最终17:21:37上海probe确认207/PCI04回1MiB/0%，无compute/tmux/B9精确进程，所有job自然退出，未停止其他任务。A没有远程模型/GPU占用，本机12次仿真与定位均已退出。

A独立总账：265081输入＋6314输出＝271395token，usage缺失0、stream/suffix不一致0、1条无EOS冷截断；不能从总成本中移除失败。36项边界测试、24源码AST/Ruff、22文档链接通过，见[最终验收清单](../../../runs/A_semantic_20261204_package9_review_final/validation.json)。B独立[完整交付](../B/report-20261204-package9.md)包含全部响应与加载/仪器请求时间，A/B总账一致。

后续针对角色/颜色/格式的[后训练设计](next-20261204-posttraining.md)已写明数据隔离与验收边界；这是待执行方案，不是本轮训练成果。
