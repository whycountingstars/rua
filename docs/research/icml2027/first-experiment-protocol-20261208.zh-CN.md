# 本地 RUA 首轮判别实验协议草案

日期：2026-12-08。状态：**方案/门槛草案，尚未冻结或执行。** 根据 C 的研究路线、B 的 CPU 候选和主会话旧代码审计整理。当前没有实机；本机 GPU PCI01 已报告被未知进程占用，不申请、不使用 GPU。B 的历史遥测字段盘点已完成，但显示历史运行记录不足以支持匹配反事实分支；A 的完整仿真分叉 gate 尚待审计。在此之前不运行匹配分支、长仿真或 selector。

按负责人拆分的交付字段、覆盖率公式、指标和后续 pilot 规模见[首轮任务单](first-experiment-task-assignments-20261208.zh-CN.md)。该任务单是计划，不代表 A/B 已执行或获得仿真授权。

## 研究问题与范围

候选问题是：固定已知技能、视觉模型和执行器后，系统能否根据当时合法可见证据、证据年龄、任务阶段和真实等待成本，在“继续现有执行、重新观察、使用预定义修复、停止/交人工”中作出比强规则更好的选择，改善原生任务成功与总执行成本的权衡？

这不是比较“有模型”和“无模型”，也不是训练新的 4B 实体提取器。第一判别实验先不学习选择器：用匹配的真实 rollout 确认候选分支是否有可重复的结果差异，以及合法特征是否可能预测该差异。只有两者都有证据，才另行设计小模型/规则 selector。

B 的 `observed_visual_pregrasp` 是一个尚未接运行时的候选程序形状，可以作为冻结接近逻辑的基线；不是已准入技能，也不直接代表本实验最终干预。现有 CPU 测试只覆盖纯函数合成输入，不能提供分支价值或节省成本证据。

## Gate 0：可观测性和快照分叉

### 已完成的 B 线只读审计

B 核对了两条旧 hybrid episode 和 32 条 B9 语义开发输出，无模型请求、GPU或仿真。15/15 张保存的 RGB 帧重算 SHA 与 perception 记录一致；但 15 条决策没有自带 pixel digest/camera/EEF，需用 frame 命名约定外部 join。VLA 47 个 chunk 只有 shape/执行数/时延/main-image SHA，没有原始双相机与 state 输入、完整预测 chunk 或未执行后缀；action JSONL 只保存已执行动作。日志没有 enqueue/dequeue/cancel 时间戳。32 条语义 JSON 都只有 targets，不包含置信/uncertainty、模型 SHA 或完整 prompt body。YOLO 原始 confidence 没做 calibration study；.35 阈值不能解释为成功概率。[B 审计原文](../../../docs/research/B/local_rua/audit-20261208.md)、[字段与计数](../../../runs/B_local_rua_audit_20261208/telemetry_audit.json)。

因此“图片SHA能在已保存帧与perception行间核对”只证明这一绑定，不证明每次决策/VLA输入都能复原。旧日志可以检查已发生的动作和延迟，不能仅靠它们估计没走过的修复或重观察分支；历史日志这一项 gate 当前不通过。

### 在线允许进入策略的信息

| 信息 | 允许运行端特征 | 当前审计状态 |
| --- | --- | --- |
| RGB/腕部图/深度/相机标定 | 仅当前已获取且明确 frame、camera、capture time、像素摘要的数据 | 旧日志没有完整绑定每次 VLA 双相机图和同步 state |
| 检测/分割/语义输出 | 原始响应、候选、模型/权重/协议 SHA、对应 image/frame ID 与实际时间 | YOLO 分数未经本决策任务校准；4B JSON 无概率 |
| 机器人状态 | 实际执行端接口当时返回的 EEF、夹爪与控制器可观测状态、采样时间 | 历史动作日志有 EEF，但状态与所有模型输入未完整同帧绑定 |
| 服务/执行状态 | 请求 ID、排队/发送/返回时间、timeout/cancel acknowledgement、动作队列与控制器忙闲状态 | 旧 VLA call 日志有 RPC/action 时长与请求 ID，但无完整状态快照/队列可重放 |
| 任务/技能状态 | 仅来自显式可观测成功/检查结果；unknown 单列 | `env.check_success()` 为 oracle 判分，不得用作 selector 特征 |
| 禁止作为特征 | `objects_dict`、隐藏物体 pose/held、初始化状态索引、未来帧、native success oracle | 旧 B7 runtime 唯一实例 gate 读取了 `objects_dict`；该旧回合标记受 privileged inventory 条件限制 |

A 应盘点候选快照需要的完整项目：当前 robosuite flattened state 含 MuJoCo `time/qpos/qvel`，但不是完整 `MjData` 快照；其它 data 字段需结合任务核查相关性。还要检查 task 内部对象状态/postprocess bookkeeping、numpy/torch/python/仿真随机数状态、控制器和执行器内部状态、项目步数与墙钟 deadline、摄像机/渲染观察缓存、未完成动作队列、RPC in-flight/cancel 状态、观测及服务请求缓存。逐字段记录已实现/缺失/不适用；不因 `get_sim_state()`/`set_state()` API 存在就默认完整回滚。

最小回放审计（A 先静态设计；需要新运行时须重新确认资源后再请求授权）：在固定合法 checkpoint、同控制器、同随机状态、同动作序列下重复 restore→replay，比较每步物理状态摘要、观测像素/深度摘要、EEF/夹爪摘要、native predicate 和 MuJoCo/项目时钟。测试至少重复两次，并做一个短分支后 restore，再跑原序列作为恢复反事实。容差应从 MuJoCo/渲染测得噪声事先确定；若无法稳定，描述随机分支并重复抽样，不称个体同状态因果效应。上游 flat state 只暴露 `time/qpos/qvel`；恢复还会重新调用 success checker、tracked object-state update、observable refresh并返回新 observation，这些流程的恢复等价仍未实测。

**Gate 0 失败时的停止条件：** 无法绑定当时输入/状态/队列，或不能 restore 后复放同一状态，则本轮交付仅为日志 schema/可观测性探针的方案和缺口清单，不拟合价值模型、不用旧 trajectory 估计动作 counterfactual。

## Gate 1：延迟会不会改变环境

旧 `run_vla()` 同步调用 `vla.predict()`，之后才走 `simulation.step()`；所以 RPC 等待期间物理仿真暂停。原 hybrid wall time 含 RPC，但并未模拟“请求在路上时目标持续变化”。旧计时只能作为静态场景计算成本基线。

若问题要研究证据年龄/等待对行动价值的影响，必须在 gate 0 后单独设计运行时：请求可异步在途时，仿真是否持续按原控制器推进、由什么控制器接管、等待期间允许哪些动作、请求返回如何与旧队列同步/取消。无安全有效的控制器继续推进则应明确采用“世界暂停”模式，将结论限制为静态仿真推理时间，不声称延迟敏感动作价值。

需要区分：设备 RPC/排队延迟、agent 决策等待、仿真物理推进、相机 capture time、观测消费时间。不得只人为 sleep 后更改输入时间戳；必须记录实际调用与仿真时钟。如果注入受控延迟，也要确认物理世界确实继续演化，并与真实服务延迟另报。

## Gate 2：首个最小匹配分支

Gate 0/1通过后，A 建议只选一个已支持的任务家族和一个预先定义的失效场景，不沿 CLI target/`objects_dict` 选唯一目标。目标选择必须来自允许观察；不能歧义时标 unsupported。冻结同一 checkpoint、技能、视觉/语义/VLA、控制器、动作/horizon、基础观测和 wall/sim 预算。

从相同 checkpoint、命令队列和合法历史分叉候选：

- **Continue**：按既定技能继续当前动作计划，不获取额外信息。
- **Reobserve**：真实获取一帧/一次视角或指定感知更新；其动作、网络/模型调用和延迟均计入预算。
- **Repair**：只执行一个预定义修复原语/现有 VLA 选项；不得由oracle直接给目标位置。
- **Stop/assist**：不再执行动作，记为未完成；将人工接管成本单独计入，不将拒绝计成正确。

首轮干预不包含自由形式 replan 或任意远程大模型生成计划；若有 VLA 请求，固定模型、prompt、输入格式、服务 topology 和控制权。成功真值由独立 evaluator 计算，不传给策略。

每个 checkpoint 按预先生成的 RNG seed 做重复 rollout。一个 rollout 的“continue成功而repair失败”不定义为该 checkpoint 的确切个体增益；主要估计每种分支跨匹配 RNG 重复的平均结果和区间。最好先以 5–10 个状态做方差/执行时长探针（数量为工程先导，不够作效果结论）；正式状态数依据簇内方差和布局相关性另算。

## Gate 3：比较策略与成本

先比较不训练的强基线：

| 策略 | 规则 | 需要报告的成本 |
| --- | --- | --- |
| Continue | 始终完成当前已批准技能 | 观测/执行、后续失败与恢复 |
| 固定 TTL | 证据超 TTL 才重新观察，否则继续 | 重观察产生的图片、推理、等待和动作 |
| 每步 reobserve | 每个技能检查点先拿新观测 | 每次视觉/语义/VLA请求与墙钟 |
| 事件阈值 | 预定义 stale/ambiguous/动作无效事件触发重观察或停止 | 触发率、误触发、漏触发 |
| 固定 repair | 预定义检测到指定失败时执行一个修复 | 修复失败、队列取消与恢复时长 |
| 等预算随机检查 | 在同检查预算下随机分配一次 reobserve/repair | 调用数/动作数严格匹配 |

FastHarness式保守门控、ForkCast式 commit/reobserve/replan、SCAR/LOGIV式适用条件与局部修复作为方法对照；若无法公平复现其完整机制，标“受限实现”而非声称完整重现。候选分支的额外帧、状态查询、VLA请求、动作预算都应匹配或单列。B 的 ordinary/full-refresh/dependency-triggered proposal 目前同样依赖当前 RGB-D surface 点，不能在未计量时宣称 dependency-triggered 少了视觉服务调用。

## 结果和 oracle 定义

主指标：原生任务最终成功、从起点至成功/停止的完整 wall time。次指标：成功保留率（本会成功却被拦/拒绝的比例）、失败救回率、错误继续、误重观察、误修复、停止/人工接管、失败恢复时间、VLA/视觉/语义请求数与完整 token。所有未成功任务不能当作速度改善；绘制成功率—成本前沿并给按任务/布局聚类的不确定区间。

Oracle 仅为评分侧估计：各分支使用独立重复 rollout 或 cross-fit，不能取同一 noisy rollout 集中最高得分作为标签再在相同分支评估。Oracle上限不等于可部署策略；如果oracle也不优于最强规则，立即停掉 selector 方向。如果oracle有增益但合法可见输入无法预测，转为 sensing/日志改进，不训练 4B。若简单 TTL/阈值达到相同前沿，放弃学习型主张。

## 当前资源与实际状态

- A/B 已在 `coordination/A/requests.md` 与 `coordination/B/requests.md` 收到只读首阶段分工；B 交付了 `docs/research/B/local_rua/package1.md` 和 13 个 synthetic CPU case，candidate `admitted=false`、`execute=false`、无模型生成、无仿真/动作；A 的完整 branch audit 尚未交付。
- B 的 CPU case 只证明输入字段与纯函数逻辑，不证明资格考试、真实可观测性或成本收益。其测试未测 runtime request 数，所以不能由13 cases推出调用减少。
- A 旧 B7 runtime 的 inventory gate 和 success oracle 已明确记录在 `runs/A_local_rua_plan_audit_20261208/evidence.json`；老 run 作为“显式目标/唯一类别开发条件下的hybrid样例”保留。
- B 本机 GPU 检查发现 PCI01 为 1420MiB/38%，PID 无权限识别，按未知任务占用；18847/18927/18929 本机无 listener，远端服务状态未查。不得从历史 200/PCI1A 空闲状态推断可用。

**当前不冻结正式任务/策略结果，也不启动 GPU、VLA 探针、训练或长仿真。** A/B 审计交付后，由主会话更新 gates 通过/失败，决定是否允许一个最小 checkpoint 分叉实验及其精确资源时段。
