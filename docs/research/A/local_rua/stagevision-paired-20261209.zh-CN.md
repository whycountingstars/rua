# 4B 与 GPT 视觉验收配对冒烟测试

日期：2026-12-09

## 条件

从 `runs/A_stage_demo_20261208_v1/normal` 固定选取四个历史状态，分别是 alphabet soup 和 cream cheese 的放置前、放置后。每例向两模型发送相同的主相机与腕部相机 PNG，以及完全相同的 system/user 文本。运行前确定标签，两个放置前为 fail，两个放置后为 pass。零仿真动作。模型按每例先4B再GPT的顺序串行请求。

4B 为 `DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B`，204 节点 RTX 2080 Ti（PCI 89:00.0）单卡 BF16 Transformers 5.3.0，健康报告记录权重加载 179.220 秒、无缺失或意外权重键。GPT 为项目当前配置的 `gpt-5.6-sol`，API 兼容端点 api.openlux.ai。

## 结果

| 模型 | 正确 | 原始总 token | 缓存输入 token | 等待模型响应 |
| --- | ---: | ---: | ---: | ---: |
| PyRUA-Lean Coder 4B | 4/4 | 916 | 0 | 34.445 秒 |
| GPT-5.6-sol | 3/4 | 15,268 | 13,312 | 21.973 秒 |

GPT 按服务返回统计的非缓存 token 为 1,940。4B 少用 token，但本轮服务等待较久。GPT 的唯一错误是 alphabet soup 已放入篮中仍判断 fail。4B 的单视角前测为 2/4，提示双视角及本轮提示词与判断变化有关，不能从此四例分别归因。

## 边界

全部样本来自同一个由仿真真值适配器执行成功的回合。四个图像状态不是独立任务、独立布局或benchmark episode。结论仅是固定图像上的零动作验收冒烟比较，不代表长程任务成功率、跨任务优势或实际流程端到端收益。当前两个模型计入各自 API/本地服务报告的 total tokens。缓存输入同时属于 GPT 原始总 token，故同时报告缓存量和非缓存数值。

## 工件

- `stagevision_paired.py` 为复跑入口。
- `health_4b.json` 记录权重和运行时配置。
- `paired_cases.jsonl` 绑定每例两个视角的 SHA256、问题文本、预期、原始模型响应、token usage 和客户端等待。
- `summary.json` 是按上述记录重新汇总的结果。

测试顺序为先4B再GPT，存在固定次序与服务热身效应。需要跨任务研究结论时需扩大至冻结的新任务集并重复配对。
