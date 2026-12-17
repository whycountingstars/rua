# A第四包：4B与agent的低延时架构实测

已把目标切换为可靠性保持下的端到端0.1延时，并完成异步链路、耗时拆分和两种真实感知头训练。当前没有达到最终目标：非自回归路径很快，但定位泛化失败；B的短输出路径明显缩短解码，却降低了可见定位命中。三个候选都未接机器人控制。

## 已测到的速度与质量

| 实验 | 模型本地p50 / p95 | 可见定位 | 结论 |
| --- | --- | --- | --- |
| B原4B完整JSON | 9.351 / 11.812s | 8/18 | 基线诊断，仍不够可靠 |
| B原4B短协议 | 1.290 / 2.200s | 5/18 | 时延总比0.162，质量退化 |
| A冻结视觉分支＋独立定位头 | 0.0464 / 0.0518s | train89/96，validation3/45，test0/51 | 快但严重泛化失败 |
| A完整4B单prefill＋独立定位头 | 0.4321 / 0.4852s | train88/96，validation1/45，test0/51 | 保留图文融合仍不可靠 |

B两条件同24查询/6图配对；A两条件同128/60/71开发样本，但A与B数据、RGB分辨率、输出和实验阶段不同。不能拿A时间除B时间作为同条件10倍证明。A的test在r1之后已经检查，r2是明确的开发对照，不当新保留泛化证据。所有时间都不含网络/摄像机/agent/VLA/动作，不是现实世界或端到端任务延时。

A的r1只加载固定Coder的333514240参数视觉分支与文本token embedding，冻结、训练748676参数独立空间头；没有加载完整4B语言主干。r2则加载完整4B骨干，做一次text_image多模态prefill，取图像位置hidden与末token向量，独立小头直接产生网格位置/格内偏移/unknown/absent，不自回归生成。两个试验都固定30epoch末轮，测试不选checkpoint，不改原权重。

真实耗时r1为56.74秒、峰allocated771.8MiB，r2为167.44秒、峰8924.7MiB。模型本地基准每次真实执行RGB读取/processor/传输/骨干/小头，GPU同步，12条预固定验证查询×3次；不是只测缓存特征上的head。特征缓存只用于冻结骨干的head训练。384RGB/JPEG75是本次有限工程输入，原图/发送图摘要保留，mask在原图归一化坐标评分；压缩/小图影响未单独消融。

- [r1完整结果](../../../runs/A_fastvision_20261203_r1_jpeg_results/result.json)
- [r2完整结果](../../../runs/A_fastvision_20261203_r2_fused_r2_results/result.json)
- [局部速度与失败图](../../../runs/A_fastvision_review_20261203_v1/latency_quality.png)
- [r1逐目标图](../../../runs/A_fastvision_20261203_r1_jpeg_results/validation_queries.png)
- [B3独立报告](../B/report-20261203-package3.md)

## 为什么不能只追求更快

B3逐token测量显示完整JSON的首token后解码占总时延约89.8%；首token从generate起点p50约0.633s，CPU预处理0.104s。短协议首token基本不变、后续decode由8.58s降0.52s；新增五条semantic正确全部来自absent，丢失的三条正确都是visible。因此总体semantic变高不能掩盖定位退化。B的每条件24原始响应、流式token、全部usage保留，54请求共36110token，A不重复计作自己的试验。

A小头训练命中高而新族差：51条test visible目标实例都没有训练正例；validation45条中33条是未覆盖目标。r1已见cream_cheese换场景也仅3/12，r2变0/12，说明不能把失败全归给新类别。还有“akita black bowl 2”没有明确可见关系，内部后缀不能稳定指认同类实例。原分数不删错例、不重新定义成功；下轮分别设计已知类别跨布局与新类别泛化，增加参考实例/关系描述。

已有机器门槛[coverage_gate](../../../runs/A_fastvision_review_20261203_v1/coverage_gate.json)把缺正例覆盖明确标false。下一采集候选从现有BDDL的train族中选两族覆盖缺失类别，保持原eval族不进train：[候选目录v2](../../../runs/A_fastvision_review_20261203_v1/next_collection_catalog_v2.json)。这是元数据准备，尚未采集新RGB/训练新模型。扫描初版没识别“bowl1 bowl2 - bowl”同一行的多实例，真实反例回归后修复v2；旧v1保留，不能拿早期注释当正确事实。

## agent协作链路已经实现的部分

`LatestFrameWorker`异步输入同episode/camera/target、递增帧，最多一个pending；新帧覆盖旧pending。推理返回的RGB摘要/target必须吻合，captured_s保持真实采集时间；超过TTL就拒绝，不能重标为当前。控制侧快读snapshot不是模型快识别，当前所有候选actionable=false，不自动宣称身份、持有或完成。

同帧模型点配深度/标定/EEF可以确定性输出表面坐标和相对位置；它只证明数值反投影，不证明点在正确目标上。无效深度/过期返回unknown，错帧/错target拒绝。多机器部署须在本机monotonic域计请求往返，不直接相减不同主机时钟。HTTP/模型本身须有deadline，worker关闭不会强杀运行中的infer。

真实RGB回放、注入80ms服务/20ms输入/120msTTL，60帧实际16次stub、丢44pending、拒1过期；能读到未过期候选的覆盖只有35%，不是100%。150ms服务/100msTTL时全部过期、覆盖0%。这验证队列不会无限积压，也显示不能靠异步隐藏感知不够快；stub一直返回unknown，没有模型理解或任务动作。

- [异步接口说明](../../../deployment/perception/ASYNC.md)
- [80ms回放](../../../runs/A_async_replay_20261203_v1/result.json)
- [过期反例](../../../runs/A_async_replay_20261203_v2_stale/result.json)
- [联合验收代码](../../../deployment/efficiency/latency_acceptance.py)

## 整条链路的约束

历史VLA回合policy141.80s，stateful工具44.12s，其中pi0_pick29.90s；近期成功精简回合policy66.48s，模型HTTP45.45s、动作工具20.55s。若保留原串行动作链路，只把模型等待降零，记录中的动作时间仍超过0.1目标。工具包含RPC/仿真计算，不能当所有架构的物理下界，但说明必须同时减少串行控制往返、冗余工具调用与失败恢复。

[耗时审计](../../../runs/A_latency_audit_20261203_v1/summary.json)区分模型本地、policy与含冷启动total；未来需完整span记录：capture→encode→queue→GPU→postprocess→agent→VLA→action，以及同任务原生成功。延时p50/p95达到0.1同时检查定位、信息新鲜度和原生成功，不能靠失败提前终止达到速度指标。本轮没有在线闭环动作对照，因此严格端到端目标仍false。

## 资源、失败与复现

最初78MB PNG包与15MB PNG包传输EOF/10054，未开GPU；缩到1.8MB JPEG包、续传并全SHA校验后stage成功。远程脚本曾有字面换行/加号导致检查失败，纠正后才运行，失败历史保留。多次GPU No devices与PCI/index漂移，A先保留89不可用、再协调改88；B仅85。r2旧index4启动被guard拒绝，没有模型；同一远程代码块按固定PCI88选择实际index后成功。没有放宽到随意选其他卡，也没有停止B/他人。

两作业自然退出，精确A进程为空、两tmux不存在；两份原Coder大权重完整SHA仍匹配。两个小头已本机取回并SHA核验，手工state_dict需同版本head代码，不是HF/PEFT模型。证据：[退出与base完整性](../../../runs/A_fastvision_review_20261203_v1/final_remote.txt)、[r1产物](../../../runs/A_fastvision_20261203_r1_jpeg_results/artifact_manifest.json)、[r2产物](../../../runs/A_fastvision_20261203_r2_fused_r2_results/artifact_manifest.json)。本机CPU weights_only/形状/有限值验证通过，仍deployment_ready=false。

源码与命令见[FASTVISION](../../../deployment/training/FASTVISION.md)。21项perception、8项training、15项efficiency测试，相关Ruff/compileall与文档链接检查通过。A无GPU驻留，不接现实机器人；B第三包已独立收尾。下一步是修复数据覆盖/实例指认，再训练空间与时序输出，最后将通过质量门槛的快感知接入异步agent并测整任务，不能把当前快速失败的候选接控制。
