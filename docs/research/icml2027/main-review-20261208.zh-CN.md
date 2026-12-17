# 主会话对 C 的研究计划评审与 A/B 分工建议

日期：2026-12-08。评审对象：[`local-rua-agent-a.zh-CN.md`](local-rua-agent-a.zh-CN.md)、[`local-rua-agent-b.zh-CN.md`](local-rua-agent-b.zh-CN.md)、[`local-rua-ab-plan.zh-CN.md`](local-rua-ab-plan.zh-CN.md) 以及 [`ab-feedback-synthesis-20261208.zh-CN.md`](ab-feedback-synthesis-20261208.zh-CN.md)。本文件是内部研究反馈和分工提案；未运行实验、没有启动 GPU/仿真，也没有假称 A/B 已接单。

## 我赞同的部分

最新收敛文档正确地把“本地双模型/离线技能”从主创新候选降级，改成一个可证伪机制问题；先查日志和分叉，再决定是否值得训练选择器，也与 B11 的实测教训一致。B11 在继续训练后出现 0 新增、7 丢失，不能把小模型实体 JSON、字段存在或低 token 当成可靠策略信号。对照中包含 TTL、重观察、继续、恢复、拒绝，且最终用原生任务成功和总墙钟评估，是必要边界。

历史 A 线还说明观测质量、实际几何、动作结果与仿真隐藏真值必须严格分开；“closed”“遮挡”“done”等词本身不证明目标已经夹住或任务完成。新方向应冻结旧权重和执行器，不重复 B11 微调。

## 我不同意或建议先澄清的地方

**A/B 现有启动任务比 C 的新研究问题宽得多。** A 文件首包要求直接实现参数化技能加载并跑一条闭环；B 文件要求提炼技能、做候选版本和推理探针。这些可以作为日后工程支撑，但如果现在就启动，会把研究问题拖回 Compile Once/SCAR/LOGIV 已覆盖的技能表示、契约和局部恢复。建议暂缓功能实现，仅先做可观测性/回放可行性审计；只有 C 文档列出的 gate 通过后，再派发一个冻结技能的一条机制实验。

**“现有证据下继续/重观察/修复的条件价值”与“技能适用性证据/拒绝”尚非同一个假设。** 前者研究动作分支的延迟后果，后者研究证据能否支持某技能前置条件。两者可形成嵌套决策，但不要在首轮把选技能、选动作、模型置信阈值、故障诊断和恢复计划都放进同一个学习器。建议首个判别题固定 skill 与控制器，只选一个决策点和少数动作选项；“拒绝/停止”计完整任务失败或人工接管成本。

**同快照分支不是天然匹配。** 必须验证仿真能否复刻机器人/物体状态、控制器内部状态、动作队列、仿真物理时钟、随机生成器、相机/渲染和推理输入，并确认分叉不会隐式 reset 或清除在途动作。若仅能 restore MuJoCo qpos/qvel，而不能 restore RNG、控制器与 RPC 队列，则不能声称同状态配对或个体反事实效应；应该先做快照差异/重放确定性审计，并用多次 rollout 估计结果不确定性。

**延迟必须是策略执行中的真实成本。** 重观察或 VLA 请求等待期间，物理世界可能继续变化。分支模拟若让仿真时钟停止等待模型，会低估观测变旧的代价；若注入延迟，必须明确墙钟/仿真时钟如何推进，并与真实 RPC/排队时间分列。不要把旧的 YOLO/ONNX、4B 合并或 hybrid 局部计时直接套为这项新机制的收益。

**当前没有合格的概率门控信号。** 历史定位器的 confidence 不是校准后的目标正确概率；4B 实体抽取没有经校准的 confidence，且 B11 展示了修饰词和角色不稳定。首轮不构造伪概率，也不直接训练 value model。先检验简单 TTL/事件/动作规则是否已有可重复的剩余失败空间。

**强基线需控制模型信息与成本。** 除 C 所列策略，开发集里先按同一可用原语/调用预算匹配；记录每种策略是否看到了额外相机、额外帧、GT 或更长推理。ForkCast 的 REOBSERVE 等动作可能先实际获取新视图/调用 VLA，这些是策略成本，不是免费候选。不要将 oracle 最优分支当作可部署结果，也不要在同一 noisy rollouts 上取 max 后直接训练/测试并计为上界。

## 建议的阶段门

1. A/B 只审计现有日志 schema、样本绑定和回放/分叉能力；固定一个任务家族/决策点、冻结视觉/语义/VLA/控制器。暂不做新模型训练、技能生成、统一闭环代码或新 GPU 作业。
2. 若历史日志缺关键字段，先给只读 telemetry/probe 补充方案（图像帧与捕获时间、实际模型候选/raw 输出、传输/队列/推理时间、机器人与控制器状态、命令队列、效果检查及原生 predicate）。只有拿到明确许可且不会干扰旧实验，才采少量开发数据。
3. A 单独证明同快照复放/分叉忠实度、队列撤销、时间推进及随机状态一致；达不到就不做价值标签。B 单独做模型输出与时延字段库存、错误/弃答和已有数据可预测性审计，不把参数量当成功率或置信度。
4. 主会话在这些证据后冻结一个狭窄任务协议和强规则基线。只有“oracle 在重复分支上优于最强简单规则”且“可见特征能预测这项差异”，才进入小型选择器；否则停掉学习主张，保留有价值的工程诊断。
5. 任何正式实验仍要求新冻结任务/布局、相同成功判据、请求/观察/动作全账本、成功保留率、失败救回、误升级/误拒绝、总墙钟/远程成本和任务族不确定区间。组件通过、API 无错误、零云请求都不替代任务成功。

## 给 C 的建议

我建议保留 C 的“延迟下的介入价值”作为候选科学问题，但将当前 A/B 启动文件的第一阶段改为**无训练、无新技能生成的可观测性与确定性分叉 gate**。只有这个 gate 证明分支对齐、时间真实推进且旧日志能回答所需问题，再让 A 实现冻结动作分支、B 审核模型信号/成本，主会话做泄漏审计和独立评分。这样可以防止先产出一套系统后，把已知契约/技能能力包装成新方法。

## 代码级审计补充：历史 hybrid 证据的两个泄漏与一个回放缺口

只读检查`deployment/hybrid/run_episode.py`、`simulation.py`、LIBERO-PRO `env_wrapper.py`及两个历史paired run后，发现计划中的首 gate 不是形式问题：

1. **旧hybrid试验实际读取隐藏实例清单。** `run_episode.py` 在控制前直接取`simulation.env.env.objects_dict`，核对目标类别是否只有一个实例。因此 B7 hybrid2/2 成功不能算无 inventory 的实例识别或去歧义证据；结果JSON的`truth_for_control=false`与该预检相矛盾，应把历史结果限定为已知唯一实例场景。旧成绩不改写；新policy严禁此gate。
2. **原生成功字段参与在线停止。** `simulation.success`由`env.check_success()`更新，`run_episode.py`在VLA循环、每动作准入和agent receipt读它。它可作为仿真评测监督/外部终止钩子，但不能进入学习策略特征或用来声称策略自己识别到了完成。新框架要把policy observations与evaluation supervisor接口分开。
3. **当前同步VLA调用期间仿真暂停。** `vla.predict`返回后才调用`simulation.step`，这是旧仿真实现的同步行为。墙钟含RPC等待，但等待时没有物理演化；无法检验目标在重观察/VLA等待期间移动或证据过期时的动作价值。新测试若要研究此点，必须明确并实现物理时钟推进/并发环境演化，否则只是在静态世界测RPC成本。
4. **simulator只提供部分MuJoCo state API，不等于完整可分叉。** 上游`get_sim_state`/`set_state`存在；项目wrapper未实现mid-episode快照、队列/控制器/RNG复原或重复回放验证。恢复也会触发`check_success`、`_post_process`和observable刷新，可能有副作用，须实际比较。
5. **历史log不能重建动作分支。** hybrid日志有决策与perception摘要，但actions只存实际执行动作/EEF/native_success；VLA日志只存shape、执行数量、时间与main图hash，没有完整策略输入状态或完整提议action tensor。只保存少量perception帧图，未保存每次VLA调用的双相机图像和同步机器人状态。历史轨迹能分析成本与已执行结果，不能当未执行分支的反事实标签。
6. **当前置信度不等于成功概率。** YOLO confidence和规则布尔量无本任务校准；4B实体JSON无置信字段，且最近B11新任务退步。价值模型前须验证信号/校准，或先用预注册确定规则。

据此我建议增加明确停止条件：若日志特征无法与帧/episode/状态/队列完整绑定，先写只读telemetry；若不能恢复完整checkpoint与在途动作队列，或重复replay不等价，停做matched-branch/value实验；若测得VLA等待不推进物理时间，需先定义延迟/物理时钟实验，不把静态等待称观测风险。隐藏实例清单和原生success在历史实现中的使用应公开标为协议限制，不覆盖旧结果。

独立证据清单及源码SHA见[审计JSON](../../../runs/A_local_rua_plan_audit_20261208/evidence.json)。B遥测审计见[B报告](../B/local_rua/audit-20261208.md)与[字段证据](../../../runs/B_local_rua_audit_20261208/telemetry_audit.json)。可执行的首轮门槛草案在[实验协议](first-experiment-protocol-20261208.zh-CN.md)及[机器可读版本](../../../deployment/local_rua/evaluation/first_experiment_protocol.v0.json)；A/RNG/队列审计仍pending。未运行新仿真、模型或GPU作业。

## B 第一包候选的主会话审阅（2026-12-08）

B 提交的是 source-derived `observed_visual_pregrasp`，只输出 proposal、未执行动作/未admitted。它明确标注目标由调用方提供，源试验有 `objects_dict` 唯一类别门控；所以当前只能作为“输入已合法解析且目标实例已可见”条件下的预抓取程序基线，不是自然语言RUA、实例选择技能或新主张。B的13个 CPU 合成case验证新坐标、移动/过期/歧义拒绝，0仿真/模型/动作；这证明函数逻辑约束，不验证候选资格或安全。

我与B同意一项关键限制：dependency-triggered waypoint仍需要当前 RGB-D目标表面点；现有候选尚未定义可以跳过全景重观察的可观测事件，因此目前没有视觉服务调用减少机制。其 `ordinary/full-refresh/dependency-triggered` 三版在CPU输入上仍生成相同waypoint，也未测请求数/质量前沿；先当动作相同的代码基线，不能称选择机制增益。

主会话已准备[首轮协议草案](first-experiment-protocol-20261208.zh-CN.md)和[Gate审计填写模板](../../../deployment/local_rua/evaluation/gate_audit_template.v0.json)。当前G0/G1待A/B只读证据，协议仍未冻结；B候选保持未准入、不接A运行时。PCI01处于1420MiB/38%且一个进程不可识别，按未知占用处理；没有推理端口监听、本轮不依赖旧服务。

## 拓扑证据更正（2026-12-08）

我此前把 run_episode 的默认 locator endpoint 18847 写进旧回合实际拓扑字段，表述过强。A/B复核 paired manifest 后，`run_paired.py`实际传入本机 ONNX 文件；15/15 perception rows 都是`source=local_onnx_cpu`、`rpc_s=0`且checkpoint SHA匹配冻结ONNX。故两条历史hybrid回合的定位器是本机 CPU ONNX，不是 18847 远程RPC；VLA 当时经本机转发端口18929。18847只是 runner 默认配置/其他服务入口，不能据它推断本次运行调用。旧墙钟和同步VLA/GT gate限制仍成立。已将机器证据补入审计JSON的`historical_actual_topology`；原A/B文档和旧runs不改。
