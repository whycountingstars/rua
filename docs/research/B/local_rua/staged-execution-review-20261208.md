# 阶段执行与物理局部恢复：B 独立核验

日期：2026-12-08。对应主会话最新授权的长任务阶段化执行与异常局部恢复。A 负责真实仿真适配和运行，B 沿用已落盘阶段引擎接口，补充独立契约回归和只读产物审计。B 没有启动仿真、模型或 GPU。

## 交付与逻辑验证

阶段使用 `Stage(id, subject, effects, requires)`；`effects` 表示后续阶段仍需保持的结果。临时抓持状态不应当作完成放置后仍须保持的效果。`Check` 区分 pass/fail/unknown；unknown 阻塞，fail 才允许有限恢复。每次执行和恢复后检查全部已完成阶段及当前阶段，恢复次数按阶段在整个计划中累计。

已有 [6 项引擎测试](../../../../deployment/local_rua/runtime/test_stage_engine.py) 加上 B 新增的 [7 项契约测试](../../../../deployment/local_rua/offline/test_stage_engine_contract.py) 合计 13/13 通过。新增案例覆盖恢复中途报错、正常路径无需恢复、历史效果未知且当前失败、多个效果只修失败项、后续再次破坏时不刷新恢复预算、零恢复预算和错误 check 返回类型。执行或恢复中断后，`completed` 不使用动作前的旧检查证明当前成果。

[机器回执](../../../../runs/B_staged_engine_20261208/verification.json) 保存测试数、结果和三个受测源码 SHA；[完整日志](../../../../runs/B_staged_engine_20261208/tests.txt) 可查各项测试。

## 真实仿真结果

三次均是 LIBERO 10/task7/seed0，人工计划先放 alphabet soup，再放 cream cheese。动作与检查明确使用仿真真值，没有在线 4B、VLA 或大模型请求。

| 运行 | 步数 | 奶酪恢复次数 | 最终阶段结果 | 原生任务成功 |
| --- | ---: | ---: | --- | --- |
| normal_v2，无故障注入 | 1608 | 1 | 两阶段完成 | true |
| miss_recover_v1，奶酪抓取偏移 9 cm | 1636 | 1 | 两阶段完成 | true |
| miss_stop_v1，相同注入、禁用恢复 | 1027 | 0 | 保留汤罐，在奶酪阶段停止 | false |

normal_v2 本身也需要一次恢复，不能表述为无恢复成功基线。它与后两次的归档适配器区别仅是新增可配置恢复预算：默认由 1 改为 2；实测均只恢复一次。两个注入组使用完全相同的归档源码。

抓空恢复在第 1027 步开始，随后 609 步全部归属于奶酪的 physical_recovery。汤罐阶段没有重新执行，恢复后两阶段均重新检查并通过。恢复期间汤罐的位置最大变化约 0.144 mm，不能说它逐位保持静止。无注入运行的奶酪恢复为 582 步。

两注入组前 1027 步的主体、阶段、attempt、仿真时间和原生评分完全一致；动作最大绝对差约 4.77e-12，EEF 坐标约 2.39e-13 m，汤罐约 1.01e-13 m，奶酪坐标完全一致。它们是两个新建环境的同 seed 诊断，不是同 checkpoint 分叉或独立布局统计。

## 核验方法与产物

[只读审计器](../../../../deployment/local_rua/offline/audit_staged_simulation.py) 逐行检查动作连续性、7 维有限归一化输入、0.05 s 仿真时间增量、engine_result 与 events 对应、执行/恢复计数、oracle 效果阈值、恢复后的历史效果复查，以及归档源码哈希。对归档 `OracleSimulationAdapter` 的 AST 检查没有发现直接 reset/restore/set_state 调用；这不是完整调用图或全内部状态证明。

- [三场景回执](../../../../runs/B_staged_engine_20261208/scenarios_review.json)
- [注入组前缀数值对比](../../../../runs/B_staged_engine_20261208/miss_pair_prefix.json)
- [视频与关键帧核验](../../../../runs/B_staged_engine_20261208/media_review.json)

三个 MP4 分别逐帧解码 812、826、518 帧，均等于控制步二分采样加关键帧的预期数；21 张关键帧和 3 张 overview 均可解码。已实际查看抓空恢复的 overview，画面与阶段时间线一致。Ruff/format 通过。

复跑文件审计：

```powershell
.\.venv\Scripts\python.exe deployment/local_rua/offline/audit_staged_simulation.py --run runs/A_staged_sim_20261208_normal_v2 --run runs/A_staged_sim_20261208_miss_recover_v1 --run runs/A_staged_sim_20261208_miss_stop_v1 --out runs/B_staged_engine_20261208/new_review.json
```

输出使用独占创建，拒绝覆盖旧回执。初次审计器 lint 因相邻项 zip 缺 strict 参数报错，改为 pairwise 后通过；日志核验本身通过，没有修改原始运行产物。此前向引擎与原测试文件追加的补丁因文件已并发更新而未应用，改在独立 offline 文件新增测试，保留主会话当前代码。

## 结论边界

本包支持人工双阶段任务的持续效果复查和通过真实机械臂动作实现局部恢复。不能推广为长任务成功率、视觉状态识别、在线 VLA 能力、费用或十倍加速；没有与从头重启作成本对照。oracle 的 lifted/held/released 几何判据也不是已校准的视觉诊断器。完整 checkpoint、异步队列和 matched-branch Gate 0 不因本包而通过。
