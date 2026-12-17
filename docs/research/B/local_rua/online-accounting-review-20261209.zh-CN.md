# 在线 benchmark：B 账本交付与首批独立复核

日期：2026-12-09。A 统筹在线模型、runtime 和仿真；B 按本轮派发维护模型等待/token 账本与评测支持。当前协调入口是 [A/B 当日分工](../../../../coordination/B/online-benchmark-20261209.md)。不沿用旧 C 计划暂停本轮获授权工作，也不继承旧远程资源分配。

## 已交付

[账本](../../../../deployment/local_rua/evaluation/model_wait_ledger.py) 保留已给 A 的 `ModelWaitLedger(...).record_call(...)` 签名。新增重复 request ID 在写入前拒收、时间/usage/标志校验；缺失用量或阻塞区间不会变成零。汇总的 `model_wait_s` 是全部组件阻塞区间的并集，不能将组件等待直接相加。非 token 模型通过 `usage_applicable=False` 明确区分。

[12 项逻辑测试](../../../../deployment/local_rua/evaluation/test_model_wait_ledger.py) 全通过，包括重叠等待、后台不阻塞、缺失时延/usage、失败重试开销、供应商原 total、缓存输入、并发完整写入、重开保留数据、重复 ID、非法元数据及显式零用量。测试使用同进程共享实例；没有跨进程锁保证。[测试与源码 SHA 回执](../../../../runs/B_online_benchmark_20261209/ledger_validation.json) 和 [逐项日志](../../../../runs/B_online_benchmark_20261209/ledger_tests.txt) 已保存。

空账本只能说明没有记录，不能证明没有调用；实际评测需要与请求文件清单交叉核对。超时关闭的是客户端等待，不能断言服务器请求已经取消。服务端计算时间缺失时保持缺失，不用 RPC 时间替代。

## 沿用 A 在途版本，避免重复编辑

B 接单后发现协议和任务目录被另一写入方先行创建，独占创建保护已拒绝覆盖。当前沿用 [协议](../../../../deployment/local_rua/evaluation/benchmark_protocol_20261209.json) 的四个条件名：`rua_staged_online`、`rpent_online`、`rpent_flash_native`、`matched_unstaged_online`；保留已落盘目录的候选选择。本轮没有覆盖这两份 JSON 或 A runtime。后续条件取舍与任务运行由 A 决定。

[目录](../../../../deployment/local_rua/evaluation/benchmark_catalog_20261209.json) 的 base/swap/task/lan 四个 LIBERO long 套件共 40 个任务，BDDL 和 init 文件均存在，逐项 SHA 已核对。任务索引限定 `task_order_index=0`：十任务标准套件是恒等排列，变体按声明任务顺序。map 字典后面的动态别名共享名称列表，不代表变体 BDDL 内容相同。资产存在不等于在线策略支持。

当前目录中的 swap task 3、4、9 均出现在旧 package9 screen 源清单，所以只能称待审计候选，不能由 r2 训练 manifest 未匹配就认定从未见过。早期读取版本还包含 task 6，最终审计版本已不含它；B 未自行调整名单。既有协议也要求在正式留出评测前核验 checkpoint/计划来源和实际布局。

RPent Flash 的 planner stats 为零 token，只说明没有在线规划模型 token；它的视觉和 VLA 请求仍须分别核账。没有可用 Flash 计划时需保留不可运行/失败的可用性记录，不能把未跑基线写成零成本成功。

## 首批在线产物的只读复核

新增 [独立审计器](../../../../deployment/local_rua/evaluation/audit_online_preflight.py)，读取实际原响应、计划、账本、原图和历史目录，不发模型请求、不启动仿真。

| 对象 | 本轮核对结果 | 边界 |
| --- | --- | --- |
| A_online_plan_20261209_v1 | 1 次规划，3719 input + 82 output = 3801 reported total；3328 cached input；账本等待 3.5 s | 原始 usage 和生成计划与账本一致；只是 plan-only smoke |
| A_learned_perception_20261209_v1 | 1 次本地 ONNX，等待约 0.204 s；pipeline 约 0.188 s；token 不适用 | PNG 原像素摘要与 original_pixel_sha256 一致；不是目标准确率证明 |

[机器审计回执](../../../../runs/B_online_benchmark_20261209/preflight_review.json) 绑定目录/协议、任务文件、原请求/响应哈希及规划/视觉汇总。原始 RGB 和预处理像素摘要分别保留，不能混为同一个摘要。这里只复核日志数值和输入身份，未提供独立计时仪器证明。

已给 A 的具体接入建议：`PlannerClient.ask` 在响应读完后立即记录 ready 时刻，再落盘和解析 JSON；账本的完成时刻使用 ready 时刻。早期代码 finally 的 end 包含落盘/解析，不能作为排除纯 IO 后的精确模型等待。格式错误仍需保留响应 usage 和失败状态。视觉路径在 capture 完成后开始计等待，保存文件在完成计时之后，方向一致。B 没有跨范围改 A 客户端。

A 的活动客户端于本轮改为 `raw_response = handle.read(); ready_s = time.monotonic()`，随后解析/落盘，finally 使用 ready_s。B 新增 [2 项集成验证](../../../../deployment/local_rua/evaluation/test_planner_accounting_integration.py)，模拟 3 秒网络响应及额外 20 秒写文件，等待仍为 3 秒；另验证无效模型 JSON 仍保存原 usage、失败状态和响应完成时间。两项通过，不发生真实网络/模型请求。与 12 项账本测试合计 14 项。dev1 的运行归档在这次改动之前，不能把活动代码修正写成其历史计时已被追溯修复。

## 首完整在线回合在途：native success 门控需 A 处置

写报告后发现 `runs/A_online_staged_20261209_dev1` 已启动。B 未触碰其进程。其归档 `online_pipeline.py` 的 chunks、approach、staged、reactive 中，多处读取 `self.sim.success` 作为动作/阶段终止条件；旧 `LocalSimulation.step` 还在原生成功后拒绝后续动作。虽然不是用隐藏物体位置定位，仍是原生成功信息影响在线执行，与当前 evaluator-only 协议和 `truth_for_control=false` 不一致。

已把具体源码位置及 [机器核查](../../../../runs/B_online_benchmark_20261209/dev1_native_stop_review.json) 交 A。建议保留 dev1 为 oracle-stop 开发诊断；在 A 的新适配器隔离底层门控，或由 A 明确选择全比较臂统一的 oracle-stop supervisor 并披露该权限。仅删除顶层判断不够。B 不修改共享旧 hybrid 行为，也不停止 A 的实验。完整 episode 尚未结束，不能据当前阶段或短动作声称成功率/成本比。

## 验证与接续

三份 B Python 源码 Ruff/format 检查通过；账本测试 12/12。目录/协议 JSON 可解析，40 对 BDDL/init 文件哈希与首批真实请求/图像核验通过。初次静态 map 读取没有展开末尾 aliases，报 KeyError 且未写产物；补齐已审源码的别名处理后核验通过。另一轮创建 JSON 因并发文件已存在而拒绝写入，随后沿用已有文件。审计器的行长/format 检查问题已修正，没有改原始 run。

复核命令：

```powershell
.\.venv\Scripts\python.exe -m unittest -v deployment.local_rua.evaluation.test_model_wait_ledger
.\.venv\Scripts\python.exe -m deployment.local_rua.evaluation.audit_online_preflight --out runs/B_online_benchmark_20261209/new_preflight_review.json
```

审计输出拒绝覆盖旧文件。B 已通过当日分工文件及 A requests 提交接口、进度、并发写入提醒、计时建议与 native 门控问题。已从共享目录发现首个完整在线回合在途，但尚无其终态，也未将自己写出的消息当作 A 已读回执。本交付不阻塞 A 继续 runtime。下一项核验是终态请求清单与账本全覆盖、操作/模型等待分离，以及 native scorer 没有进入在线特征。当前没有完整成功率/基线比值，不宣称 0.1 目标达成。
