# 首轮判别实验：A/B 任务单与量化验收指标

日期：2026-12-08。状态：**A/B 文档与静态审计交付已复核；主会话另完成一次本地 partial flat-state restore smoke，未通过 Gate 0。**依据 [首轮协议](first-experiment-protocol-20261208.zh-CN.md)、[A 快照静态审计](snapshot-static-audit-20261208.zh-CN.md)、[restore smoke 结果](restore-smoke-20261208.zh-CN.md) 和 [B 遥测审计](../B/local_rua/audit-20261208.md)。正式分支实验未申请或启动。

## 现状与任务边界

| 项目 | 已有证据 | 当前结论 |
| --- | --- | --- |
| B：历史遥测字段 | 两条 hybrid episode 的 15 张 RGB 可逐帧 SHA 复核；决策行缺独立图像/相机/EEF 收据；VLA 输入和未执行动作后缀不完整；没有队列入队/取消记录；4B 语义输出无置信度 | 旧运行可分析部分已经发生的时延和动作；不能产生未执行动作的反事实标签，也不能证明置信度有效 |
| A：恢复接口 | MuJoCo flat state 含 time/qpos/qvel；项目未提供协调保存恢复 RNG、控制器、episode/router 状态、观测和 chunk/队列的完整协议 | 静态覆盖审计已交；恢复等价与分叉重放尚未运行，Gate 0 未通过 |
| 系统时延 | 旧 VLA 调用为同步路径，调用等待期间仿真不 step | 旧日志中的墙钟等待不等于物理世界在等待中演化；不能据此声称延迟造成观测过期 |

**本轮只交付文档/静态审计和未来实验的冻结方案。**不得重启旧模型、占用 GPU、发模型请求、生成技能、运行仿真或控制动作。需要任何实际运行时，由主会话另行确认任务范围、资源和时段。

## A 任务：快照与分叉可行性审计

**目标：**判断当前 LIBERO-PRO/robosuite 项目能否在同一合法决策点恢复到足以比较不同动作的状态。此阶段不修改控制源码，不实例化仿真。

### 交付物

1. 一份逐状态字段清单：MuJoCo state/data、RNG、task/object bookkeeping、controller、project step/success/observation、camera/observable/render cache、router/deadline、VLA request/chunk/消费索引、动作队列、wall-clock deadline；每项标为 `saved`、`derivable`、`missing` 或 `not relevant`，附源码位置和对匹配分支的影响。
2. 一个“合法 checkpoint”定义：仅在没有在途 RPC、没有未消费 action chunk、控制器处于可记录状态且策略不读取 GT 的时点截取；列出实现现状中无法满足的条件。
3. 一份未执行的最小 replay 验收脚本/步骤、字段和预计成本；若未来需要运行，单独写明请求的仿真数、预计墙钟和文件写入量，不启动任务。

### 指标与门槛

| 指标 | 定义 | 文档阶段验收 / 后续运行门槛 |
| --- | --- | --- |
| 状态覆盖率 | 已保存或可无损派生的相关状态字段数 ÷ 审计确认相关字段总数 | 文档中 100% 字段有状态及依据；未知项不得计为已覆盖 |
| 重放动作一致率 | 恢复后按原序列重放的动作数中，与参考序列完全一致的比例 | 后续运行要求 100%；否则不作同状态配对 |
| 离散状态一致率 | episode/技能阶段/队列状态/项目 step 等离散字段一致的检查点数 ÷ 总检查点数 | 后续运行要求 100% |
| 连续状态偏差 | qpos/qvel/EEF/夹爪/时钟逐步绝对差；与相同 checkpoint 的重复基线误差包络比较 | 先由重复基线测得容差；任何差异超出包络即判 restore 不等价，不预设未经测量的阈值 |
| 观测重复性 | 同一 checkpoint 重放的 RGB/depth：SHA 完全一致率，并附像素绝对差、深度误差分布 | 先重复基线测渲染噪声；基线不能建立稳定包络则不得将图像分支称为精确匹配 |
| 时间推进率 | 等待服务/决策期间 `Δsim_time / Δwall_time`，并记录 physics step 数 | 必须明确为世界暂停或世界推进；若 `Δsim_time=0`，停止“延迟期间环境演化/证据变旧”的主张 |
| 队列可恢复率 | 成功记录、恢复和核对的动作/RPC/chunk 项数 ÷ 相关项总数 | 对计划使用的分支要求 100%；若只有同步安全点可恢复，范围必须限定到该安全点 |

**后续运行仅作为资源申请草案：**先从 3 个独立布局 checkpoint 做相同动作序列的重复恢复；每个 checkpoint 至少 10 次 restore/replay，用以建立同 checkpoint 误差包络。只有离散状态/动作全匹配、连续状态和观测差异均落入重复基线包络、项目时钟语义明确，才可请求分支采集。10 次是协议先导数，不足以支持总体可靠性结论。

## B 任务：遥测完整性与合法特征审计

**目标：**在已完成的历史字段审计上，给出未来一次决策可被合法记录、回放和评分的最小遥测 schema，并核查每个候选输入是否在决策时真实可用。不得发请求或推理，不读取隐藏评测标签。

### 交付物

1. 每字段矩阵：`required / source / clock domain / producer / decision-time availability / scorer-only / current evidence / missing`。
2. 将 `continue / reobserve / fixed repair / stop-assist` 各自依赖的观测、模型输出、动作权限和成本列成表；没有置信度的路径明确填 `not available`，不以 raw YOLO score 或 4B JSON 替代。
3. 一个只读 schema 草案，为 episode、observation、model request/response、decision、action chunk/step、queue/cancel、effect check 和 scorer receipt 分配共同 ID；GT/native success 只进入独立 scorer receipt。
4. 一份成本账本字段说明，明确 capture、提交、排队、推理、结果消费、动作发出/执行/撤销、等待和恢复各自计时；报告总 wall time，不把缺失分项记成 0。

### 指标与门槛

| 指标 | 定义 | 文档/后续运行验收 |
| --- | --- | --- |
| 决策观测绑定率 | 同时具备 episode ID、frame ID、camera、capture time/clock domain、RGB/depth digest、同步 robot-state ID 的决策数 ÷ 总决策数 | 新实验要求 100%；历史 15 条决策未达此标准，不回填猜测 |
| 模型请求可追溯率 | 可关联输入摘要、原始输出、模型/checkpoint/protocol SHA、submit/start/finish/consume 时间和 request ID 的请求数 ÷ 总请求数 | 新实验要求 100%；无调用的决策显式记录 `no_request` |
| 动作队列账本覆盖率 | 有 proposal/chunk digest、索引、实际执行/丢弃动作、队列状态及取消确认的动作请求数 ÷ 总数 | 新实验要求 100%；同步无队列时明确记录该事实及调用期间世界时钟状态 |
| 结果证据隔离率 | scorer-only 字段未出现在策略输入、prompt、规则阈值及模型上下文的决策数 ÷ 总决策数 | 必须 100%；通过特征白名单及输入摘要核验 |
| 成本字段覆盖率 | 所有适用成本阶段均为非负实测值或显式 `not applicable/not measured` 的决策数 ÷ 总决策数 | 必须 100%；缺项不得当零计 |
| 置信度资格 | 有独立开发标签、校准集分组和 reliability/calibration 报告的模型信号 | 当前没有合格概率信号；首轮不使用概率阈值。以后如要使用，先报告 Brier score、ECE 与可靠性图，并在按任务/布局隔离的校准集上评估 |

## 主会话任务：实验冻结与指标计算

A/B 交付后由主会话完成，不与实现者共享留出评分标签：

1. 锁定一个任务家族、一个决策点和一个失效类型；固定权重、技能、VLA、控制器、观察权限、动作/时间预算与原生成功谓词。
2. 如果 Gate 0 通过，另行提出小型先导申请：建议 6 个经过布局去重的 checkpoint × 4 个动作分支（continue/reobserve/fixed repair/stop-assist）× 3 个随机种子，共 72 个 branch rollout。它仅用于估计分支方差、时延和效应方向，不训练 selector、不作为论文结果。
3. 若需比较策略，在同一合法特征和相同调用/动作预算下另行冻结：direct-continue、TTL/每步重观察、预定义事件规则、固定 repair、等预算随机检查。ForkCast/LOGIV/FastHarness 复现不完整时标为受限基线，不称完整复现。
4. 先导后按 checkpoint/布局簇内分支差异估计方差，再计算正式样本量；禁止按帧计独立样本或看过留出结果后调规则。

### 结果指标公式

| 指标 | 定义 |
| --- | --- |
| 原生任务成功率 `SR` | 预算内 evaluator 判定完整成功的 branch 数 ÷ 所有已启动 branch 数；stop、timeout、未完成均计失败 |
| 总墙钟 `T_total` | 从初始任务观测到成功/失败/停止的完整时间，含感知、推理、排队、等待、动作和恢复；失败若到预算上限则以预算上限计并另标 censor |
| 成功保留率 `Retention` | continue 分支成功的匹配 checkpoint-seed 中，候选策略也成功的比例 |
| 失败救回率 `Rescue` | continue 分支失败的匹配 checkpoint-seed 中，候选策略成功的比例 |
| 误升级率 `Unneeded escalation` | continue 成功且没有额外介入收益的匹配对中，策略仍调用 reobserve/repair/VLA 的比例；同时报告实际 wall-time/调用成本 |
| 误继续率 `Missed intervention` | continue 失败而预定义可执行干预在匹配 seed 分布上提高成功率的状态组中，策略仍直接 continue 的比例；用跨 seed 平均和区间估计，不称单 rollout 个体因果效应 |
| 资源/干预成本 | 每 branch 的视觉/语义/VLA 请求数、总 token（usage unknown 单列）、物理步数、推理/排队/等待/动作/恢复时间及人工接管次数 |
| 主要比较 | 报告每策略 `(SR, T_total, 请求/动作成本)` Pareto 前沿；成功条件速度另报成功分支中位数和分位数，避免只比较成功回合造成幸存偏差 |

首轮不设未经先导数据支持的“提升百分比”门槛。进入正式实验须同时满足：日志强制字段覆盖 100%；restore/replay 达到上面的等价标准；至少一个可执行分支相对 continue 的 SR 差异在重复 rollout 中方向稳定且区间不完全由单个 checkpoint 驱动；合法特征能够在按布局留出的开发拆分上预测动作间差异；相同成本下强简单规则仍有明确可测的剩余空间。任一条件不满足，分别停在 logging、sensing 或工程优化阶段，不训练学习型 selector。

## 分工与状态

| 负责人 | 当前可做任务 | 暂不做 | 交付状态 |
| --- | --- | --- | --- |
| A | 完成快照状态覆盖表、合法 checkpoint 定义、重复恢复/时延实验的请求草案；只读检查源码和既有记录 | 不实例化环境、不 restore/replay、不跑长仿真、不采新数据、不读隐藏标签 | 文档交付已复核；实际 restore/replay 未运行，G0 不通过 |
| B | 将既有遥测审计转成字段级 schema/coverage 表、合法特征白名单和策略成本表 | 不发模型请求、不占 GPU、不训练、不生成技能、不接 runtime | Markdown 与机器可读 schema 已复核；未接入 runtime |
| 主会话 | 冻结协议、审计字段隔离、核对计划内数字和后续资源申请 | 不把计划数字写成实测结果 | 本文件为方案，不是运行报告 |

本轮已把 A/B 的文档任务分别派发并收到上述文档交付；实际仿真/模型/GPU/实机任务没有派发或执行。

## 文档交付回执（2026-12-08）

- A 线静态指标任务已交付：[Gate 0 快照与分叉验收任务](../A/local_rua/metrics-gate0-20261208.md)，独立复核见[A 补充报告](../A/local_rua/gate0-independent-review-20261208.zh-CN.md)，机器字段见[静态审计 JSON](../../../runs/A_local_rua_plan_audit_20261208/static_snapshot_audit.json)。材料明确字段缺口、候选安全边界、replay指标及申请模板；实际 restore/replay 仍 `not_run`，Gate 0 未通过。时间/qpos/qvel flat state 不等于完整 `MjData`；需要的准确状态见静态审计。
- B 线遥测 schema 任务已交付：[遥测 schema 与指标](../B/local_rua/metrics-schema-20261208.md)和[机器可读契约](../../../deployment/local_rua/evaluation/telemetry_schema.v0.json)。文档包含字段级历史覆盖、四策略合法输入与成本、request/action/effect/scorer ID 关联、隔离和覆盖率定义；B 按本任务单逐项复核交付完整。机器契约仍是 proposal，未接入 runtime；未发请求或运行 GPU/仿真。
- 上述回执只确认文档任务完成，不代表实验任务已执行或授权。当前可继续的下一项是 A/B 对照总任务单复核；需要实际快照/replay 或采集时另行提出并确认范围和资源。

## 主会话综合验收（2026-12-08）

| 验收项 | 当前结果 | 证据/边界 |
| --- | --- | --- |
| A 状态覆盖与源码依据 | staged4 定位了 helper 阶段状态变化；单 task 三个 seed-distinct 初态上，两种手工 checkpoint bundle 各 30/30 次固定动作重放精确匹配。完整 project checkpoint/Gate 0 仍未通过 | [候选 ablation 摘要](../../../runs/A_snapshot_replay_probe_20261208_candidate4_summary.json)、[阶段报告](restore-smoke-20261208.zh-CN.md)及 [raw arrays](../../../runs/A_snapshot_replay_probe_20261208_staged4/restore_component_arrays.npz)；三初态不代表跨任务泛化 |
| A 合法 checkpoint | 文档定义了候选安全点（动作队列清空、无 RPC/chunk 在途、状态与观测配对、执行状态可保存）；现有项目无法证明所有条件，暂不能声明已具备合法 mid-episode checkpoint | [A 任务](../A/local_rua/metrics-gate0-20261208.md)；恢复/分支均未执行 |
| A 后续 replay 计划 | 已列 3 个布局、每点至少 10 次重复恢复的先导建议；单回合墙钟、GPU 和磁盘量没有已测数据，按 `not measured` 保留，不虚构总成本。此规模只估计恢复噪声，不代表论文样本量 | 同上；实际运行需要另立请求 |
| B schema 与决策合法特征 | 字段矩阵、策略许可输入/成本、共同 ID、scorer 隔离、成本账本及覆盖率公式已在文档与 JSON 列出；外键哨兵语义经复核修正；概率信号当前不合格 | [B schema](../B/local_rua/metrics-schema-20261208.md)、[机器契约](../../../deployment/local_rua/evaluation/telemetry_schema.v0.json) 与 [历史审计](../B/local_rua/audit-20261208.md) |
| 研究 gate 与权限 | partial flat-state smoke 暴露项目时钟/observable/图像不完全重放；G0仍失败。G1 旧同步 VLA 在等待时不推进仿真。训练、GPU、模型请求、长仿真、策略动作权限均为 false | [机器协议](../../../deployment/local_rua/evaluation/first_experiment_protocol.v0.json)；smoke 是固定诊断动作，不是策略实验 |

因此本任务的交付包括 A/B 审计材料、staged restore trace 和单任务固定动作 checkpoint candidate ablation。两臂在三个 seed-distinct 初态上均 30/30 次逐项精确匹配，但两臂共享物理/时钟/observable/RNG 恢复字段，不能据此判断 controller/robot buffer 的必要性，也未覆盖其他任务、全部 MuJoCo/task 状态、异步队列或延迟语义。它没有产生分支反事实标签，不批准训练或策略比较；Gate 0 仍未通过。
