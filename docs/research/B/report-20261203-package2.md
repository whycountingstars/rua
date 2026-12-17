# B 第二包：长输入、图文顺序与基座对照

2026-12-03。本轮完成长输入、历史角色提示生成、同图基座24查询配对、两模型的输入顺序/面积对照、完整权重校验和资源收尾。第一包报告和产物保持原样。

## 已完成的独立结果

- A 训练期间 B 未占用207设备。A明确退出后B复查空闲，独立B2进程在单3090/BF16/Transformers5.3.0/SDPA运行，无动作、无训练、未改公共runtime或guard。
- 纯文2-token输出输入2048/3072/4096/6144/8192/10240全部成功；10240输入峰allocated11079.8MiB/reserved15448MiB，约3.70s。只覆盖该提示/该卡/短输出，不证明任意10240上下文、2080Ti、长输出或高吞吐安全。
- 历史角色/API正文+双1024图+重建tools，9173输入/173输出，生成合法back_project给定row450/col430代码，约18.38s。删除给定像素及冗余state提示，8796输入/119输出，约13.19s，却调用明确不可用的SAM3 segment，没有自主像素选择。代码未执行；这是长角色提示可生成的证据，不是完整原版论文runtime/工具闭环/视觉定位通过。当前接口min_score参数存在，问题是实验没有SAM3服务，不能写成未知参数错误。
- 原24查询温度0复跑，严格格式21/24、可见目标命中8/18，与第一包各查询semantic完全一致。图像、目标、四字段prompt、processor均固定。第二包延迟中位11.91s/p95 14.03s，不能与第一包8.92s直接当模型退化或优化结果：服务路径、热状态和前序长输入分配不同。

## 输入顺序与面积对照

模型推理前固定task0的两个视角×四目标8查询，没有按表现改题；四条件同prompt/temperature0/max192。1024 text-image复用本轮完整24查询的同8条，另三条件24请求。所有原图/真值保持不变，显式保存resize后像素摘要；归一化预测投回原图mask评分，只是小型敏感性诊断。

| 输入 | 格式通过 | 可见anchor命中 | 全部semantic |
| --- | --- | --- | --- |
| 1024，文本→图 | 7/8 | 3/6 | 3/8 |
| 256，文本→图 | 8/8 | 1/6 | 1/8 |
| 1024，图→文本 | 0/8 | 0/6（严格格式拒收） | 0/8 |
| 256，图→文本 | 0/8 | 0/6（严格格式拒收） | 0/8 |

图先文本后常返回Markdown list/bbox_2d，即使要求四字段JSON也不遵守。未剥围栏、改key、变换预测或修补成绩。实际查看原响应对照拼图，证实不是评分器凭空报错；文本先图后格式正确的例子仍会选错背景/实例，因此不能以顺序修复代替视觉能力验收。8查询、2张图且全同任务，不外推普遍概率。此局部实验帮助解释A r1输入条件与B的不同，但没有同时复现A的新任务/增强/LoRA，不作单因素解释全部差异。

CPU processor检查进一步确认：两种顺序的pixel_values逐字节摘要相同、image_grid同为[1,48,48]，都716 input token；vision token起点从129变为3，input_ids摘要不同。这个例子中顺序改变没有同时改变视觉像素张量，不能把差异归因于隐式resize。证据 `runs/B2_cpu_processor_20261203/result.json`。

产物：`runs/B2_coder_context_20261203_r3_final/`、`runs/B2_coder_ablation_20261203/`、`runs/B2_coder_ablation_evaluation_20261203/`、`runs/B2_ablation_visuals_20261203/`。预注册条件在 `runs/B2_plan_20261203/`。

## 基座对照条件（尚未完成）

固定公开Qwen/Qwen3.5-4B revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`。config/tokenizer/chat template/processor逐字节等于固定Coder，张量key集合也一致（738 keys）；base为两个不同safetensors分片，不能拿相同元数据当相同权重。选择同processor和generation_config，温度0、相同24图像/查询/输出预算，仅替换权重，避免将不同输入口径误称GRPO影响。模型文件放独立B2目录，不覆盖Coder或A适配器。

基座首次下载30分钟到时停止，第一分片已完整SHA256校验，第二分片按range续传；确认无旧owner/子请求后新session继续。未校验完成的文件不加载。只对当前固定诊断题作配对比较，历史labels已知，不把它称新的test成绩或GRPO因果证明。

后续实测定位代理故障，us1 reset/us3 SSL timeout、us2对正确区段返回206，r4固定us2续传成功。最终两分片SHA256为 `26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61`、`cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188`。tokenizer暂存文件也因旧上传残片失败；改用经manifest摘要验证且与基座逐字节相同的Coder metadata，保留不完整文件，finalize持独占锁逐个重查。最终完整报告为 `deployment/records/B2_base_integrity_final_20261203/complete.json`，前面无complete的归档不是通过证据。

CPU tensor比较：738 key集合一致；297个视觉tensor中233个字节摘要不同，四个预指定语言tensor中3个不同。不是“视觉塔肯定不变”，也不能推断具体训练策略、视觉变好/变差或GRPO因果关系。全部视觉tensor与抽样语言tensor摘要在 `runs/B2_weight_compare_20261203/result.json`。

15:12上海时间207设备可见性变化，nvidia-smi无设备且torch CUDA count0，200/204同样无设备；isee显示账号无租用、UUID条目全零，多张面板空闲卡也不被CUDA识别。未尝试修改驱动、资源隔离或绕过账号限制。设备状态是外部动态条件，不因余额充足就保证可启动基座。复跑应重新查GPU，不能凭先前3090实验证据启动。

15:16之后207重新可见两卡，复查无A进程且GPU0<128MiB后启动 `B2_base_paired_20261203`，仅一张3090，接着独立等待队列做原先固定的8查询三种额外输入条件。base使用同一个Coder processor及相同generation_config（eos两项也一致），无模型自有解码默认差异。没有调用A的LoRA适配器。结果等待完整终态后离线评分。

基座24查询及后续顺序对照现已全部完成：

| 同24查询严格指标 | Coder | Qwen3.5-4B |
| --- | --- | --- |
| 格式合法 | 21/24 | 22/24 |
| visible anchor命中 | 8/18 | 8/18 |
| semantic_correct | 9/24 | 10/24 |
| absent误报可见 | 2/6 | 1/6 |
| 框IoU均值（沿用合法预测分母） | 0.293 | 0.312 |

逐样本配对9条双方正确、14条双方错误、1条base正确而Coder错误（task2/agentview/coffee_mug absent）。只有一条semantic差异，没有足够独立场景做统计因果判断；共同的44.4%可见命中远不能部署。不能据一条差异判GRPO损伤，也不能宣称基座解决问题。基座中位9.75s/p95 13.20s，Coder11.91/14.03s；没有同序冷热重复与足量样本，不作吞吐优化结论。base24请求17166 input＋1868 output，全部低于192输出上限。配对评分在 `runs/B2_paired_evaluation_20261203/`，全部预测在 `runs/B2_base_paired_20261203/`，双模型可视化在 `runs/B2_paired_visuals_20261203/`。

基座8查询顺序/尺寸结果：1024 text-image格式7/8、visible3/6；256 text-image格式7/8、visible1/6；256及1024 image-text格式都0/8。这与Coder的主要差异相同，进一步说明不能仅凭Coder图先文本后失败归因训练损伤。最终四条件、两模型全部严格结果为 `runs/B2_full_evaluation_20261203/summary.json`。base后续24请求8974 input＋2266 output，246.80s；没把代码围栏改成合法答案。旧raw中infer通用字段processing_condition沿用text_before_image，**ablation实际条件以image_side/content_order为准**；已修正后续脚本覆盖此字段，原记录保留并在此说明。

## 成本、失败与范围

最终Coder r3的6边界+2长提示+24视觉，以及ablation24请求共56成功请求，77901 input＋4518 output，537.943s推理墙钟，独立账本保存在 `runs/B2_plan_20261203/coder_accounting_partial.json`。加上r2中已成功的8次边界/长提示，Coder本包已知合计134484 token；下载、基座等仍是额外成本，完整分项在 `accounting_coder_all.json`。所有usage未知项不作0，不以短输出或unknown塌缩满足用户新增的总token≤0.10目标。没有在线新策略的同任务原生成功对照，不能宣称成功率提高。

加入基座48查询后，本包有记录usage的112次生成合计 **164758 token**（155802 input＋8956 output），含失败运行r2中已生成的8次，不重复计partial fetch；模型请求墙钟1049.46s。最终完整账本 `runs/B2_plan_20261203/accounting_final.json`。CPU编码失败r1没有返回usage，另记而不冒充0成本；下载/校验/上传失败、GPU加载驻留、agent推理仍是额外未按价格计费的研发成本。总token≤0.10与原生成功率提升本包均未证明，不能把A的不含4B策略收益算到本模型上。

启动/传输失败保留：r1文本content字符串不符合processor输入；修正block后r2长提示完成但visual包EOF（旧tar传输残片+cp -n未替换）；r3启动前强制校验SHA256与解压后成功。第一次fetch在任务未complete时只取到23条，评分器拒绝，重新新目录收全后评分。冻结数据及A源码未改。B2代码/计划隔离测试通过；最终资源与基座结果将在本文件追加。

## 最终收尾与下一步

207所有B2模型/等待器/会话已自然结束或按精确B2脚本+output清理；204下载/CPU比较也均退出。15:31上海时间复查207两张可见3090均2MiB/0%、无compute进程、无tmux；204当时无可见卡、无B2进程/会话。本机B Python/隧道/仿真无留存。证据 `runs/B2_probe_20261203/final207.txt`、`final204.txt`；远程原始失败/终态console在 `deployment/records/B2_final_logs_20261203/`，没有覆盖旧runs、A训练、旧VLA或公共索引。

5项B输入隔离/失败计费边界测试＋4项coder合约、Ruff/compileall通过；最终manifest与冻结v3摘要一致。源码/证据/复跑命令见 `deployment/worker_b/README.md`。基座仅入独立目录，未替换线上模型；没有新训练或动作策略。

下一阶段先把text→image作为明确接口条件，在未用于本轮诊断的任务族做同样严格验收，再决定是否训练或让4B向planner提供建议。现有44.4%可见点命中不足以直接接动作。短角色任务可继续使用“给定像素→确定性几何→保留身份unknown”的已验证边界；视觉身份需独立核验。接A的效率验收时要把4B全部请求、重试与回退纳入，不能因减少大模型调用就默认总token减少。长输入3090兼容结果可供独立backend入口使用，不修改2080Ti旧保护默认。
