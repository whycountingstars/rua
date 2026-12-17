# PyRUA-Lean 部署经验

- 此压缩包的 LIBERO 默认配置是 PRO；标准 LIBERO 的旧环境与旧 Pi0.5 WebSocket 地址不能直接当作完整部署。依据：[首次检查](maintenance.md)、[官方依赖](docs/setup.md)、`external/RPent/rpent/robots/components/pi05_vla_client.py`。
- 截至 2026-12-01，RPent 固定版本在 Windows 导入 memory 会因缺少 `fcntl` 失败，环境启动代码硬编码 EGL；Windows 部署必须验证兼容处理。此结论只适用于当前固定版本。依据：[记录](maintenance.md)。
- 当前 Windows/MuJoCo 3.3.0 环境需通过英文路径 `D:/RUA_Local` 读取模型和资产，且 LIBERO-PRO 的路径不能再经 `realpath` 还原为中文路径。该入口是原目录联接。真实场景证据：`runs/card_20261201_183200`，详见 [记录](maintenance.md)。
- 当前 RPent/RLinf reset 执行 15 个稳定步骤，底层 MuJoCo horizon 需要为这些步骤留余量；评测动作预算仍由 RLinf 的 `max_episode_steps` 控制。30 步真实边界验证见 `runs/boundary_20261201_184035/report.json`。
- Codex CLI 0.155.1＋`gpt-5.6-sol` 已在无 SAM3、无 VLA 条件下控制真实 LIBERO-PRO；短回合失败不能当作部署不通，也不能当作基准成功。证据：`runs/planner_20261201_183418/result.json`。
- 已在本地 LIBERO-PRO 通过 SSH 隧道调用远程固定版本 LIBERO-130 Pi0.5，并由 Codex/GPT-5.6 实际调用 VLA 抓取原语。证据：`runs/vla_smoke_20261201_191806/result.json`、`runs/episode_20261201_192117/calls.jsonl`。抓取原语启发式成功与整个任务的原生成功是不同指标。
- 模型完整性以整文件 SHA256 为准；分片大小和分散抽样都可能无法发现拼接错误。下载器需对缓存使用独占锁，并确认旧线程已退出后再修复。恢复证据见 [维护记录](maintenance.md) 与 `deployment/records/remote_204/repair.log`。
- Pi0.5 的 PyTorch 推理环境复用 torch 2.7.1，覆盖 transformers 4.57.6；不要用旧 JAX openpi 的 transformers 4.53.2 覆盖它。4B 使用独立 transformers 5.3.0 环境，两者不能混用。证据：`deployment/records/remote_204/environment.json`、`deployment/records/coder4b_204/coder_environment.json`。

## 感知评测规则（2026-12-03）

- **输出一致不等于识别正确。** 固定 PyRUA 4B、同一真实图像、temperature=0 的两次输出完全相同，却都未命中目标实例。定位验收必须检查实例身份/掩码与几何，不能只检查 JSON 或重复性。适用证据是这一次场景反例，不能外推总体错误率。证据：[同像素图像核对与评分](runs/perception_historical_20261203/evaluation.json)、[原响应](deployment/records/coder4b_204/coder_replay_20261202_153306/result.json)。
- **不同 seed 不自动构成不同布局。** 本次 LIBERO-PRO object_swap 的 20 次初态采集中，多组目标 body position 在不同 seed 下相同至微米舍入；禁止只按 seed 数量声称数据多样性。同一 BDDL 任务所有 seed、相机和目标留在同组；还需人工审查相近任务布局。证据：[采集条件](runs/perception_snapshots_20261203_v3/collection.json)、[数据审计](runs/perception_snapshots_20261203_v3/audit.json)。此结论只覆盖当前固定版本与所采初态。
- **帧一致性和真值隔离要在接口验证。** 当前离线链路通过图像像素摘要绑定样本/标签/预测；错帧、跨 split 重复图片与轨迹被拒收；模型请求构造器在移除 label 后仍可工作，SFT 真值只出现在 assistant 监督答案。这是当前实现的已测试约束，不是对未来任意调用者的保证。证据：[边界测试](deployment/perception/test_evaluation.py)、[简记](maintence.md)。

## 动态采集验证（2026-12-03，A 线）

- **闭爪与上抬不能证明目标已夹住。** 同目标场景的 miss01 中，夹爪执行闭合、上抬与搬运，目标持续受地面支撑，未产生任何 held/lifted。slip01 中则先真实 held，再在闭爪指令仍为 +1 时因已记录的低摩擦扰动脱离。状态验收必须结合目标本身和时序证据；此处只证明两个具体反例，不估计自然滑落概率。证据：[抓空审计](runs/A_trajectory_20261203_miss01/audit.json)、[滑落审计](runs/A_trajectory_20261203_slip01/audit.json)、[扰动参数](runs/A_trajectory_20261203_slip01/perturbations.json)。
- **自然语言名称不能替代实际实例名/类别核查。** 验证场景中的白色杯子实际实例为 porcelain_mug_1，white_mug_1 不存在；已有 mug 时也不能仅因 exact ID 缺失把 coffee_mug 查询标成 absent。采集前核验目标映射，负例回避同类别别名。证据：[失败保留](runs/A_trajectory_20261203_validation01/result.json)、[更正后的验证轨迹](runs/A_trajectory_20261203_validation02/result.json)、[负例别名回归测试](deployment/perception/test_evaluation.py)。
- **当前时序输入按固定网格，窗口不能使用未来信息或教师字段。** v2 全部 355 窗口通过固定间隔、分组/像素隔离、真值字段排除检查；修改未来标签不改变先前窗口，错 EEF/夹爪摘要的预测被拒收。这个实现约束已有测试，不意味着小规模启发式标签已达到训练质量。证据：[全量审计](runs/A_temporal_windows_20261203_v2/audit.json)、[时序测试](deployment/trajectory/test_windows.py)、[评分边界测试](deployment/trajectory/test_metrics.py)。

## 第二包复核（2026-12-03）

- **标签和注释自身也需要反例验证。** V1标注器曾在held确认后失接触、只恢复一帧接触就过早重新输出held；V2要求恢复持续证据，确认长期过期时保留unknown，且不虚报第二次lifted。合成回归能重现旧错例；5条真实轨迹重标后只改1帧，保留事件。证据：[回归测试](deployment/trajectory/test_labels_v2.py)、[真实变化](runs/A_relabel_20261203_slip_v2/relabel_comparison.json)。这不是标签已被专家认证的证明。
- **光流一致性不是目标身份保证。** 已知正确目标mask初始化后，抓空对照仍有15/21个已跟踪帧选点不属于目标；同一实现正常抓放可高命中。因此不能按局部跟踪快或运动一致直接信任三维位置，应单独评估遮挡、身份和拒答。证据：[抓空](runs/A_tracking_replay_20261203_miss01/result.json)、[正常放置](runs/A_tracking_replay_20261203_success01/result.json)。这是oracle初始化的离线探索，不能外推4B帧率。
- **原生完成与物体落稳分开记录。** 本次真值引导放篮子数据中，native success从464步成立，lost_grasp在466步、settled在475步；官方predicate可能先于释放/稳定。模型持有、释放、完成预测与原生benchmark判分不能互相替代。证据：[成功采集](runs/A_trajectory_20261203_success01/result.json)、[事件审计](runs/A_trajectory_20261203_success01/audit.json)。此成功属于真值脚本，不能算4B策略成功。
- **格式、loss与短输出必须和可见定位覆盖一起验收。** 本次64步LoRA把严格格式从0/32改到32/32，却31条unknown、可见目标只命中1/15；919输出token少于原2475不能算省token成功。所谓validation loss只覆盖前4条非visible，必须明确样本范围。证据：[完整复核](runs/A_locator_evaluation_20261203_r1_reviewed/summary.json)。这证明当前试验的验收失败，不证明所有LoRA或4B感知训练无效。

## Token对照边界（2026-12-03）

- **总token、未缓存token与费用分开核算。** 本次网关部分raw total高于input+output，须保留provider总量避免漏算；缓存输入仍属于总token，unknown usage不当零。task0开发v2总量下降但未缓存输入增加，不能据总量比例声称费用下降。证据：[原始账本](runs/A_efficiency_20261203_v2/candidate_t0_s0/token_ledger.jsonl)、[追加复核](runs/A_efficiency_review_20261203_v1/summary.json)。仅适用于当前网关的实测口径，其他服务先核对usage语义。
- **低开销基线本身也要参与后续4B对照。** 同GPT-5.6、无4B/SAM3/VLA的固定两任务smoke中，精简runtime/提示/反馈组合reported token为原版Codex的0.08843，双方原生成功1/2；成功task3单独0.09054。这只证明该固定小样本组合可低开销完成一个任务，不证明总体成功率提高或完整计费成本达标；加入4B后还需与该精简基线比较，不能仅对旧高开销链路归因收益。证据：[输出前计划](runs/A_efficiency_paired_20261203_v1/plan.json)、[完整成对结果](runs/A_efficiency_paired_20261203_v1/summary.json)、[限制](docs/research/A/report-20261203-package3.md)。

## 低延时实测边界（2026-12-03）

- **动态监督的收益必须在相同帧逐例比较。** 本轮独立task9/seed37动态test，r1→动态微调r2为774/990→933/990；主操作目标73/170→170/170，新增159且丢失0；两个模型各用验证选择的阈值，证明本次数据+微调+阈值组合改善，不单独归因任一因素。r2旧256px轨迹仍250/324、wrist所有目标338/395，不能外推普遍90%或现实控制。证据：[第五包](docs/research/A/report-20261203-package5.md)、[逐例配对](runs/A_reliability_20261203_review/r2/paired.json)。

- **静态定位通过不能代替动态定位通过。** 本次专用YOLO11s-seg完整微调，独立静态测试514/521=98.66%，却在冻结同权重/阈值的完整bbq抓放轨迹仅47/324=14.51%。后者包含分辨率/视角/操作状态/类别分布变化，不能单独归因某一因素，更不能用静态高分批准动态控制。证据：[第五包](docs/research/A/report-20261203-package5.md)、[动态原始结果](runs/A_reliability_20261203_dynamic_remote/result.json)。
- **定位验收指标须与checkpoint选择一致。** 本次mAP最佳19轮快照严格validation命中244/278，15轮快照265/278；两者均原样留存。因此当前任务不能仅按检测mAP批准点定位。后续83轮按test前保存的验证修订选定，静态通过仍保留动态失败。此结论只覆盖本配方与数据，证据：[选择修订](runs/A_reliability_20261203_plan/localization_checkpoint_amendment.json)、[第五包](docs/research/A/report-20261203-package5.md)。

- **解码变短要和可见目标质量同时验收。** 固定24查询B3中原JSON→短协议模型阶段总时延比.16206，full首token后占约89.8%；可见命中却8/18→5/18。总体semantic增加来自absent，不证明可见定位改善或十倍E2E。适用当前3090/BF16/SDPA/已知小样本，证据：[B3报告](docs/research/B/report-20261203-package3.md)。
- **快模型与异步读缓存不能替代可靠观测。** 本次两个快速头分别46/432ms模型本地p50，但test均0/51，已拒绝部署；异步stub服务慢于TTL时所有返回过期、有效覆盖0。只可报告各自局部工程结果，不能声称高速现实理解、稳定感知FPS或整体任务加速。证据：[A第四包](docs/research/A/report-20261203-package4.md)、[过期反例](runs/A_async_replay_20261203_v2_stale/result.json)。
- **小头数据覆盖要区分已知类别跨场景与新类别。** 本次51条测试visible全部目标无训练正例，且“bowl2”缺显式视觉关系；已见cream cheese跨场景也失败。因此当前试验不能按单一因素解释泛化失效，也不应用训练命中率批准部署。门槛仅是实例名正例覆盖，不代替同义词/视觉身份审核。证据：[覆盖核验](runs/A_fastvision_review_20261203_v1/coverage_gate.json)、[逐目标](runs/A_fastvision_review_20261203_v1/coverage_review.json)。

## 微小目标与误报边界（2026-12-04）

- **像素标签转多边形会丢失退化可见实例。** 当前r2导出器要求最大轮廓≥3点，train305/8804、val93/892可见实例无对应polygon；原像素mask仍存在。保留像素监督后本轮密集模型仍未通过，不能把标签转换缺口当作唯一原因或删除这些评分分母。证据：[第六包](docs/research/A/report-20261204-package6.md)、[几何审计](runs/A_reliability_20261204_small_audit/summary.json)。
- **同权重推理放大不保证定位更可靠。** 本次r2、task8验证原640命中766/892，1024/1280/固定裁块降为743/704/757且更慢；这只否定这组冻结参数组合，不否定实际更高分辨率采集或重新训练。证据：[B4](docs/research/B/report-20261204-package4.md)。
- **可见命中改善须同时验收不可见误报与时延。** 本次三条新布局low256，密集模型比r2多39个命中（2793/3014 vs2754），却不可见误报178/752 vs27、节点本地p50约57ms vs28ms，腕部仍935/1144，未采用。同步RGBD补漏也仅旧val小幅提升且误报8→32。证据：[第六包](docs/research/A/report-20261204-package6.md)、[独立终态](runs/A_reliability_20261204_review/acceptance.json)。只限当前闭集仿真配方，不推断真实机器人或4B普遍能力。

## 分阶段交接实测边界（2026-12-04）

- **无需把VLA控制期的遮挡像素命中作为交接前定位门槛。** 本次固定两开发任务由可见目标RGB-D定位/EEF接近区事件→agent分派VLA，hybrid原生2/2、VLA-only1/2；task0双方成功99.985→75.312秒，task3基线预算失败不计算成功速度比。只证明这两个闭集仿真样例的流程，不证明总体成功率/真实机器人或.1端到端。实际交接都发生在可见预抓取区，疑似arm遮挡只有几何代理与合成回归，不能当训练好的视觉遮挡分类器。证据：[第七包](docs/research/A/report-20261204-package7.md)、[固定成对审核](runs/A_hybrid_20261204_review/summary.json)。
- **微小定位模型部署位置须按同像素往返测量。** 本次16旧validation帧remote/local均76/94，命中判定无变化，HTTP p50 .922s/p95 2.6718s，本机ONNX CPU .172/.194s；原远程计算约50ms不能代替RPC年龄，仿真2.64s过期被拒绝0动作。收益属于当前硬件/后端/网络组合，不能只归ONNX或4B，亦非整任务十倍。证据：[同像素对照](runs/A_hybrid_20261204_locator_paired/summary.json)、[第七包](docs/research/A/report-20261204-package7.md)。
- **RPC前预算检查不足以约束迟到动作。** 本次task3 baseline最后RPC跨300秒预算，返回5动作全部丢弃，400已执行动作/81请求分开记账；agent事件幂等和每动作门控有回归。超时不等于服务已取消，不能盲重发旧request或执行旧动作。适用于当前仿真执行器，证据：[原回合](runs/A_hybrid_20261204_paired_v1/vla_only_t3_s0/result.json)、[回归](deployment/hybrid/test_routing.py)。

## Benchmark来源审计（2026-12-04）

- **训练来源按逐行source核验，不能由混合数据目录名推断。** 本轮r2_prepared_v2 manifest同时有dynamic_full_objects和static_train_replay；spatial/goal/long-horizon六个入选任务匹配的训练行仅静态回放，首计划dynamic_train标签过宽已追加修订，object_t0/t6才同时有真实动态行。适用本版本混合数据与暴露统计，不代表这些任务从未被其他未索引数据使用。[逐任务来源](runs/A_benchmark_20261204_packets_v1/history_exposure_audit.json)、[报告](docs/research/A/report-20261204-package8.md)。

- **短输出的语义与总token须独立验收。** 第八包固定20条开发语义输入，原Coder4B full→compact联合正确10/20→2/20、格式20/20→7/20；节点本地中位3.134→1.407s，却总token27176→27104，当前方案拒绝部署。输入26592→26932占主导，输出584→172不代表总量下降到.1。适用本轮文本路线/目标协议、单次BF16/SDPA实验，不推断其他4B或视觉定位。[原响应](runs/B8_semantic_20261204_final/predictions.jsonl)、[独立复核](runs/A_benchmark_20261204_semantic_review_v1/summary.json)。

- **服务器端EGL可行性必须由实际图像/动作证明。** 本轮207/PCI04、隔离NumPy1.26.4/MuJoCo3.3.0/robosuite1.5.2，LIBERO-PRO object_swap/task0/seed0双RGB/有限深度、NVIDIA RTX3090 renderer和一步.05sim秒动作已通过；只保证该最小场景，不能推广所有任务资产、稳定FPS或同机模型闭环。模型与sim是串行独立验证，尚无网络加速对照。[原结果](runs/B8_sim_20261204_r2/result.json)、[独立图像/资源复核](runs/A_benchmark_20261204_review_v2/server_and_docs_final.json)。

- 第八包短协议的适用限制追加：提示首句空目标none与后文use []冲突，A/B审查遗漏已更正记录；当前组合拒绝部署，但不能把全部格式下降归因模型或短协议本身。原请求/响应不改，full50%不受这项短协议冲突影响，详见[报告](docs/research/A/report-20261204-package8.md)。

## 4B有限职责与后端边界（2026-12-04）

- **语义提取与控制路线分开验收。** 本轮固定32指令，Coder只提取搬动物体、规则agent定路线，dev18/20、新screen10/12，开发token3246 vs原完整路由27176，但输入/职责/输出组合一起改变，不能算单因素或视觉理解提速，新组83.33%未批准动作。base Qwen3.5-4B同32原回答/token全同，不能直接归因GRPO或换模型改善。[实体配对](runs/A_semantic_20261204_package9_entities_base_review/model_pair_audit.json)、[报告](docs/research/A/report-20261204-package9.md)。
- **FLA磁盘缓存不代表服务所有形状已热身。** 当前3090、FLA0.3.2部分函数、conv仍Torch，冷60总墙钟比原3.383～4.166且首条90s时限截断；缓存全量60仍1.316～1.475，输出也改变，拒绝采用该部署组合。只证明本轮隔离partial实现，不推广完整fast path/其他引擎，不能删首慢或新shape开销声称整体加速。[冷配对](runs/A_semantic_20261204_package9_backend_cold_review/summary.json)、[缓存配对](runs/A_semantic_20261204_package9_backend_cached_review/summary.json)。

## 实体后训练与迁移边界（2026-12-04）

- **合成语言高分不能替代跨任务角色泛化。** 本轮固定step100、无test选权重的实体LoRA，新合成严格正确71/113→110/113（双目标15/32→32/32、复合颜色1/30→30/30），新任务描述却15/20→17/20，原生robosuite仅9/12、Stack两条均把支撑物列为搬动物体，ToolHang组合仍漏掉目标。原正确均未丢失，但仍不批准新任务控制；这只是本配方的文本实体证据，不是视觉定位或原生成功。[第十包](docs/research/A/report-20261204-package10.md)、[逐例配对](runs/A_entity_20261204_package10_final_review/summary.json)。
- **训练改善正确率不自动缩短推理或总token。** 同200/RTX2080Ti、同输入/原Torch，固定LoRA四组共438响应模型总时间165.587→171.482秒，逐组时间比1.018～1.080（含validation），总token基本不变；没有合并权重单因素对照，不把差异全部归因FP32支路。训练、加载、API计费与机器人E2E分开，不能称0.1目标达成。[完整账本与限制](docs/research/A/report-20261204-package10.md)。

## 角色继续训练与合并边界（2026-12-04）

- **加入错误类型样本不保证跨句式改正，也可能损失修饰词。** 本次B10 warm-start固定100步/lr5e-5、200旧回放+200新角色，验证29/32→27/32，新test41/64→39/64、新改写18/24→17/24，历史两组也下降；独立253输入0新增7丢失，拒绝B11。新stack/hang句式各0/8，不能用旧合成97%外推描述泛化。仅否定这组数据/配方，不证明所有后训练无效；完整来源/原回答见[第十一包](docs/research/A/report-20261204-package11.md)。
- **合并LoRA可以有局部速度收益，但先验公式不保证BF16输出相同。** 实际LowRankLinear CPU反例W1/A.003/B1/x3为3.015625 vs合并3.0；本次B10旧32真实生成却raw/IDs32/32全同，模型总时长24.304→22.393秒（.92135），总token不变。CPU合并45.821秒/加载/试验切换另计，未导出完整模型或测长期E2E，不称十倍或新任务部署。[合并独立验收](runs/A_entity_20261204_package11_audit/merge_final.json)、[完整报告](docs/research/A/report-20261204-package11.md)。

## 真实运动恢复边界（2026-12-08）

- 当前采集bundle在本机LIBERO-PRO object_swap/task0/seed0、第204步抓持现场，可从执行完整抓放及16步其他动作后的状态恢复，并将剩余359动作重放3次，已测state/ctrl/项目时钟/observable/双RGB/depth逐步完全一致。相较零位移探针，本例覆盖实际抓持搬运和释放；仅限同一个现场及已枚举状态，不是跨任务完整checkpoint证明或独立成功率。动作是历史真值脚本记录，不是在线4B/VLA结果。证据：[结果](runs/A_moving_sim_20261208_v1/report.json)、[B复核](runs/B_moving_sim_review_20261208/review.json)、[说明](docs/research/A/local_rua/moving-simulation-20261208.zh-CN.md)。

## 分阶段物理恢复验证边界（2026-12-08）

- 通用执行器在阶段/恢复结束后重新检查当前及已完成阶段的持久效果，可在确认失败时只修失效主体，unknown及恢复上限会停止。13项逻辑回归覆盖恢复副作用/中断/旧证据失效。固定libero_10 task7 seed0的真值诊断中，抓空后仅恢复奶酪成功；另一组汤罐已入篮后被速度冲量移出21.14cm，第1437步奶酪pass而汤罐fail，仅用672步机械臂动作恢复汤罐，双物体最终原生成功，奶酪未重做。只支持该人工JSON+oracle配方的阶段边界执行与局部恢复，不支持任意场景修复、真实视觉判定或总体成功率；干扰是人工注入，恢复没有snapshot/reset。[四条件结果](runs/A_stage_demo_20261208_v1/summary.json)、[B独立复核](runs/B_stage_demo_20261208_final_review/review.json)、[完整说明](docs/research/A/local_rua/staged-execution-20261208.zh-CN.md)。

## 部位请求证据边界（2026-12-09）

- 当前YOLO整物体输出不能作为物体部位通过依据。部位后端缺失时，验收器记录母体/部位/必要几何测量请求并返回unknown，跳过无助于部位判断的整物体推理；0.999的整物体置信度反例仍unknown，角度目标保留为待测要求而不是事实。此项仅为当前接口的已测行为，未证明任何新视觉模型准确率。证据：[22项契约测试与源码摘要](runs/A_part_coverage_20261209_v1/verification.json)、[报告](docs/research/A/local_rua/part-perception-pilot-20261209.zh-CN.md)。

## 部位矩形框选点边界（2026-12-09）

- 不能把部位矩形框中心当成部位实体内部点的保证。本轮固定44图108部位，人工标注框中心仅88/108属于原部位和母体mask交集，杯柄7/23（16个失败中心在部位外轮廓外）；真实bbox模型杯柄1/23，区域分割模型7/23、总体23/108→32/108，仍均未达90%。只支持当前三类小型静态试点，不证明分割普遍可靠，也不单独归因选点（架构/初始化/监督同时改变）。证据：[独立几何复核](coordination/B/part-result-audit-20261209.md)、[最终配对复核](coordination/B/part-final-review-20261209.md)、[完整实验](docs/research/A/local_rua/part-training-20261209.zh-CN.md)。

## 部位候选覆盖与动作推荐（2026-12-09）

- 多候选中存在正确点不能替代动作推荐点正确。固定83图105部位，PartGLEE任务词表候选覆盖92/105，可判精度18.15%；仅按预测置信度和母体框保留每组一个点后85/105、精度49.71%。镜像合并同规则86/105→84/105，精度45.99%→75%；仍不达90%可靠定位。此证据只覆盖当前三类开发组和固定选择规则，预测物体分组不保证真实身份，不是任意首选策略上限。后续同时报告全候选覆盖、实际推荐结果、预测母体关联与unknown，不能只报最好候选。证据：[原始评分与条件](runs/A_official_parts_20261209_v1/comparison.json)、[报告](docs/research/A/local_rua/official-part-model-experiments-20261209.zh-CN.md)。

## 预测物体框与可信度边界（2026-12-09）

- 人工框内部选择上的高置信度精度不能批准检测器预测框输入。本轮0.995门槛内部67/68，固定第一组test仅26命中/33可判（10unknown）、覆盖26/120，拒绝部署；保持全部目标分母。预测框继续训练虽在第二组把可判精度56.12→73.15%、错误61→29，整体仍79/152。仅支持当前三类/固定配方的反例，不证明所有质量头或校准方法无效。证据：[完整条件与限制](docs/research/A/local_rua/fast-trusted-part-perception-20261209.zh-CN.md)。
- 低物体框重叠不能直接当部位不存在。本轮自动构造预测框负例中，545个扩展裁剪仍包含已标注部位，已排除并保留原始失败；两项几何回归覆盖框内与扩展边缘冲突。负样本还需核验裁剪真实内容与标注完整性。证据：[冲突样本](runs/A_part_predicted_crops_clean_20261209_v1/removed_conflicting_negatives.json)、[回归测试](deployment/training/test_predicted_crop_data.py)。

- 2026-12-09 单主体阶段指令不自动保证低层策略只操作一个主体。本次LIBERO-PRO双杯task4、seed0只执行s1白杯指令，固定LIBERO-130 π0.5仍搬动黄白杯；官方两个条件267步同真，但本项目阶段验收全unknown。另一个完整指令回合白杯条件104步成立/108步失效，后续仅第二杯达成，不能累计曾经完成当最终成功。此结论限该模型/两个回合，不证明忽略所有语言；真值仅事后重放评分。证据：[整体仿真报告](docs/research/A/local_rua/current-vision-simulation-20261209.zh-CN.md)、[逐步复核](runs/A_current_vision_sim_20261209_v1/verification.json)。

- 2026-12-09 更复杂的任务名或更多目标谓词不证明长程评测有效。本地固定libero_study_table task1/2指令被截断，目标语法与init一致，seed0加载并15步稳定后已原生成功，均排除。只有检查真实初始谓词与指令/目标定义才可纳入；其余任务不能仅按名称外推。证据：[任务适配报告](docs/research/A/local_rua/task-fit-and-method-comparison-20261209.zh-CN.md)、[12场景](runs/A_task_fit_20261209_v1/summary.json)。
- 2026-12-09 部位点不自动成为更好的策略交接点。固定单杯libero_90/task76/seed0/同噪声规则三组中，直接和整体中心接近通过、杯柄上方18cm接近未过；它只验证本点接近＋VLA组合的反例，未验证真正抓柄/旋转/接触，不否定部位方法总体。应将2D定位、6D姿态、动作接口与完成验收分别验证，保留失败。证据：[条件和三组视频](docs/research/A/local_rua/task-fit-and-method-comparison-20261209.zh-CN.md)、[服务端种子/重放核验](runs/A_task_fit_20261209_v1/verification.json)。

- 2026-12-11 当前四历史轨迹中，视觉“开爪/远离末端/表面点静止”的30次pass全发生于错误任务位置；另10次指定位置关系true仍未满足持续关系/无机器人接触/静止的复合诊断。完整完成必须分别验证身份、任务关系和释放稳定，不能用子条件或累计原生曾成功替代。适用边界为这两个开发任务组、固定过去11步规则；复合标签无支撑法向/力认证，不是完整视觉分类器成绩。证据：[A报告](docs/research/A/local_rua/visual-acceptance-20261211.zh-CN.md)、[B独立复算](runs/B_visual_acceptance_20261211_v1/composite_v3/review.json)。

## 冻结技能复用的实测边界（2026-12-12）

- 本次RoboTwin罐头技能在开发集常驻执行曾动作完全一致，新布局却5对中3对出现轨迹步数及后续参数漂移，虽然双方仍5/5原生成功。受支持的规划器reset也未消除另一个开发任务的差异。因此当前组合不能用“成功率相同”替代严格行为等价，不能外推开发常驻提速；必须保留独立布局和完整动作/返回/步数核验。[本日结果及原证据](docs/research/A/local_rua/overnight-results-20261212.zh-CN.md)。
- 感知字段不被技能直接读取，仍不足以单独批准删除计算；角色键顺序、别名和fallback也可能改变动作。本次仅精确can技能SHA与完整唯一几何标签门下，5个有效新布局配对全部成功且动作/步数相同，完整子进程减少10.515%，6计划中1个官方准备不稳保留。适用范围是该冻结技能/配方，不能外推其他任务、视觉真实性或总体成功率。[源码反例](docs/research/B/local_rua/observation-use-feasibility-20261212.zh-CN.md)、[独立逐例证据](runs/B_confirmation_detail_20261212_v1/can_projection_flags.json)。
- 后续同源码20计划布局扩展中14有效、双方28回合全成功，但150020出现微米级参数及物理步数漂移，严格等价仅13/14。原始完整进程减少约6.7%不能写成通过严格门的普遍提速；首组5对结果保留为有限历史证据，不再作为扩展严格等价保证。轨迹差异本身也不证明可靠性下降，需同任务独立进程重复对照辨别来源。[完整扩展证据](runs/A_robot_campaign_20261212_v1/analysis_snapshot_134010/review.json)、[首个差异](runs/A_robot_campaign_20261212_v1/replication_drift_v1.json)。

- **锅位置重绑定是目前最有效但范围很窄的改进。** 六个独立布局、三种锅位移和三种执行臂中，45/54策略回合有原始结果，另9/54因布局准备unknown；零位移三组均4/5，非零位移时原技能和只补看均0/10，观察后更新放置y坐标为8/10。它只修复抓取成功后的放置坐标，不能修复抓取失败（160002三组九回合全抓取失败），也不是LOGIV论文条件或总体成功率证明。[最终审核](docs/research/A/local_rua/overnight-results-20261212.zh-CN.md)
- **Fast-RUA精确权重的当前原框架结果不是优势证据。** 两个LIBERO案例均原生失败：第一个40轮重复视觉find、零机器人动作；第二个到244步后历史输入超过24000门。原框架0/2；共享执行器首个搬罐回合也是真实`decision_rejected`。这只支持“策略接入已通、当前设置失败”，不能把模型服务ready、仿真通过或共享适配当成功率。[Fast收据](docs/research/A/local_rua/overnight-results-20261212.zh-CN.md)
- 共享Fast-RUA适配的11个有效RoboTwin布局最终仅1/11成功（叠碗110003），搬罐0/3、叠碗1/3、手机0/2、汉堡0/3；其余为真实decision_rejected且infra0。它低于原Compile Once冻结技能11/11，不能作为项目优势或稳健性提升。[逐例证据](docs/research/A/local_rua/overnight-results-20261212.zh-CN.md)
