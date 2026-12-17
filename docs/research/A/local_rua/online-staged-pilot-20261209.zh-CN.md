# 在线分阶段管线：LIBERO-PRO 开发试点（2026-12-09）

本轮在本地 Windows/MuJoCo 上运行 LIBERO-PRO `libero_10` task 7、seed 0，动作调用远程 LIBERO-130 π0.5。策略分别是按阶段派发 VLA、每轮由 GPT-5.6 reactive 指示 VLA。不是 RPent 论文复现，也不是独立 benchmark 家族比较；任务位于训练暴露候选集，任务只用于开发。

## 结果

| 条件 | 原生成功 | 管线状态 | 动作数 | 视觉/规划 token | 模型等待 | 仿真step调用耗时 |
|---|---:|---|---:|---:|---:|---:|
| staged | 1/1 | 持久效果末次复查因预算未解决 | 498 | 23,751 | 586.778 s | 6.346 s |
| reactive | 1/1 | 正常结束 | 295 | 11,633 | 547.266 s | 3.578 s |

两次初始 agentview RGB 像素 SHA 相同，但已记录的 MuJoCo flat state SHA 不同；严格配对程序将该组排除。因此表格是两个独立开发回合的描述性数字，不可以用它们计算配对比率或归因模式效果。该初始flat-state摘要不同的成因未查明；目前也未把 VLA policy state 单独散列留存。两个模型等待总量均主要由 VLA 构成（staged 554.232 s，reactive 531.782 s）；π0.5 RPC 的服务端推理明细本轮未接通，客户端墙钟涵盖 RPC/序列化/网络，不能全部归因 GPU inference。每次只返回5动作。动作step计时不含等待模型，但也不等同现实机械运动时间。

4B 验收探索中，单视角四例共468 token/38.107秒，四次都回答 `FAIL`，其中两个是已完成放置，正确2/4。双视角四例共1074 token/49.422秒，服务端报告推理34.807秒；四次都生成解释文本后到达输出长度上限，JSON不可解析，因而0/4可用判定。一次更短的8-token重试时远端服务已不可连，四次请求计失败，usage未知，不能补成零token。这些小样例不估计总体识别率；当前管线保留 GPT-5.6 验收。当前任务中的 GPT 验收让汤罐和奶酪先后通过，最后一次持久复查因预算耗尽返回 unknown，故`environment_success=true`与`status=persistent_effect_unresolved`并存。汇总把原生判分、管线完成度分列。

## 管线

高层模型分解出单主体 stage，π0.5 执行动作块；阶段边界把双视角交给视觉判定，只有 `pass` 才提交完成阶段。后续重查既有阶段，如失败会仅恢复对应主体；`unknown` 或预算耗尽会阻塞。另有 local learned detector/RGB-D bounded approach 开关，但本轮未用 `--approach`，所以此两回合并未实测该路线。原生 LIBERO success 仅作终止 supervisor/报告，不传给规划器或 VLA；这个共享 terminal policy 权限需在未来比较中固定。

## 证据

- [staged 原始结果](../../../../runs/A_online_staged_20261209_dev1/result.json)
- [reactive 原始结果](../../../../runs/A_online_reactive_20261209_dev1/result.json)
- [导入两回合后的严格配对汇总](../../../../runs/A_online_matrix_imported_20261209/report.zh-CN.md)
- [staged 分阶段事件与视频](../../../../runs/A_online_staged_20261209_dev1/events.jsonl)
- [双视角 4B 测试](../../../../runs/A_stagevision_dual_20261209_v1/summary.json)及服务过期后的[重试记录](../../../../runs/A_stagevision_dual_20261209_v2/summary.json)
- [批次/配对规则](../../../../deployment/local_rua/evaluation/benchmark_protocol_20261209.json)、[目录候选](../../../../deployment/local_rua/evaluation/benchmark_catalog_20261209.json)、[B 独立复核](../../../../coordination/B/online-benchmark-20261209.md)

## 未完成

现有结果没有证明相对 RPent 显著领先，也未达到 0.1 token/等待比。remote simulator 的资产封装完成，但当轮远程 SSH/SFTP 未确认上传，因此没有服务器仿真成绩。接下来先固定终态计分与视觉验收响应协议，再做多初态严格匹配和在线原始 RPent 条件；其他 LIBERO-PRO suite 变体仍属同一 benchmark 家族。RoboSuite/RoboCasa/RoboTwin 等需要本轮不存在的策略适配和依赖，不能把资产目录候选写成已测结果。
