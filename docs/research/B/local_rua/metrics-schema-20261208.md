# 首轮判别实验：B 线遥测 schema 与指标交付

日期：2026-12-08。范围：对已有历史遥测审计做字段级整理，不访问隐藏标签，不运行模型、GPU、仿真或机器人。本文是新实验的日志规范，不是已有运行结果。现有证据见[历史遥测审计](audit-20261208.md)和[机器可读审计](../../../../runs/B_local_rua_audit_20261208/telemetry_audit.json)。

## 结论

历史日志不足以构造未执行分支的反事实标签。两条 hybrid episode 的 15 张保存 RGB 图都能与感知输出重算 SHA 一致，但决策记录本身没有像素摘要、camera 或 EEF；关联依赖 frame 命名约定。VLA 日志保留预测形状和部分时长，未保留完整预测动作、未执行后缀、调用时双相机图像与 state，也没有队列入队、出队或取消确认。B9 的 32 个语义 JSON 只输出 `targets`，没有置信度或不确定性。旧 episode 还由隐藏的 native success 参与 wrapper 停止/动作门控，不能作为无特权策略成绩。

所以现有数据只能支持部分已发生请求的描述性时延和动作回顾，不能训练/评分介入选择器，也不能把 raw YOLO score 或 4B JSON 解释为成功概率。

## 最小字段 schema

下表的 `required` 表示新 pilot 每条相关记录都要显式具备；没有请求/队列时用明确状态值（如 `no_request`、`synchronous_no_queue`），不可静默省略。时钟应可换算到同一 episode 的 monotonic 域；跨主机同步误差也要记录。

| 记录/字段 | 必需 | 来源与产生者 | 时钟域/决策时可用性 | Scorer only | 现有历史覆盖 |
| --- | --- | --- | --- | --- | --- |
| `episode_id`, `layout_id`, `task_id`, `seed`, `episode_step` | 是 | evaluator 建立 ID；runner 写 step | step 当时可用；seed/layout ID 仅实验管理，不得让模型利用隐藏布局标签 | 否，但 layout/seed 不进入策略特征 | episode/task 有部分；决策自带 ID 不完整；同 seed 不证明布局独立 |
| `decision_id`, `decision_time_mono`, `clock_domain`, `policy_version_sha` | 是 | router/policy | 决策时可用 | 否 | 有决策行/时间字段不完整；clock domain 未写入行 |
| `observation_id`, `frame_id`, `camera_id`, `capture_time_mono`, `consume_time_mono`, `rgb_sha256`, `depth_sha256`, `calibration_sha256` | 是，按实际传感器类型 | camera/observation collector | 仅 capture 完成且到达策略的观察可用；记录 age=`consume-capture` | 否 | 15/15 perception 能按 suffix join；决策行 pixel/camera 缺失；原始深度绑定不完整 |
| `robot_state_id`, `eef_pose`, `gripper_state`, `controller_state_digest`, `state_time_mono` | 是，若该路径依赖本体 | robot/controller interface | 决策时可用，必须带采样时刻 | 否 | step action log 部分有 EEF；router decision 未自带 EEF/controller digest |
| `perception_request_id`, `input_observation_id`, `model_sha`, `raw_output_sha`, `raw_output`, `raw_score`, `score_semantics` | 是，若调用感知 | perception service | 请求结束并被消费后可用；raw score 按原义使用 | 否 | ONNX 15 次有 frame/pixel/checkpoint/raw score；决策绑定不完整，score 未校准 |
| `semantic_request_id`, `input_observation_id`, `model_sha`, `prompt_sha`, `raw_response_sha`, `raw_response`, `usage` | 是，若调用语义模型 | semantic service | 响应消费后可用 | 否 | B9 32 条有 body SHA/raw/usage/延迟；缺模型 SHA、prompt body、图像绑定和置信字段 |
| `request_id`, `submit/start/first_token/finish/consume` 时间戳及状态 | 是，若有模型/RPC 请求 | client 与服务端 | 执行请求后观测到；每个时间都注明 monotonic clock 域及主机 | 否 | 部分推理/接收时间；无队列时间，不能将未拆分区间标成 queue |
| `decision_action`, `reason_code`, `evidence_ids`, `skill_version`, `allowed_action_budget` | 是 | policy/router | 作出决策时可用 | 否 | 历史有 stage/reason/授权摘要；缺完整证据收据，且旧实现依赖 CLI target/`objects_dict` |
| `action_proposal_id`, `chunk_sha256`, `chunk_index`, `proposed_actions`, `queue_state` | 是，若有动作请求 | action dispatcher | 决策后可记录；只能让策略使用当时真实队列状态 | 否 | VLA 有 predicted shape/执行计数；没有完整预测 chunk、未执行后缀或队列状态 |
| `enqueue/dispatch/return/consume/cancel/cancel_ack` 时间与结果 | 是，按接口实际适用性 | client/dispatcher/controller | 事件发生时记录 | 否 | 历史没有 enqueue/dequeue/cancel 字段；旧 VLA 为同步调用 |
| `action_step_id`, `action_index`, `executed_action`, `action_start/end`, `discarded_reason`, `post_action_observation_id` | 是，逐个已执行动作 | robot/controller | 执行后可供下一决策使用 | 否 | 独立 action log 有已执行动作/EEF；缺逐动作完整时戳与预测 chunk 对照 |
| `effect_check_id`, `predicate_name`, `evidence_ids`, `status=pass/fail/unknown` | 是，若策略使用效果检查 | 只读 effect checker | 检查结果产生后才可用于后续决策；只允许由公开传感器算出 | 原生 GT predicate 为是；传感器证据为否 | 部分 `native_success` 出现在旧 wrapper/action log；不代表策略拥有该信息 |
| `native_success`, `object_inventory`, `object_pose_gt`, `held_gt`, `support_gt`, `future_state` | 只在独立评分收据 | evaluator/仿真评分器 | 不得在策略决策时可用 | 是 | 历史部分 success 混入 wrapper 终止路径；禁止作为策略特征或无特权成绩 |
| `cost_ledger` 各阶段时长、token usage、物理步数、人工接管 | 是；不适用项显式写明 | client/service/runner/evaluator | 累计值仅能用于未来决策中已发生部分；最终总账只作评分 | 最终 native 成功和未来代价为 scorer only | 部分 VLA RPC/action、B9 节点时延和 token；排队/全 episode 分解不完整 |

**身份关联规则：**所有记录用 `episode_id` 加唯一 ID 显式关联；仅凭文件名后缀或时间邻近推断的连接另标 `derived_join=true`，不能算新 pilot 的合格绑定。原始图像可安全保存在受限工件中；若只保留哈希，必须接受哈希不能重建模型输入。

## 决策选项的许可输入、输出和成本

| 策略动作 | 可见输入 | 允许动作 | 必须计入的成本 | 当前可用概率信号 |
| --- | --- | --- | --- | --- |
| `continue` | 当前仍有效 observation、其 age、当前 robot/controller 状态、技能进度及合法队列状态 | 继续冻结技能已批准的下一动作/原语 | 后续观测、动作、VLA调用、失败和恢复全部计入 | 无。不得将 raw detection score 称成功概率 |
| `reobserve` | 当前合法 observation 和已有 RGB-D/EEF 信息 | 请求一次明确定义的新帧/视角/感知更新，随后重新决策 | 相机/移动动作、感知/语义请求、排队、推理、等待、物理时间推进 | 无。新输出只是新证据，不自动代表正确 |
| `fixed_repair` | 当时可见的失败事件、当前 observation、robot/controller 状态及已知技能前置条件 | 只执行冻结的一个 repair 原语；不读取 GT 目标位置 | repair 动作、任何VLA/感知调用、旧队列撤销、等待及再次验证 | 无。repair 触发事件必须是可观察规则而非隐藏 `held` |
| `stop_assist` | 当前可见状态、预算耗尽/不可支持/无法消歧等已定义条件 | 安全停止并标记未完成；如需人工接管则显式记录 | 任务失败/未完成、人工等待/接管时间及已发生计算成本 | 不把停止记作成功拒答；其结果为未完成或人工完成另列 |

当前历史检测器分数仅是 raw confidence，没有 calibration object 或 reliability evidence；B9 语义输出只有 `targets`。不得使用伪造的 confidence、新鲜度概率或把缺省值当作 0。若未来申请概率门控，需在独立开发集提供分组可靠性图、Brier score、ECE 及按 layout/task 分组的 bootstrap 区间；校准集不得与最终留出组重合。

## 遥测指标与通过门槛

分母是所有在本轮冻结协议中启动的决策/请求/动作，不能只计成功 episode。每项覆盖率同时报告 `numerator/denominator`、百分比、缺失字段名和来源；0/0 应报 `N/A`，不能报 100%。

| 指标 | 公式 | 新 pilot 门槛 |
| --- | --- | --- |
| 决策观测绑定率 | 完整具有 episode/frame/camera/capture clock/RGB-D digest/robot-state ID 的决策数 ÷ 有 observation 的决策数 | 100%；历史 15 条 decision 的自足绑定为 0/15，不靠后验 filename join 补齐 |
| 模型请求可追溯率 | 输入 ID 与摘要、model/protocol SHA、原始响应、request ID、submit/start/finish/consume 时刻齐全的请求数 ÷ 模型请求总数 | 100%；无调用须写 `no_request` |
| 动作账本覆盖率 | 完整 proposal/chunk、索引、执行/丢弃、queue/cancel 状态可核对的动作请求数 ÷ 动作请求总数 | 100%；无异步队列须显式说明 `synchronous_no_queue` 和世界等待时钟 |
| Scorer 隔离率 | 未把 scorer-only 特征传给模型/规则/阈值的决策数 ÷ 总决策数 | 100%；策略输入白名单与输入 body/image digest 可复核 |
| 成本字段完整率 | 每项适用成本均有非负实测值，或显式标为 `not_applicable`/`not_measured` 的决策数 ÷ 总决策数 | 100%；未知时延/usage 写 unknown，不作 0 |
| 时钟可对齐率 | 有 clock-domain 标识且可对齐 capture、决策、请求和动作时间的记录数 ÷ 需比较时延的记录数 | 100%；跨主机偏差另报，不能合并未同步时钟 |
| 合法特征覆盖率 | 候选策略使用的每个特征均可回溯至当时已消费的 evidence ID 的决策数 ÷ 总决策数 | 100%；未来帧、GT 和未消费响应为 0 次进入策略 |

历史审计的对应结论是：15/15 图像可在保存的 RGB 与 perception 结果之间核对，但决策行自足 pixel digest 为 0/15、EEF 为 0/15；B9 置信字段为 0/32；VLA queue/cancel 字段为 0。历史图片和 inference 输出的局部对应，不等于上述 pilot coverage 通过。

## 成本账本

每个 episode/decision/request/action 保存独立事件时间，不把区间相加时重复计算并发等待。至少分别报：

| 阶段 | 推荐字段 | 缺失处理 |
| --- | --- | --- |
| Capture 与可见年龄 | `capture_start/end`, `frame_ready`, `decision_consume`, `observation_age_s` | clock domain 不明则时延不可比较 |
| 模型提交与服务 | `submit`, `server_start`, `TTFT`, `finish`, `consume`, `request_id`, `model_sha`, token usage | 服务端字段不可得写 `not_measured`，不能将 client 全时长冒称 queue 或 model time |
| 队列与动作 | `enqueue`, `dispatch`, `action_start/end`, `chunk_index`, `cancel_request/ack`, physics steps | 同步路径标 `not_applicable`，不应虚构队列成本 |
| 等待与世界时钟 | `wait_start/end`, `sim_time_start/end`, physics step count | 仿真未推进时明示静态世界 |
| 效果检查/恢复 | `check_start/end`, evidence IDs, repair start/end, retries, intervention count | unknown 与 fail 分开；失败恢复时间计入总时长 |
| 总成本 | episode start→terminal 的完整 wall time、sim time、动作数、各类请求/token、人工接管 | 同时报失败到预算上限的 censor；usage unknown 单独汇总 |

总墙钟以原 episode start 与 terminal event 的单调时钟差为准，调用内部时长用于分解诊断，不能将不同并发请求的重叠时间重复叠加到总墙钟。

## 旧日志使用边界

- 旧 15 次 perception 可描述检测输出和已记录 pipeline 时长；决策绑定需后验 join，不能用于宣称新 schema 达标。
- 旧 VLA `predicted_shape` 与已执行 action 行不能恢复完整原始预测 chunk/未执行后缀；完整输入图像哈希也不能还原图像。因此不能从旧轨迹重算未选 repair/reobserve 分支结果。
- 两个历史 episode 的 native success 被 `run_episode.py` 用于停止/动作门控；旧 `truth_for_control=false` 声明与实际实现不符。这些成绩只能标注为受限开发 episode，不能训练无特权策略或当作无泄漏最终成功率。
- 旧 ONNX raw confidence 未校准；旧 semantic JSON 没有置信度。不以 token、单个低时延组件或 success wrapper 字段作为动作介入价值标签。

## 交付状态

这是对 B 线历史审计的 schema/coverage 增量说明。没有新推理、GPU、仿真、技能生成或 runtime 接入；hidden labels 未读取。后续采集与概率校准需另立范围并由主会话批准。

机器可读字段关系与隔离约束见[telemetry schema v0](../../../../deployment/local_rua/evaluation/telemetry_schema.v0.json)。该 JSON 是未实现的提案，明确共同 ID、decision-time 消费边界、scorer-only 独立收据、无校准信号状态和各阶段成本事件；它不表示现有 runner 已按此落盘。

外键只引用实际存在的记录 ID。可选关联单独用 `*_link_status` 或 `request_status` 表示；状态为 `not_applicable`/`no_request` 时，对应 ID 为空并从 `parent_ids` 省略，禁止把状态字符串伪装成外键。机器 schema 的 `parent_id_rules` 仅描述何时纳入真实 ID。
