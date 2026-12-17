# LIBERO-PRO partial restore smoke

日期：2026-12-08。结果：**flat-state 恢复 smoke 未通过 Gate 0。**这是一次本地工程诊断，不是 benchmark 或策略成绩。没有模型调用、GPU、VLA 或策略选择器。

## 条件

- 环境：当前 Windows 任务 `.venv`，LIBERO-PRO `libero_object_swap` task 0、seed 0；通过现有 `D:/RUA_Local` 英文路径联接访问资产。
- 控制输入：从 `LocalSimulation` 初始化后的 step 0 保存 MuJoCo flat state；执行 8 个完全相同的 `[0,0,0,0,0,0,-1]` 固定动作，记录后调用 `regenerate_obs_from_state(flat_state)`，显式接收返回 observation，再执行相同 8 个动作。
- 诊断脚本：[snapshot_replay_probe.py](../../../deployment/hybrid/snapshot_replay_probe.py)。最终阶段报告：[report.json](../../../runs/A_snapshot_replay_probe_20261208_staged4/report.json)，原始数组：[NPZ](../../../runs/A_snapshot_replay_probe_20261208_staged4/restore_component_arrays.npz)，差异摘要：[JSON](../../../runs/A_snapshot_replay_probe_20261208_staged4/component_summary.json)。
- 探针仅恢复 flat state 并将 observation 重新赋给 runner；未显式恢复 environment counters、observable 状态、RNG、controller、task bookkeeping 或 renderer。因而结果用于检测 flat restore 的缺口，不是完整 checkpoint 验收。

## 结果

| 指标 | 观测 | 含义 |
| --- | --- | --- |
| 回放动作 | 8/8 使用相同输入序列 | 只验证脚本送入的固定动作相同，不是策略动作一致性实验 |
| MuJoCo flat state | 每步最大绝对偏差约 `2.27e-15`；MuJoCo time 差为 0 | `time/qpos/qvel` 在该序列中数值重合 |
| EEF | 最大绝对差约 `5.55e-17` | 该序列中机器人末端位置数值重合 |
| 项目时钟 | checkpoint `timestep=15`；baseline 到 23，flat restore replay 到 31；helper 返回后、尚未执行动作时 `env.timestep` 已不匹配，`env.cur_time` 相差 0.4 秒 | flat MuJoCo time/qpos/qvel 无法恢复 robosuite Python timestep/cur_time |
| Helper 返回边界 | flat state 最大差 0；helper 返回后的 43 个 observable 中 41 个 timer 改变（最大约 0.002 秒），19 个 value digest 改变，sampled 标志均相同 | 变化已出现在动作重放之前，定位到组合 restore helper 路径；helper 内部含 forward、success check、postprocess、forced observable refresh，尚未隔离具体子步骤 |
| Main RGB | 干净同 seed 基线 8/8 SHA 相同；restore replay 6/8 相同，另外两帧 mean absolute pixel error 为 `6.10e-5` 与 `1.37e-4` | 单点结果显示差异与 restore helper 路径相关；仍需更广布局/seed 检查 |
| Wrist RGB | 干净同 seed 基线 8/8 SHA 相同；restore replay 0/8 SHA 相同，mean absolute error 范围约 `1.53e-5` 至 `1.89e-3` | 逐步图像来自 observable/cache；当前不把差异归为单独的 renderer 缺陷 |
| 同 checkpoint 重复 render | checkpoint 无 step/restore 下，agentview 与 `robot0_eye_in_hand` 各连续渲染两次，SHA 相同、MAE 和 changed-pixel fraction 均为 0；新建同 seed 环境也复现初态两相机 SHA | 该初态下 renderer 和干净初始化可重复；不是整段 no-restore 统计噪声分布 |
| 干净同 seed 动作重复 | 第二个全新环境初始 flat state 最大差约 `2.99e-14`，env timestep/cur_time相同；8步 flat state 最大差约 `3.13e-14`，两相机 8/8完全一致 | 单 seed 的一对干净重复足以作本 probe 对照，不估计多 seed 方差 |
| 墙钟与资源 | flat9 三段约 12.92 秒；staged4 约 12.99 秒；无 GPU；staged4 含 raw NPZ 约 4.8 MB | 单次条件不代表稳定任务成本 |

## 恢复 helper 的阶段变化

staged4 在同一 task 0/seed 0 环境中执行 baseline 后，逐项复现 `regenerate_obs_from_state()` 的源码顺序，并在每个阶段保存数值 arrays。原始阶段记录包含 944 arrays，见上方 NPZ 与 manifest。

| 阶段变化 | 数值数组差异 | 观测结果 |
| --- | ---: | --- |
| checkpoint → baseline 执行 8 动作后 | 72 项 | `ctrl`、`qacc_warmstart`、project state、27 个 cache、27 个 observable value、4 个 controller 数组、11 个 robot buffer 改变；task `site_rgba` 与记录的 RNG 状态未变 |
| baseline 状态 → 仅写回 flat state | 0 项 | 项目时钟、`ctrl`、controller、robot buffers 和 cache/observable 仍是 baseline 后状态；flat write 没恢复这些组件 |
| flat write → `sim.forward()` | 1 项 | `qacc_warmstart` 被更新，`ctrl` 未变化 |
| forward → success check → postprocess | 0 项 | 此 task/状态下，已记录字段未变；不能外推到其他任务 |
| postprocess → forced observable refresh | 54 项 | 27 个 cache 和 27 个 observable value 更新；41/43 个 sample timer 约变化 0.002 秒 |
| observable refresh → observation build | 0 项 | 已记录数组没有额外变化 |

这些数据把变化定位到恢复流程的几个阶段，但 success checker 内部、未记录的 task/MuJoCo 字段和其他布局仍未审计。当前结论只适用于该 task/seed。

## 候选 checkpoint 字段组合对照

在 staged4 找到恢复变化所在阶段后，我用三组不同的 task 0 seed 初态重复了候选恢复，共两臂 × 每个初态 10 次 × 每次 8 个固定动作。三个初始 main RGB 和 MuJoCo flat-state SHA 各不相同，clean same-seed 重复的初态与逐步两路相机都可精确复现。

| 候选恢复臂 | 捕获与恢复内容 | 完整固定序列匹配 |
| --- | --- | ---: |
| `captured_candidate_bundle_without_controller_robot_arrays`（原始标签：`clock_observation_only`） | flat MuJoCo state；所采集的 `ctrl/act/force/mocap/userdata/eq_active/qacc_warmstart`；project clock/steps；已采集 task object-state/site 数组；记录的 RNG 状态；observable 值/timer/cache；`LocalSimulation.obs`。该臂只跳过采集到的 `controller/*` 与 `robot/*` 数值数组。 | 30/30 次 |
| `captured_candidate_bundle_plus_selected_controller_robot_arrays`（原始标签：`clock_observation_controller_robot`） | 上述候选 bundle，再加所采集的 `controller/*` 与 `robot/*` 数值数组；不代表完整 controller、robot 或 gripper Python 状态快照。 | 30/30 次 |

每 seed、每 arm 的 10 次序列均逐步检查动作步、MuJoCo flat state、MuJoCo/project clocks、EEF/夹爪数值、observable摘要和main/wrist RGB SHA；所有记录指标匹配。它不表示逐步核验了全部辅助 MjData、所有 controller/robot/task/RNG 内部字段、实际送入 MuJoCo 的每个 `ctrl`，或 depth 数组。合计 60 条序列、480 个动作步。每个 seed 的重复在同一个环境实例中依次恢复和执行，false 臂的 controller/robot 数值数组在重复间继续演化；**不是 60 个独立样本**。总运行墙钟约 46.0 秒，原始运行文件约 25.0 MB。机器汇总保留每个 arm 的 `raw_arm_label` 并增加 `canonical_arm_name`，见[候选 ablation summary](../../../runs/A_snapshot_replay_probe_20261208_candidate4_summary.json)；单 seed 原始报告中的arm标签保持原样，见 `runs/A_snapshot_replay_probe_20261208_candidate4_seed{0,1,2}/report.json`。

这是单个 LIBERO-PRO task 的三组 seed-distinct 初态工程对照，不等同三个经 benchmark/layout 审核的独立布局。两臂都 30/30 仅说明已捕获字段在这个固定动作协议和已报告指标下可重放；额外恢复所采 controller/robot arrays 没有改善这些指标，不能据此判断完整 controller/robot 状态普遍不必要。完整 `MjData`/任务状态、VLA/异步队列、延迟语义和其他任务仍未验证，Gate 0 继续未通过。

## 判断与下一步

这次 smoke 证实现有 flat restore 在该短序列中可以重现 MuJoCo flat state 与 EEF 数值，但不能恢复项目时间和 observable 状态。干净同 seed 重复的动作/图像一致；组合 restore helper 返回后，时钟和 observable 已变化，图像随后也不再完全匹配。因此可将差异定位为 restore helper 路径，但不能进一步归因到 forward、postprocess 或 observable refresh 中的某个子步骤。仅一个任务/seed，Gate 0 保持未通过，不生成分支标签。

下一步审查 candidate restore 所依赖的数组白名单，补充未覆盖的 full MuJoCo/task/RPC state，并在其他任务族核对差异。若要测字段必要性，需单项移除后比较失败原因；目前两臂高度重叠，controller/robot 是否必要没有被识别。Gate 0 完整验收仍需要经布局审核的 checkpoint 重放和队列/时钟语义审计。

首次尝试因 robosuite 从中文路径构造 STL 路径而在场景加载前失败；资产文件存在，探针进程内切到英文路径后加载成功。另一次完整执行动作后因 NumPy 数组不能 JSON 序列化而未落报告；加入 staged restore 后又因 observation wrapper 层级与中英文路径别名先后失败。修复后 staged4 保存阶段报告、raw NPZ 与摘要。失败/不完整目录保留。
