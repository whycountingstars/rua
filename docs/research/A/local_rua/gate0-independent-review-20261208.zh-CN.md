# Gate 0 独立源码复核补充

日期：2026-12-08。范围：独立只读检查当前 Gate 0 静态审计材料与相关源码；未运行仿真、模型、GPU 或控制动作。

## 复核结论

主审计对 MuJoCo 时间、项目墙钟、Python 状态、路由 TTL、同步 VLA chunk 与未完成的 replay 证据边界修订后基本准确。当前 `robosuite.utils.binding_utils.MjSimState.flatten()` 只由 `time, qpos, qvel` 组成，`set_state_from_flattened`也只写回这三者；不能把“含 MuJoCo 时间”扩大解释成“完整 MuJoCo data snapshot”。该实现声称 `model.na == 0`，但目前也没有对 qacc warmstart、控制输入/外力、mocap、约束激活等其它 MuJoCo data 字段逐项保存/恢复的证据。对本 LIBERO 场景它们是否有活动作用需实测/按模型核查，故应记录为待审，不预设它们导致回放失败。

`regenerate_obs_from_state`确实按顺序 set flat state、forward、调用 success checker、post-process、强制刷新 observables、返回新 observation。checker 返回值被忽略；`bddl_base_domain._post_process()`会对 `tracking_object_states_change`逐个调用`update_state()`，所以恢复会再次调用任务对象状态更新逻辑。其是否幂等、会否改变任务 bookkeeping/物理状态，需要具体任务实现与实验验证。使用该 API 的调用方还必须接收并重新赋值返回 observation；现有 wrapper 本身不会更新 `LocalSimulation.obs`。

项目级快照仍缺多个彼此独立的 Python 状态：`LocalSimulation.steps/success/obs/trajectory`、HandoffRouter 的阶段和 pending/active 事件、单调时钟 TTL 与预算起点、控制器对象状态、VLA 同步返回后的局部 chunk 与消费位置。chunk call row 在动作消费后写出，trajectory 在 `close()`时统一落盘，因此崩溃恢复无法仅依赖实时日志还原消费边界。RPC 路径是同步调用，静态代码中没有异步队列或取消 API；这不代表网络端没有请求状态，只说明本地 runner 没有暴露可快照的异步取消协议。

## 对主审计表的补充建议

1. 将 MuJoCo 项命名为“flat state：time/qpos/qvel”，明确不包含完整 `MjData` 快照。
2. 加一行“MuJoCo其它 data 字段（例如 warmstart/control/外力/mocap 等）”：未逐项审核、未在 flat state 中序列化；按具体任务确认是否相关。
3. 将 postprocess 结论写为“会再次调用 object-state update；幂等性/恢复等价未验证”，而不是声称状态必然被改变。
4. 加一行恢复 observation 所有权：wrapper 返回新 observation，调用方需更新 `LocalSimulation.obs`。
5. 保留 trajectory/chunk 日志持久化时点；这会影响中途崩溃或 branch restore 后的审计边界。

本轮不证明任何 checkpoint/replay 等价。机器审计中五项 replay 仍应为 `not_run`，Gate 0继续未通过。
