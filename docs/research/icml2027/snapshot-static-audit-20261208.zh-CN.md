# Gate 0 快照与恢复源码审计

日期：2026-12-08。范围：只读检查当前 hybrid runner、LIBERO-PRO wrapper、路由器和 chunk 执行器的状态接口；不运行仿真、模型或 GPU 作业。本文件只判定源码中是否存在可用于设计恢复协议的接口，不证明快照可恢复或重放等价。

## 源码可见的状态

| 状态 | 当前接口/位置 | 静态审计结论 |
| --- | --- | --- |
| MuJoCo flat state 与时间 | wrapper `:128,137`；当前环境 `robosuite/utils/binding_utils.py:219-247,1169-1181` | flat state 只含 `time,qpos,qvel`，恢复会写回 `data.time`。它不等于完整 `MjData` 快照；warmstart、control、外力、mocap、约束等字段是否对本任务相关尚未逐项核查。 |
| 恢复时派生状态更新与观测所有权 | wrapper `:154-163`；`external/LIBERO-PRO/liberopro/liberopro/envs/bddl_base_domain.py:829-832`；`robosuite/utils/observables.py:228-258` | `regenerate_obs_from_state()` 会 set state、forward、调用 success checker、post-process、强制刷新 observables 并返回新 observation。success 返回值被忽略；`_post_process()` 会对 tracking object state 调用 `update_state()`。强制 observable 更新推进 timer/cache/sample 状态并调用配置的 delayer；若使用随机 delayer，可能消耗随机流。其幂等性和最终观测等价未测；调用方还需把返回值赋给自己的 `obs`。 |
| RNG 与初始 episode 设置 | `deployment/hybrid/simulation.py:43-46`；wrapper `:143-152` | 构造时 seed 环境并选初始状态。审查的项目包装层未见中途捕获/恢复 RNG state 的接口；仅记录 seed 不足以证明恢复了中途随机数流。 |
| 控制器 | `deployment/hybrid/simulation.py:49` | runner 保存 right-arm controller 对象引用；项目层未见 controller checkpoint API。本审计未穷尽底层 controller 每个内部字段。 |
| 项目 episode 状态 | `deployment/hybrid/simulation.py:30,55,92-106,133-138` | `steps`、`success`、`obs` 和 Python trajectory 独立于 MuJoCo flat state；trajectory 在 `close()` 时才写盘。没有协调捕获/恢复这些字段的接口。 |
| Router/handoff 与期限 | `deployment/hybrid/routing.py:59-70,95-108,230-241` | stage、前帧、last_seen、confirmations、pending、active、request_sequence 属于独立 Python 状态；事件期限由 monotonic 时间比较。没有序列化/恢复方法或 deadline 重建规则。 |
| VLA chunk 执行位置 | `deployment/hybrid/run_episode.py:132-148`、`deployment/hybrid/execution.py:4-20` | VLA 同步返回动作数组后由 `consume_chunk` 逐个执行。chunk 和消费索引在调用栈/局部变量中；未见持久队列或 checkpoint 协议。chunk 结果行在消费后写入，trajectory 在 `close()` 写入。 |
| RPC 与物理推进 | `deployment/hybrid/run_episode.py:132-148` | 当前 `predict` 同步返回后才开始推进仿真；未见异步 RPC 队列/取消接口。同步等待期间的外部物理推进不在此仿真器路径中。 |
| 项目墙钟与观测 | `deployment/hybrid/simulation.py:78-90,112-130`；`deployment/hybrid/run_episode.py:119-127` | wall deadline、`control_start` 和观测时间基于进程的 `time.monotonic()`；需要在恢复时重建期限语义。MuJoCo `data.time` 在当前 flat state 中，但未被项目 checkpoint 实际打包/回放。图像在 capture 时重新渲染，未见 renderer/camera/observable 缓存快照接口。 |
| 历史日志的重放材料 | [B 遥测审计](../../research/B/local_rua/audit-20261208.md) | 保存图像能与 15 条感知输出按 SHA 对上，但决策行缺独立图像摘要/EEF，VLA 双图、state、完整预测 chunk 和其消费位置缺失，不能从旧日志恢复任意分支。 |

## Gate 判定

当前源码可支持“MuJoCo 时间、qpos、qvel可写回”的探索，但不足以构成项目级完整 checkpoint：至少还需判断其它 `MjData` 字段是否相关，并处理 Python episode 字段、RNG 状态、控制器、router/deadline、在途 chunk/index、返回 observation 的归属、tracked object state 更新的幂等性和 wall deadline 重建。即使补齐序列化接口，也需要在固定状态与动作序列上做重复恢复回放，比较每步物理状态、相机像素、EEF/夹爪、任务 predicate、MuJoCo 时间和项目时钟；目前没有这类实证。

因此 Gate 0 仍不通过。flat9 局部探针已运行，但没有验证完整项目 checkpoint，也没有通过同 checkpoint 全状态回放；机器清单中的 `not_run_full_project_checkpoint_gate` 专指这些完整 gate。旧轨迹只能作受限时序与故障分析，不能作为可信的个体反事实标签。本轮没有启动分支采集、长仿真或训练。

## 证据来源

- [机器可读静态审计](../../../runs/A_local_rua_plan_audit_20261208/static_snapshot_audit.json)
- [B 独立静态源码覆盖](../../../runs/B_local_rua_audit_20261208/snapshot_source_audit.json)
- [A 独立复核](../A/local_rua/gate0-independent-review-20261208.zh-CN.md)
- [历史源码与回合证据](../../../runs/A_local_rua_plan_audit_20261208/evidence.json)
- [B 遥测审计](../../../runs/B_local_rua_audit_20261208/telemetry_audit.json)
- [首轮实验协议](first-experiment-protocol-20261208.zh-CN.md)
