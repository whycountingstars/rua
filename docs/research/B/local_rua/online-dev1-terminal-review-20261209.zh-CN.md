# 在线 dev1 终态独立核账

日期：2026-12-09。A 继续负责在线运行和实验取舍，B 按最新指示复核终态，不运行模型、仿真或 GPU，不覆盖在途 runtime 和矩阵结果。当前交接入口：[当日协作记录](../../../../coordination/B/online-benchmark-20261209.md)。

## 结论与计分

两个开发回合均有可信落盘的 `environment_success=true`，分别记原生成功 1/1。staged 的 `persistent_effect_unresolved` 表示持久效果复查未完成，单列为管线阻塞，不能改记原生失败。采用 A 最新确定的原生成功终止 supervisor 边界；不将其描述为完全没有评分信息参与执行停止的系统。

| 开发回合 | 原生成功 | 管线状态 | 动作步 | 总 token | 模型等待 / s |
| --- | --- | --- | ---: | ---: | ---: |
| staged dev1 | true | persistent_effect_unresolved | 498 | 23751 | 586.778 |
| reactive dev1 | true | execution_finished | 295 | 11633 | 547.266 |

任务均为 `libero_10/task7/seed0`。原始初始图像 SHA 相同，初始物理状态 SHA 不同；未存初始 flat 原数组，无法复算差异幅度，不能假定仅为浮点噪声。归档 pipeline 和 planner 也存在版本差异，reactive 运行还与部署传输重叠。按照已落盘严格配对规则，匹配对数为 0，不输出方法成本比值，不由这些个例推断提速或总体成功率。[A 已导入矩阵报告](../../../../runs/A_online_matrix_imported_20261209/report.zh-CN.md) 保持这一口径。

## 逐请求、动作与图像核验

[B 审计器](../../../../deployment/local_rua/evaluation/audit_online_episode.py) 从原始 JSONL 重算账本，并与 `result.json` 及末条 episode_finished 事件逐项一致。

- 168 次调用：staged 106、reactive 62。
- 9 份有 token 的请求原响应，input/output/cached/reasoning/total 与归一化账本逐项一致；缓存输入不从总 token 扣除，reasoning 不重复加到 provider total。
- 159 条 VLA 调用与 chunk 事件一一对应，793 步执行动作连续，执行数量与 chunk executed 总和一致；staged 末块 2 条未执行动作保留在 discarded 计数。
- 原始初始 PNG 的像素 SHA 与回合记录一致。
- 两段 MP4 完整解码 100 和 60 帧，符合初始帧加每 5 步录像的规则；两回合最终主视角/腕部 PNG 可读，已实际查看最终主视角。
- 对保留的运行源码副本计算 SHA，绑定到派生审计回执，未修改原始文件。

机器结果：[episode_review_dev1.json](../../../../runs/B_online_benchmark_20261209/episode_review_dev1.json)。

VLA 请求等待占 staged 总模型等待的 94.45%，reactive 的 97.17%；VLA 单请求 p50 分别约 4.899/5.563 s，p95 约 9.120/23.070 s。这只说明两个回合的开销构成，不将 reactive 的网络/部署干扰归因于策略。

staged 运行归档客户端仍将响应保存/解析计入等待，reactive 的归档已记录响应 ready 时刻。此前活动客户端通过的修正不能追溯改写 staged 历史时间。

限制：VLA 全部原始输入/完整返回 chunk 没有归档，当前仅核验账本与事件、已执行动作的一致性；没有独立逐动作墙钟区间，无法单独证明所有操作时间排除；运行 source 副本没有包含传递依赖 `deployment/hybrid/simulation.py`。后续 A 的新批次可保存初始 state 数组、实际 BDDL SHA、该依赖源码和模型原始请求/返回，并在无部署传输干扰时冻结比较条件。B 不要求覆盖旧回合或改变 A 的资源安排。

## 双视角 4B 的失败归因

独立读取两组 summary、model_wait 和已有原始响应，账本重算一致。[双视角回执](../../../../runs/B_online_benchmark_20261209/stagevision_dual_review.json)。

| 诊断组 | 结果 | 已知总 token | 等待 / s | 可支持的结论 |
| --- | --- | ---: | ---: | --- |
| dual v1 | 4 条 JSONDecodeError | 1074 | 49.422 | 输出协议未通过；3 条 finish_reason=length，1 条 stop |
| dual v2 | 4 条 HTTPError | 未知 | 1.844 | 无完整模型响应，不能判断视觉能力 |

dual v1 的第 2 条末尾有带 pass 的 JSON，但前面有解释文本；原调用器严格解析失败。不能事后宽松提取改写原始分数，也不能把四条工程解析失败解释成视觉准确率 0/4。dual v2 的四条缺失 usage 保持未知，不能按 0 token 计算收益。A 活动 parser 已接受单词 PASS/FAIL/UNKNOWN，这不改变历史运行状态，也不保证服务已接受新请求。

## 交付与验证

新审计器实际完成两个终态的全量文件复核，Ruff/format 通过。初次 lint 的 unused import/行长问题已修正；没有重跑模型、清除失败或改写历史产物。原账本 12 项测试、规划计时 2 项集成验证和另一已交付矩阵的 9 项测试沿用各自证据，本次没有为相同代码反复运行无关测试。

复跑文件核查：

```powershell
.\.venv\Scripts\python.exe -m deployment.local_rua.evaluation.audit_online_episode --run runs/A_online_staged_20261209_dev1 --run runs/A_online_reactive_20261209_dev1 --out runs/B_online_benchmark_20261209/new_episode_review.json
```

输出使用独占创建以保留原回执。B 已将计分更正、168 次核账、配对不成立原因和 4B 失败分类写入当前协作入口，供 A 下一阶段使用。原生 RPent、原生 Flash 和跨 benchmark 家族的正式对照仍未完成，本交付不宣称它们已被当前开发消融替代。
