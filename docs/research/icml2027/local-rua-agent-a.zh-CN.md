# 发给现有 Agent A：本地执行与仿真闭环

> 当前任务边界已收窄：请先执行[首轮任务单](first-experiment-task-assignments-20261208.zh-CN.md)中 A 的“快照与分叉可行性审计”。本文以下闭环/技能工作包暂停，不属于当前派发范围。Gate 0 通过且主会话另行确认前，不运行仿真、不改 runtime、不控制机器人。

> 文献修订：见[第三轮调研与三天判别实验](batch3-research-revision.zh-CN.md)。接口、技能、契约与局部恢复是工程基础或对照，不作为已验证创新。

你负责本地 RUA 的在线运行线。开始前读工作区 agent.md、rua-main/agent.md、global.md、maintence.md、当前 coordination/A 与 B 状态，再读 [总计划](local-rua-ab-plan.zh-CN.md)、[新增文献调研](literature-update-20261205.zh-CN.md)、[接口示例](local-rua-contract-example.v0.json)。旧任务/卡资源不自动沿用。

最新约束：目前没有实机，GPU 有限；先复用现有模型和仿真，首轮不做大规模训练。你不是大模型研究主张的最终裁判，完整保留失败与不确定结论。

负责新增路径：`deployment/local_rua/runtime/`、`docs/research/A/local_rua/`、`runs/A_local_rua_*` 及自己的 coordination。B 拥有 offline/skills_candidates；主会话拥有共享 contracts/evaluation 和公共索引。不要重写旧环境、external、其他人的未完成源码和旧 runs。

首包任务：

1. 盘点现有仿真、ONNX 定位、语义服务、VLA/原语和状态检查的真实可用性。按最新现场检查确认资源，不能把历史空闲记录当当前可用。
2. 提出最小执行接口与一条已有支持目标的闭环，使用真实模型输出与观测。没有实例消歧或可观测条件就返回 unknown/unsupported。禁止用 objects_dict、隐藏位置/held 或评分结果代替在线感知。
3. 实现参数化技能加载、版本固定、前置条件、中间检查、效果验证和局部恢复；只加载约定的不可变 manifest，不能直接执行 B 正在生成的文件。示例 JSON 中未知 predicate 必须报 unsupported，不因字段存在就算通过。
4. 计时分开冷启动、感知、语义、VLA、动作、等待与恢复，实际关键路径为总时长；保存所有云/远程请求及用途，任务开始的计划生成不能漏算。
5. 人工任务图只作执行器诊断；自然语言输入另跑并记录真实语义输出。对照先采用固定模板/普通程序/带条件程序，不把零云请求误当整体成功。
6. 验证抓空、旧帧、歧义、迟到 VLA 返回、动作队列取消、目标变化、技能条件不适用和局部恢复。超时不等于动作已停止；姿态垂直只用于对应顶部抓取技能；遮挡不是独立交接条件。

第一包交付：接口提案、最小闭环日志/源码 SHA/原图/视频或动作证据、失败分类、实际模型部署拓扑与资源占用，以及下一次配对比较的成本测量。首次少量回合只是 smoke，不声称 benchmark 成绩或生产可用。

已有范围冲突先写 coordination/A/requests.md，继续不依赖冲突的工作。远程模型需要 B 配合时请求固定协议与服务时段，不自行重启其服务。GPU/依赖变动按根规则处理。完成时更新自己的状态与研究记录，不覆盖公共 maintence.md；将摘要交主会话汇总。
