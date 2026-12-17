# Gate 0：A 线快照与分叉验收任务

日期：2026-12-08。状态：**静态审计建议；未运行 restore/replay，Gate 0 未通过。**本文件将 A 线工作范围量化。所有仿真、模型、GPU、实机和新数据采集仍需主会话另行确认。

## 要回答的问题

当前 runner 能否从一个明确的决策安全点恢复完整到足以比较动作分支的状态？源码中存在 MuJoCo `time/qpos/qvel` flat state 接口，但这不代表项目级 checkpoint。当前已知缺口包括 Python episode/router 状态、RNG、controller、观测所有权、局部 VLA chunk/消费索引和项目 wall deadline；恢复还会调用 forward、success checker、tracked object-state update 与 observable refresh，其幂等性未验证。见[静态审计](../../../research/icml2027/snapshot-static-audit-20261208.zh-CN.md)和[A 独立复核](gate0-independent-review-20261208.zh-CN.md)。

## A 线静态交付

请在收到主会话实际派发后，只读完成以下材料：

1. 每个相关字段标 `saved`、`derivable`、`missing` 或 `not relevant`，提供源码位置和理由。字段最少覆盖 MuJoCo flat state 与其它 `MjData`、所有 RNG、task object bookkeeping、controller、`LocalSimulation.steps/success/obs/trajectory`、router stage/pending/active/deadline、monotonic 时钟与 episode budget、相机/observable/render 状态、RPC/chunk/action 队列及消费索引、日志落盘边界。
2. 写出允许 checkpoint 的安全边界。候选边界是：动作已完成且队列为空、无在途 RPC、无待消费 chunk、状态/观测时间戳已配对、所有相关控制器/router 状态有显式序列化。某项当前无法保证时标明缺口，不用外部变量或 seed 猜测恢复状态。
3. 形成一份实际运行申请模板：精确任务/BDDL、checkpoint 来源、仿真数、每回合动作和 sim-step 上限、随机种子数、预计 wall time、磁盘预计量、所需 GPU（若无则写 0）、失败停止条件、输出路径和清理范围。申请未确认前保持 `not_run`。

## 后续 replay 指标

这些是未来受控实验的验收口径，不是本轮结果：

| 指标 | 计算方法 | 通过条件 |
| --- | --- | --- |
| 相关状态字段覆盖率 | 有明确保存/无损派生/确证不相关状态的字段数 ÷ 审计确认相关字段总数 | 100%；缺字段或相关性未知不得视为通过 |
| 动作序列一致率 | replay 的逐步动作与冻结输入序列完全一致数 ÷ 应用动作总数 | 100% |
| 离散项目状态一致率 | episode、阶段、router、queue、项目 step、终止原因等逐检查点匹配数 ÷ 检查点总数 | 100% |
| 连续状态偏差 | 每步 qpos/qvel、EEF、夹爪、MuJoCo time 与项目时钟的逐项差异 | 先用同一 checkpoint 的无分支重复 replay 建立基线误差包络；branch restore 全部须在包络内。不能先指定无证据支持的 epsilon |
| 观测一致性 | RGB/depth 同帧 SHA 一致率，并报告像素绝对误差、depth 有效像素率及深度误差分位数 | 由重复 replay 先测渲染/传感器噪声包络；branch restore 超出包络即失败 |
| 恢复副作用检查 | restore 前后 object bookkeeping、observable timer/cache、controller、RNG 状态差异 | 所有用于策略或未来动作的差异均解释并可重现；未知副作用则 Gate 0 不通过 |
| 队列与恢复覆盖率 | 有 enqueue/dispatch/consume/discard/cancel acknowledgement 的相关请求数 ÷ 总数 | 对实验实际使用的状态边界要求 100%；当前同步安全点必须明确标明无 in-flight 请求 |
| 延迟期间世界推进 | 分别记录 `Δsim_time`、physics steps、`Δwall_time`，附 `Δsim_time/Δwall_time` | 明确实验是 world-paused 还是 world-progressing。若 sim steps 为 0，不能检验“等待使环境/证据变化”的主张 |

不得把 native success、hidden object pose/held、`objects_dict`、未来观测或 evaluator 输出放进恢复后的策略状态。它们只能由隔离评分器使用。

## 后续运行规模建议与停止门

只有主会话单独确认运行后，建议先选 3 个去重布局 checkpoint，每个做 10 次从冻结安全点 restore→同动作序列 replay。该 30 次重复用于估计同点噪声和检查恢复实现，不构成总体可靠性评测。先运行无分支重复；若其自身误差不稳定或 action/离散状态不一致，停止，不做动作分支标签。

只有基线稳定后，才申请每 checkpoint 一次“短分支→restore→原序列 replay”的副作用检查。逐个比较物理/项目时钟、qpos/qvel、EEF/夹爪、RGB/depth、router/controller/observable/RNG摘要。任一字段超出预先测出的重复误差包络，或无法确定某隐藏状态是否相关，保持 Gate 0 未通过。

若 Gate 0 通过，branch rollout 仍是另一项任务。建议独立先导可从 6 个布局 checkpoint × 4 个分支 × 3 个 RNG seed 开始（72 条），同时冻结相同后续 controller、预算和评测谓词；应在运行前根据单条耗时调整规模并另行申请。它只估计分支方差和效应方向，不训练 selector，也不作论文成绩。

## 资源估算填写模板

| 项 | 申请前填写 |
| --- | --- |
| 环境 / BDDL 与代码版本 |  |
| 去重布局 checkpoint 数 |  |
| 每 checkpoint replay 次数 / branch 数 |  |
| 每回合 sim step / wall timeout |  |
| 预估单回合墙钟（来自已测 smoke） |  |
| 总回合数与预计总墙钟 |  |
| GPU 数量 / 显存峰值 |  |
| 预估视频、图像、状态日志磁盘占用 |  |
| 随机状态与动作队列控制方法 |  |
| 失败停止条件 |  |
| 输出目录与清理范围 |  |
| 需要的权限 / 是否触碰旧环境 |  |

在实测单回合时间、输出尺寸或 GPU 占用缺失时填写“未测”，不得写 0 或虚构预计值。当前状态仍为：静态审计已完成，restore/replay 未运行，未申请资源。
