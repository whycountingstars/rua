# B第三包：自回归延时与输出协议配对

2026-12-03，已完成。本包配合A的端到端延时与非自回归小头工作，B实测现有Coder解码链路，不训练、不接动作。**短协议减少模型墙钟时间，但可见目标命中下降，未达到保持可靠性的十倍端到端目标。**

固定24查询/6张1024 RGB，3任务×2相机、18 visible/6 absent，来自已知冻结v3，仅是诊断。每查询完整四字段JSON（max192）与compact（max32）配对，偶数查询full先、奇数compact先。温度0、text→image、原Coder checkpoint、BF16/SDPA、单3090，processor min65536/max589824。不按结果改prompt或样本；两个协议同时改变提示和输出契约，不能把差异只归于长度。

compact只允许`V x y`、`A`、`U`，分别表示可见目标内归一化点、absent、occluded/unknown。严格解析，不剥围栏或清洗多余文本，不伪造bbox。两条件均按原mask评anchor；absent必须明确absent，unknown不能算正确absent。没有依据本次查询名自动确认身份。

| 指标 | full JSON | compact |
| --- | ---: | ---: |
| 查询/严格格式 | 24 / 21 | 24 / 24 |
| 可见目标命中 | 8/18 | 5/18 |
| absent正确 | 1/6 | 6/6 |
| 全部semantic正确 | 9/24 | 11/24 |
| absent误报visible | 2/6 | 0/6 |
| 节点内总时延p50 / p95 | 9.351 / 11.812秒 | 1.290 / 2.200秒 |
| 节点内时延总和 | 202.570秒 | 32.828秒 |
| CPU图像/processor p50 | 0.104秒 | 0.102秒 |
| host→GPU同步传输p50 | 0.0081秒 | 0.0077秒 |
| generate→首token p50 | 0.633秒 | 0.640秒 |
| 请求起点→首token p50 | 0.741秒 | 0.743秒 |
| 首token后decode p50 | 8.581秒 | 0.519秒 |
| 逐token间隔p50 | 0.0936秒 | 0.0939秒 |
| input / output token | 17166 / 1886 | 16494 / 168 |
| 错误/输出预算触顶/缺usage | 0 / 0 / 0 | 0 / 0 / 0 |

总时延比0.16206，即本节点模型阶段约6.17倍加速，未到0.1。输出token比约0.0891，但包括输入的请求总token比为16662/19052≈0.8746；不能称总token降到十分之一。约89.8%的full总时延发生在首token之后，CPU预处理约1.4%；compact中CPU预处理占约7.7%，首token之前成为更大部分。上述分量按均值/总和计算，不能直接相加不同分量的p50。

逐对结果为6条双方正确、10条双方错误、5条compact新增正确、3条compact失去正确。五个新增正确全是absent；丢失的是t0腕相机alphabet_soup、t2 agentview milk、t2腕相机basket。最后一个由full正确可见变成`A`；全部visible中compact另有错误拒答。总semantic分数提高不能掩盖可见定位下降，也没有证明原生任务成功率。

完整JSON的24条原始文本、24个像素摘要与B2 Coder基线逐字/逐图相同。计时或运行环境变化没有在这24条中改变full输出，但不证明未来所有输入一致。全部响应及逐对正确性见[配对审计](../../../runs/B3_evaluation_20261203/paired_audit.json)和[原文对照](../../../runs/B3_evaluation_20261203/responses.md)。

![节点内时延分量和定位质量](../../../runs/B3_evaluation_20261203/latency_quality.png)

计时使用BaseStreamer对每个生成token同步GPU，记录CPU处理、传输、首token、后续间隔、文本decode、总量。包括EOS token；首token时间是生成步骤墙钟，不能直接命名为纯视觉编码或纯prefill。scope不含SSH/HTTP、planner、工具往返、队列、机器人运动或模型首次加载，不是端到端时延。模型加载另记79.440秒；48视觉请求峰值allocated8924.32MiB、reserved8972MiB。

正式视觉请求前做6个非视觉计时探针，顺序为普通/计时/计时/普通/普通/计时。每条输出38token，6条生成ID完全相同，所有计时ID与generate suffix逐项一致。第一条普通冷请求10.196秒，其余两条普通热请求均值5.077秒，三条计时请求均值4.935秒。这个小探针没有分辨出正计时开销，不能据负差宣称instrumentation更快，也不能把它作为所有视觉请求的通用校正系数。正式48条全为instrumented，全部耗时保留原值。

完整账本54请求（48视觉＋6探针）：33828 input＋2282 output＝36110 token，已知请求墙钟270.742秒，无缺失usage；不包括模型加载/显存驻留、上传、资源guard失败、agent与A工作，未定价。启动前数次No devices/映射变化与显存guard拒绝保留在[B过程](maintence.md)，未成功启动的检查不冒充模型请求。最终从原PCI05/09/84/85/88候选选中当时空闲index0/PCI85，2MiB；原启动记录保留当时A保留89。A后改保留PCI88，B已确认并将后续启动器排除88，不改运行历史。

16:03上海时间终态probe：B3会话/精确模型脚本退出、PCI85为2MiB/0%，本次可见compute列表为空。该时刻的全节点可见状态不代表A后续不会启动r2；B未停止A或重装环境。资源证据见[final207](../../../runs/B3_probe_20261203/final207.txt)。本机没有遗留B模型、仿真或隧道。

可复跑入口在[worker说明](../../../deployment/worker_b/README.md)，源文件为`b3_prepare/protocol/latency/manage/analyze/evidence/final_probe`。抓取拒绝非48完整终态并包含原console/GPU选择；离线分析核查固定sample集合、配对唯一性、像素摘要、流式ID与usage，完成预测后才读标签。两项协议边界测试、Ruff和compileall通过。证据脚本初次把旧B2字段误作raw，实际旧字段为selection；修正后24/24文本相同，失败未调用模型或写审计结果。fetch新增一处长行lint已修正。

交给A的建议：保留完整图文融合的单次prefill/小头值得按其独立实验继续核验，但不能把视觉分支的低模型时延或本包短输出当成身份可靠性。真实整链预算还要计入约0.1秒CPU预处理、planner、最新帧/过期处理和动作；本包没有部署compact供控制。本包结论、资源释放与路径已写`coordination/B/requests.md`，公共规则/索引由A汇总。

证据入口：[预固定计划](../../../runs/B3_plan_20261203/plan.json)、[完整预测目录](../../../runs/B3_latency_protocol_20261203_final/complete.json)、[机器可读评价与账本](../../../runs/B3_evaluation_20261203/summary.json)。冻结v3和A源码只读，未产生机器人动作。
