# Agent B 研究记录

## 第三个B包：协作延时剖析与输出协议对照

- 已完成：[第三包报告](report-20261203-package3.md)。48/48视觉＋6探针，full→compact节点内总时延比0.16206，可见命中8/18→5/18，未接控制；终态与资源释放证据在`runs/B3_*`。下列计划/启动描述保留当时状态，以最终报告和本文件末尾终态为准。
- 用户要求继续和A配合。已读A第四包新目标：4B＋agent端到端延时≤原0.1、维持成功率；A做耗时账本/异步门控/冻结视觉分支＋小头。B只在自有worker_b补自回归TTFT/预处理/decode分解及紧凑输出配对，不重复训练、不修改A/shared文件。
- 新实验B3_*；冻结v3与前24查询不变，完整JSON vs精简坐标/可见性协议逐样本配对，解码温度0；计划207 index0/PCI84，A index1/PCI89。先复查真实设备/进程，设备不足或映射变化则不抢A卡。

- B3预固定计划与payload：48请求、24同图查询、full192与V x y/A/U compact32交替顺序，每对counterbalance，不按表现挑题；严格compact parser拒绝围栏/额外字段/越界，不伪造bbox，评分用同mask anchor与absent/unknown。新增2项协议/坐标/拒答边界测试通过。推理计时采用BaseStreamer逐token同步，先3对非视觉instrumentation开关核验输出相同与开销，TTFT定义为generate开始到首生成token而非展示文本。
- 设备波动：15:42无设备，15:46 PCI05/09/85/88四卡可见，B按05启动时显存已占guard拒绝，无模型加载；15:50重查变84/85/88/89，均空闲。已消息通知A原89当前index3而非旧index1，不触碰A会话；B仅按实时PCI84/memory<128尝试。最初上传payload已远程SHA+gzip验证，无覆盖旧包。

## 2026-12-03：第二个 B 包开工

- 用户明确要求继续；先读当前A/B状态与交接。A正在207的rua-A_locator_20261203_r1独立训练/前后对照；B不停止/修改其进程、训练代码和产物，不把前一包GPU独占规则当作当前资源状态。
- 计划继续未验证项：隔离的长输入边界、原版提示定位复现条件、Qwen3.5-4B基座对照；先只读探测，GPU有冲突则推进CPU/下载/评测准备。新包均用B2独立目录，不覆盖第一包。

- 14:11上海时间资源探测确认207仅一张CUDA可用卡，A PID2961627约11GB，204 CUDA false。B先在204做公开基座metadata（首次请求Connection reset失败，日志留存），转本机公开HF成功获取固定revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a。config/tokenizer/processor/chat template与Coder逐文件SHA256相同，模型分片索引不同；可固定同processor只替换权重做配对对照。
- 基座2分片共9.32GB，独立目录checkpoints/B2_qwen35_4b和cache/B2_qwen35_parts，用原已测range downloader的独立副本、exclusive lock、4并发、整文件SHA256、30分钟timeout。临时公开签名URL只经stdin/FIFO，不落仓库。204独立rua-B2-download-20261203不占GPU，未改A下载/模型/环境。
- A后续明确r1自然退出/GPU释放；B复查A终态result、2MiB并在启动脚本再检查精确A argv和显存<128MiB。首个B2 GPU stage因SSH EOF未启动，改少量SFTP上传并复用B已有冻结图像包；保留初次失败，不停止A或借用A进程。
- 固定第二包清单runs/B2_plan_20261203/plan.json：原24查询不变，温度0、192 token、BF16/SDPA同processor。标签已知，因此只是配对诊断，不称held-out。长输入2048/3072/4096/6144/8192/10240逐级短测，有OOM就停止上探；历史角色提示含给定像素与删除像素/当前state后的自主选点两种条件分别保存，生成代码不执行，不冒充完整机器人回合。

- B2 r1先因processor不能直接接受content字符串失败；normalize改文本block，r2六级纯文2-token输出全部完成，10240输入peak allocated11079.8MiB。历史双图含给定像素9173输入生成back_project代码，18.38s；去掉给定像素8796输入生成robo.segment(...min_score=0.3)，13.19s，违反SAM3 unavailable条件，不算自主像素定位。随后visual bundle解压EOF：原先不完整tar留下旧B2目标包，cp -n跳过；历史提示结果其实已完成，首次进度说明把失败位置说早了，现按实际原产物纠正。r2保留。改从已验证worker_b源包读入，目标旧包重命名partial_preserved，启动前比对本地SHA256并解压；r3重跑到真实24查询。
- A已交付r1 before格式0/32、after31unknown+1visible；B另预固定task0双视角8查询，256/1024与text-image/image-text条件，不改prompt，全部严格评分。Coder1024 text-image复用r3的同8查询；其他3条件24请求串行等待主任务退出及显存<128MiB，独立B2_coder_ablation_20261203_r2。旧等待tmux仅精确B2名称清理。

- Coder r3完整24查询评分与第一包temperature0逐项semantic无变化：21/24格式、8/18可见命中。获取时第一次只拷到23条、无complete，分析器按约拒绝评分；待完成后新目录r3_final抓全再评。首个分析输出目录保留为空失败。对照24请求完成：256 text-image格式8/8、命中1/6；1024 text-image格式7/8、命中3/6；两个image-text条件严格格式0/8，多输出Markdown list/bbox_2d。固定prompt不变，输入顺序是重要局部因素，不能泛化全部任务或把正确JSON当正确像素。代码/输入隔离3项测试通过。
- 独立查看四条件原响应拼图，未做围栏清洗/坐标修正，B2_ablation_visuals_20261203。原角色生成代码通过tool parser/AST核对：back_project参数合法；自主条件的segment min_score当前API也接受，但SAM3在实验中不可用，所以失败是调用条件不满足，不把它写成不存在的API参数错误。
- 基座下载30分钟上限到时自然停止，第一分片已整文件校验通过、第二分片约2.6GB完整/暂存range保留。继续前复核精确B2 owner不存在并仅清理该缓存range子进程；恢复用新log/新tmux、同exclusive lock，保留首轮timeout历史，不并发下载同缓存。一次ps把公开CDN临时签名URL写到probe文件，已只遮去URL、保留进程/时间证据；没有用户凭据泄露或写盘。
- 已读A第三包新增验收目标：总token≤原0.10且随后提升原生成功；B不将本轮诊断短输出或unknown塌缩当收益，不改A效率工具。第二包对照所有额外请求/失败仍单独计入，现无在线动作策略或全链基准。

- 用户再次说明余额充足，继续第二包，不额外开启planner付费接口。原始CDN多线路range后续r2报part04失败；诊断精确未完成区段，us1 reset、us3 SSL timeout、us2至少part04返回206/正确Content-Range，故停止精确B2 owner/缓存curl后r4仅用us2续传，不反复盲等三线路轮询。独立日志/目录保留r1 timeout、r2失败、r3无推进。若Hash不匹配仍拒绝加载，余额不替代完整性要求。

- r4权重两分片最终均完整SHA256正确，随后metadata tokenizer暂存残片导致assert失败，不是权重错误。读已验证本地manifest，逐个metadata摘要确认；与Coder一致的tokenizer/processor文件直接只读复用经git-blob/sha核对的内容，仅base索引从已校验base metadata取。独立finalize持exclusive lock，完整遍历所有文件，B2_download_20261203_final/complete.json已保存，校验分片26a93f...8e74c61和cb544b...910e188。先前名为B2_base_verified的空归档没有complete，不能当成功。
- 207设备在15:12不可见、15:16又可见两卡，未干预驱动或账号控制。基座启动脚本重新检查卡0<128MiB、无A精确train argv，B2_base_paired_20261203实际载入、固定24查询进行。shared processor/generation config与Coder一致。随后串行B2_base_ablation_20261203按先前固定8查询/3新增条件继续，只有前作业complete并显存释放才加载。
- CPU完整视觉tensor比较完成：模型key集合738相同，297视觉tensor中233不相同；预固定4个语言tensor中3个不相同。只比较两个公开checkpoint内容，不推断训练流程/损伤因果；结果runs/B2_weight_compare_20261203/result.json。metadata/processor相同不能当视觉权重相同。

### 第二包最终交付

- 基座24全部完成，strict格式22/24、visible8/18、semantic10/24、absent误报1/6；Coder21/24、8/18、9/24、误报2/6。同processor/generation_config（eos也相同）、同图同查询温度0。配对9双方正确/14双方错/1 base正确Coder错（task2 agentview absent coffee_mug）；没有证据认为基座解决定位或GRPO必然损伤。实际查看双模型pair00/07可视化，双方都能选背景，另有非existent mug的不同拒答；不能把occluded回答自动当正确absent。
- 基座8查询2×2最终：1024 text_image格式7/8、visible3/6；256 text_image格式7/8、visible1/6；两个image_text均格式0/8。与Coder主要模式一致，支持当前输入顺序敏感性，不作为全部任务泛化结论。所有原响应、评分、图像和失败保留。原raw通用processing_condition字段对ablation不准确，实际条件由image_side/content_order记录，报告已说明，后续脚本覆盖修复，不重写原记录。
- 全部最终评价runs/B2_full_evaluation_20261203；基座推理runs/B2_base_paired_20261203、ablation最终目录runs/B2_base_ablation_20261203_final。第一次ablation fetch在23条时取回、没有complete，原partial保留未评分，待终态后新目录抓全。所有base output低于192预算，无OOM、无动作。
- B2账本112已知生成（含r2失败运行中8次成功）155802 input＋8956 output＝164758 token、请求墙钟1049.455s。r1 CPU encode失败未返回usage另记、下载/CPU/hash/上传失败/GPU加载驻留/agent推理未定价；不称总token十分之一或原生成功率提高。A效率结果无4B，不能归到本模型。本包未训练/未调用LoRA/未改变planner。
- 收尾：207推理自然退出，旧等待器只核对精确B2脚本/output清理；15:31两卡2MiB/0%、无compute/无tmux/无B2进程。204下载/CPU比较亦退出、无B2会话；本机B无Python/隧道/仿真。证据runs/B2_probe_20261203/final207.txt/final204.txt。最终失败/终态GPU日志deployment/records/B2_final_logs_20261203；完整基座校验deployment/records/B2_base_integrity_final_20261203。
- 最终验证：5项B输入隔离/边界＋4项coder合约通过、Ruff/compileall通过；冻结v3 manifest摘要复核、B文档相对链接检查通过。新增脚本长行/import lint已修正；PowerShell重定向为UTF16的probe文件按真实编码读，未把编码异常当模型错误。
- [完整报告](report-20261203-package2.md)、worker_b/README的B2命令与复跑条件、coordination/B/requests最终摘要已交A；公共索引与global由A汇总，B未修改。B2 GPU已交回，A后续运行前仍重查动态资源。下一步建议独立任务族固定text→image输入验收及全链4B费用/回退账本，不以当前44.4%anchor直接接动作。

## 2026-12-03：待认领

- 本文件由 A 预建为公共索引链接目标。B 启动后自行追加真实操作、失败、验证与产物。
- 任务：[双 agent 协议](../../parallel-work.zh-CN.md)。没有认领/实验记录不代表服务已运行或工作已完成。

## 2026-12-03：B 认领与独立复测开始

- 范围：独立 4B 服务、精简 supplied-pixel 工具完整交接、性能边界、预固定视觉查询和离线诊断；不修改 A 代码、共享配置、旧产物和公共索引。
- 开工阅读：根 agent.md、任务 agent.md/global.md/maintence.md、parallel-work.zh-CN.md、maintenance.md 中 12-02 故障，以及远程 global.md/当前配置说明/deployment/DEPLOYMENT.md。任务目录不是 Git 工作树；未执行回滚。
- 路径纠正：用户文件名末尾 mdf 按实际存在的 .md 读取；远程目录没有 agent.md，按根导航读取现有规则。首次 PowerShell 默认编码乱码，改 UTF-8 后重读；未据乱码作判断。
- 历史待验证：4096 输入 guard 未证明显存安全；代理与 success accessor 修复尚未完成最终闭环。所有结论以本轮新证据为准。

### 远程恢复与工具闭环

- 本轮 204/200 的 nvidia-smi 返回 No devices found；204 torch CUDA false/count 0，设备文件和 PCI 条目存在但不足以证明可用。不诊断为权重故障、不重装驱动。207 已重新查看集群公告、显存/进程和 CUDA，单卡 RTX 3090 运行；可见卡数在检查间变化，且 UUID 显示全零，不将面板快照当稳定物理拓扑。证据：`runs/B_probe_20261203/`。
- 重查两份主权重全文件 SHA256 与冻结 manifest 一致；复用独立 coder-env（torch 2.7.1、transformers 5.3.0），未下载基座、未变更旧 VLA 环境。独立远程源码 `/home/wangxiaoyu/rua/worker_b/`、端口 18839、tmux `rua-B-coder-20261203`。新增 service run-dir 与逐请求峰值显存/预处理时间，仅 B 启动器启用。
- 服务启动失败历史：B_20261203 单卡缺 hf_device_map accessor；B_20261203_r2 新 argparse Path 不能序列化。修复为实际 model.device 回退与 options 字符串化，B_20261203_r3 完成加载，loading_info 无 missing/unexpected/mismatched。原始日志保留，收集到 B records。
- 本机 smoke 首次使用中文解释器路径，MuJoCo 资产读取失败；改为英文解释器和包路径后仿真恢复。LIBERO_CONFIG_PATH 使用每次 B 输出下的独立配置，无 shared configure 调用。随后两次因服务尚未 ready/失效隧道失败，均 0 动作/usage 未知。
- **完整闭环已通过**：`runs/B_compact_20261203_r4/result.json`、calls.jsonl、messages.json。真实模型生成 Python：state → back_project(row=450,col=430,camera=agentview,resolution=high,step=0)，读回 (-0.1672,-0.0806,0.0591) 世界米；下一请求 finish 明确身份未验证。1 Python＋1 finish、0 控制步、environment_success=false；1312 input＋168 output＝1480 token，worker 往返 7.737/12.670s。只证明 supplied-pixel API 交接，非自主识别/机器人成功/省 token。
- 文本工具/replay 也通过：`runs/B_text_20261203_r2/result.json`，两次 schema 正确，input 654/output 78 token。顺序上完整 smoke 成功后才完成独立文本复核；先前 text 失败保留。一次尝试 SSH transport 因本地 venv 无 paramiko 在 boot 前失败，未安装依赖；已恢复有证据通过的 httpx trust_env=False 包装，不改通用 runtime。
- 网络失败：旧隧道 SSH 被远端重置，性能 r2/r3 中 usage 缺失请求仍逐条保留，不能作零成本。改节点本地 HTTP 批量推理；本地 tunnel 增加各层 keepalive 5s。上传大 JSON 慢，停止精确 B 上传进程后打包为 6 张图去重 gzip（4.65MB）；未改变图像像素和样本计划。

### 固定视觉和性能计划

- `runs/B_plan_20261203/plan.json` 在视觉调用前写入：task 0/1/2、seed 0、agentview/robot0_eye_in_hand、alphabet_soup/basket/milk/coffee_mug，共 24 查询/6 张图；温度 0/1 各一次，共 48 请求。选择不读标签，根据既有采集文档预含 absent；预测完成后才评分/审计实际 visible/absent。
- prepare 首次断言错误地把相机名写成 wrist，实际 manifest 为 robot0_eye_in_hand，修正后固定；没有根据模型成绩改样本。请求构造复用 A 只读 build_request，包含 RGB/查询，不包含 labels/depth/geometry。冻结 v3 只读。
- 节点本地独立 visual tmux 运行。performance tmux 等 visual complete 后才执行，避免并发单请求 409；面积 256/512/1024、单/双图、输出预算 64/192、输入 padding 256/768/1536/2200；输入 guard 2048，未增大到未经验证的 4096。非流式接口无法给首 token 延迟，报告请求总延迟与 server inference，不虚报 TTFT。

### 最终结果、失败与收尾

- [完整报告](report-20261203.md)；48 请求全部节点本地完成，后读 labels：18 visible/6 absent、6 独立输入图；全为 train split，只是诊断。温度 0/1 格式各 21/24、visible 命中 8/18 与 4/18、semantic_correct 9/24 与 7/24、absent 误报各 2/6，未删失败。全部 stop，无 max_tokens 截断。输入 34332、输出 3636 token，p50/p95 8.918/9.856s，usage 无缺失。见 runs/B_visual_20261203/summary.json 和 evaluations。
- 已生成六张逐目标叠图并实际查看 frame_00/01：basket 正确例、milk→cream cheese 错例、absent mug→can 错例；不支持“一次坐标变换即可修复”。原始 anchor 坐标交换诊断 34 个可解析点交换后 0 命中，正式评分未变。processor min/max 实际生效；thinking 模板 False/True 前缀不同，warning 本身不足以证明未生效。
- 节点本地 performance 13 次、12 成功/1 guard，无 OOM。成功 p50/p95 0.673/1.087s；1552 输入正常，2216 被拒收。所有输出仅 2 token，因此没有真正测长输出预算；定位并非 1 秒内。总体峰值 allocated 9092.66MiB，仅当前单 3090/BF16/SDPA 条件。70 条成功账本 43404 input＋3918 output，400.081s 同步 inference 墙钟；未知 usage/失败保留，未算钱/未证明省 token。
- 完整历史 prompt 未复现：原 user 文本 tokenizer 单独 7639 token（未计图/工具），明显超 guard；完整 guard 上传 EOF，未提交有效模型请求。不因资源/网络错误判断 GRPO 损坏。Qwen3.5-4B 基座对照仍未做，不下载/训练。
- 收集失败记录：最初 SFTP 多小文件慢且部分文件暂为 0 字节，未据此解析/得结论；改单 SSH tar stdout 后完整保存在 deployment/records/B_fastcollect_20261203/，以此为最终证据；前面部分收集目录保留。一个 collect 仍在后台读小文件，已复查进程后确认结束；无本机 B Python/仿真留存。先前原提示 wrapper 因 venv 无 paramiko 失败发生在 boot 前，不留进程。
- 资源收尾：精确 argv 停止 PID 2502458，最终无 tmux/计算进程、18839 拒绝连接，2MiB/0%；证据 runs/B_probe_20261203/207_stop.txt 和 207_final_check.txt。本机隧道按 argv 核对停止；未修改旧 VLA、A 源码、v3 和公共规则/索引。
- 验证：4 项 coder 合约＋2 项 B 未知 usage/OOM/timeout/格式异常边界测试通过；Ruff/compileall 通过。数次新脚本 Ruff 长行已修正。复跑 startup 增加 B run-name 参数、显存重查和旧目录拒绝覆盖；部署最终脚本不自动再启动模型。
- 交接：coordination/B/requests.md 已给 A 公共摘要；公共 global/maintence 由 A 汇总。下一步先独立任务族＋相同输入的基座对照，达不到定位/拒答门槛不直接把预测用于动作。训练、原版长提示、TTFT、长输出边界与真实成本收益均仍未验证。

- 续接核对A最新资源：其保留卡从89换88。B启动器允许列表/提示/新元数据统一排除88，当前B3作业85不动，原启动记录不改。此次只变后续资源保护，不改实验prompt/计时/样本。

### B3终态交付（2026-12-03）

- 48视觉＋6计时探针完整，节点内full/compact总墙钟202.570/32.828s、比0.16206。full可见8/18、compact5/18，semantic9/24→11/24是absent1/6→6/6造成，不能掩盖可见定位下降。首token约.63/.64秒，主要省在后续decode；未达十倍E2E，不部署控制。
- full原文与B2固定24逐字相同；streams与generated IDs全匹配。普通热probe约5.077s、计时约4.935s，样本小不能拟合通用开销。54已知请求33828输入+2282输出=36110token，270.742s请求墙钟；加载79.440s另记，不定价。
- fetch新增完整48 guard和console/GPU选择归档；analyze核对固定样本/唯一pair/像素/流IDs，evidence输出全部配对文本与时延/质量图并实际查看。初次evidence误用B2 raw键，改为selection后通过；一处fetch长行lint已修正，未重新调用模型。
- 16:03上海时间远程probe：B3精确脚本与会话退出，PCI85为2MiB/0%，证据runs/B3_probe_20261203/final207.txt；不停止A的88/r2，不把当时空闲作为未来保证。B本机无遗留模型/隧道/仿真。
- 完整报告report-20261203-package3.md、runs/B3_evaluation_20261203、原终态runs/B3_latency_protocol_20261203_final已交A；公共索引/global由A汇总。协议两项边界、Ruff/compileall及文档链接核对为最终检查项。

- 最终验证已实际完成：2项compact边界测试通过，整个deployment/worker_b Ruff通过、compileall通过；报告/status全部相对链接与B3引用的原计划SHA一致。本机进程检查未发现B Python/SSH/模型/仿真/隧道。已实际查看latency_quality.png，图中均值分量与机器报告对应。

## 2026-12-04 B4：配合A可靠性任务的独立离线复核

- 阅读当前根/任务规则、global/maintence、A status与package5/定位接口。A最新磁盘交付为r2新动态933/990、primary170/170但wrist/旧256失败。B补连续漏检、非可见误报与实例接口边界复核，保持权重/阈值/预测冻结，仅写B范围、不占GPU、不重复训练。旧test已知，仅作诊断。

- A第六包计划已发布，明确B可做冻结r2完整640/1024/1280与固定重叠裁块纯推理。已固定160validation帧/4条件/640请求、1280模型调用计划，禁止真值选crop或看新test。CPU3项连续段/边界映射/NMS测试通过；初始207只读probe为No devices，无GPU作业启动，继续可独立CPU工作。
- r2独立可见评分复现test933/990、val766/892；首次prepared缺simulation_time字段，审计在写输出前退出。改为从原采集manifest按唯一帧绑定实际sim time，不假定帧率；原真值/RGB/pixel摘要逐帧核验，全部失败保留。val有8/228不可见误选、test11/200；全场景不存在类别val10帧、test19帧，正在图像核验，不等同机器人成功率。

- GPU：207无设备，204 smi与torch UUID曾均0；新增b4_cuda通过已加载libcudart cudaDeviceGetPCIBusId逐卡独立确认映射，明确拟认领B2、A避让后启动。启动瞬间UUID恢复有效GPU-da0bccc2-f258-3c9c-fbc9-ae00b90961f3，B实际按该UUID绑定，进程内再核验PCI B2，1MiB空闲。独立15分钟上限rua-B4_validation_scales_20261204，原模型/数据/依赖只读；A204/3D不碰。首次status51/160帧正常。

- B4四条件终态640请求/1280调用，58.329秒推理循环；无训练/控制。val640复现766/892，1024743、1280704、fixed tiles757，错误点9→49/81/45，未改善。全部预测及终态抓全，比较只用val，不继续看已知test追分。
- 重要资源更正：启动stdout出现有效UUID，但持久gpu_selection/cuda_binding保存零UUID、complete又为可见0，直接远程audit-run读取与抓取一致；原实际绑定有效UUID的阶段结论撤回。当前远程源3文件＋计划SHA与本地相同，runtime实际PCI B2可核对，但不能抹除env/UUID证据冲突；原记录保留，不再启动复跑。204终态B2 1MiB/0%、无B精确进程，A3D不干预；final204/run_audit证据保留。settings不存在导致Ultralytics回退/tmp/Ultralytics已记录，后续stage创建独立目录，不删共享tmp。

### B4完整交付

- 报告report-20261204-package4.md；原始640请求/1280调用、时延46.560s请求合计/58.329s循环、全部失败/模型输出保留。可见val766/892、743/892、704/892、757/892，未改善，不改候选；无A新test推理。
- 独立675源文件终态SHA一致，3推理源码＋plan远程SHA同本地，full640可见892个hit/refusal判定与原始结果逐项一致，但原检测列表0/160逐字相同，不称浮点一致。接口合成证明漏检同类会使ordinal漂移，保留identity/actionable=false。
- GPU UUID/env冲突和settings回退warning明确写最终报告，不以stdout覆盖原持久证据；无B模型/会话，204B2空闲，A3D不干预。最终3项回归、worker_b Ruff/compileall和文档链接检查为收尾核验。

- B4最终检查实际通过：3项连续漏检/裁块映射/NMS回归，全部worker_b Ruff、compileall、report/status相对链接、160/640/1280计划计数。675个原文件SHA与远程源码/plan最终核对已保存。最后本机B Python/SSH枚举为空，远程B退出证据不影响A新训练。报告≥1025px的crop命中按机器分桶更正为744/765，未改模型结果。最终交接已写B/requests。

## 2026-12-04 B7：Pi0.5真实服务与hybrid交接

- 按A第七包：B核验旧RLinf PyTorch Pi0.5完整权重/环境/协议，独立服务与冷/热只读推理，不执行动作、不修改A hybrid；读根/任务规则和远程配置/global，避开旧JAX不同权重。未启动GPU。

- 确认Pi0.5为RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT revision6222623f...，PyTorch原env torch2.7.1/transformers4.57.6，与旧JAX pi05_libero不同。204空闲B2已声明、A3D避让；独立B7源码stage SHA通过，启动全文件重hash再加载，无synthetic预热以保留真实首请求。

- r1全hash遇JuiceFS EIO退出未载模型；r2独立目录读取按8MB重开/有限3retry，主7.473GB和metadata完整SHA均匹配固定manifest，才进入真实加载。smi stdout有效UUID与落盘零值仍不拿来认证；实际CUDA env5/PCI B2独立核验。健康提前探测一次返回RemoteDisconnected、0模型请求，待ready再提交真实RGB。

- 4真实历史请求完成，server首2.595s/热.968/.953/.976，RPC7.354/6.988/16.517/11.163；actions全[5,7]有限、0执行，原输入/输出保存。A14:35明确独占模型请求后B停止一切predict，不重启B7；已按A请求CPU调查action_horizon和5步截断，zlib relay仅CPU字节回归通过、未真实计时不称收益。
- 源码取回read_text跨平台换行使SHA断言失败，两份不完整核验目录保留；改base64精确字节取回到新目录，不以解码文本SHA当原文件。新增协议模拟1项、relay字节/损坏2项通过，独立路由4case通过；A按B发现修复RPC迟到chunk预算检查。

- 无损relay独立18929两次真实RPC4.616/3.479s，HTTP524935→215376B（.41029）；本地/远端3条health+predict原字节SHA一致，记录已抓取。约130KB阶段估计错误已在B/requests纠正。原18927保持，A14:43决定新pair均用18929；A独占模型请求，B0新增调用。
- CPU精确字节源码确认pi05_libero action_horizon10，cfg.openpi.action_chunk5，output_transform后裁前5；10步可作独立推理候选，20/25需改生成horizon不是无损恢复。源码6文件全SHA在bytes_r2，前面换行/indent失败保留。独立提案B7-chunk-proposal.md，不改当前服务或A配置。

- A开发VLA-only task0seed0原生成功170步34调用225.281s，ONNX传输竞争明确仅开发。A14:43正式要求保留服务/relay并后续pair两臂统一18929；B继续只读源码/分母审查、停止predict，未执行A动作。relay请求SHA全匹配、lossless不是随机输出一致。准备B只读pair账本复核脚本，终态才评价不提前称成功。

- A14:48冻结baseline0/hybrid0/hybrid3/baseline3四回合同18929/600step/120chunk/300s后独占模型，B只读审查。已保存B probe账本6次，不把A开发34次省略；后续请求随A终态再总计。当前服务/relay/两个通道按A要求保留，不提前释放或结论。

- task0 pair终态B独立复核：同初图/state、同endpoint/预算、源快照/动作/VLA计数/native一致，errors空；baseline131步27RPC99.985s、hybrid127步22RPC75.312s/17非VLA步/1交接，ratio.75323。task3尚运行，不提前称整体成功率提升或0.1。B继续保留独立服务无新predict。

- A第二hybrid task3成功188步25RPC94.125s，baseline3在跑，B不提前汇总。两hybrid真实都在可见预抓取区交接，机械臂遮挡分支仅合成；source7关键控制完整SHA核验通过，非控制2文件lint换行AST相同但字节变化明示。

- 收尾脚本自检发现内嵌远端argv split使用双层转义会不按NUL分割，模型与relay stop已改split(bytes([0]))，避免停止时断言误判；只改B工具，不影响运行服务。A最后baseline3仍运行，B保持服务，不提前停止。

### B7终态交付

- 全4回合完成，B独立最终复核errors空：同初态/预算/端点/7控制SHA、动作/RPC/native全匹配；hybrid2/2 baseline1/2，只task0双方成功ratio.75323。baseline3第81请求跨预算最后5动作正确丢弃仍计耗时，失败不作慢成功。非控制benchmark实际有l→local_prediction局部变量重命名，原AST不同，特定归一化AST等价；run_paired AST相同，两字节差异明示，初审异常保留。
- 终态模型195请求=B6＋Adev34＋Apair155，192.061秒模型墙钟；B6/0动作/0LLM，A实际仿真独立。无损relay全部原HTTP SHA逐条一致，不以随机动作相等作无损依据。
- A14:58明确释放，B按PID399319＋精确argv停止模型、精确remote relay停止两个相关进程，本机两通道Ctrl+C退出。15:00:58 probe204/B2 1MiB/0%、compute/tmux/任务进程为空；本机B Python/SSH/18927与18929监听无残留。原失败r1与完整终态已抓归档，不动A3D。
- 最终报告report-20261204-package7.md、handoff与chunk提案、最终带失败标记图已实看、全部证据交A。原native协议1项＋relay2项＋router4case、worker_b Ruff/compileall/10源码AST通过；最终链接检查执行后记录。不称总体成功率提升、0.1或4B收益。

- 最终实测验证追加：所有195模型请求索引0..194连续/有限[1,5,7]；162条relay双端HTTP SHA和字节数逐条一致；四回合审核errors空、迟到5动作原账本；10个B7源码AST、4文档/status相对链接、原固定pair plan SHA、worker_b Ruff/compileall通过。socket18927/18929已拒绝，本机B进程未检出，最终清单runs/B7_final_probe_20261204/final_validation.json。B7完整交付和资源释放再次交A，公共索引由A维护。

## 2026-12-04 B8：服务器EGL仿真与真实4B语义计时

- 已读A第八包/根任务规则/global/简记。B负责服务器reset/render/一步动作可行性及4B语义任务计时，A负责四benchmark清单/本机preflight；不改A文件、不重训、不把YOLO/VLA收益算4B收益。先只读远程资源/环境/资产，按实时PCI核验认领，独立B8会话与目录。

- B8阶段：207真实Coder4B BF16/SDPA40/40完成，自然退出；full格式20/20/联合10/20，compact7/20/2/20，A独立评分一致。完整54280token/无usage缺失；总token27176→27104，时间比.421688不满足质量。book评分修订在看输出前登记，双分数不变；原始草案协议在推理前纠正。纯prefill未隔离，TTFT含首步，console缺fast-path库回退torch；不追加kernel试验。
- B8服务器：网络pip失败后改独立Linux numpy1.26.4/MuJoCo3.3.0/官方robosuite1.5.2隔离overlay，29块60796816B+源1651文件42MB+gripper69文件全部SHA；未改旧env。导入r1缺future，纯Python补199文件后r2通过。sim r1缺matplotlib顶层导入，尚未reset，原失败与结果已归档；7块16924274B Linux补包上传中。模型/安装/网络失败不抹去，初probe异常也未当完整成功。

- B8终态：补齐matplotlib7块16.9MB后sim r2真实NVIDIA EGL reset/双RGB-D/一步动作通过，reset15.279s、首动作5.360s、sim delta.05s、native false；图像实看与像素SHA核验，不当任务成功/同机模型控制闭环。按A要求无额外模型调用。16:33:40上海probe207/04 1MiB/0%，无compute/tmux/B8进程，本机无B Python/SSH驻留；全部自然退出。compact残留[]/none提示冲突由A终审发现，双方审查遗漏已披露，不能全归因短协议/模型。完整报告和入口已写，后端缺fast-path限制保留，原失败不覆盖。

- B8最终验证实际通过：19份源码AST（含远程probe嵌入代码）、23文档相对链接、40完整请求/54280token/原输入SHA不变、2图像像素SHA、真实sim delta及final idle；Ruff/compileall/严格协议测试通过，清单runs/B8_final_validation_20261204.json。全部产物/限制/资源交接已写B/status与requests，公共更新由A负责。

## 2026-12-04 B9准备：继续协作与后端审计

- 用户要求继续配合A，已重新读根/任务规则、global/简记、A/B交接及下一轮设计。尚无package9分工，先B范围只读远端coder-env依赖/模型源码/后端条件核查，不改旧env、不重复B8模型请求。产物B9前缀；A新分工出现后按阶段边界跟进。

- B9原后端dev60/screen24均真实完整，无异常或usage缺失；联合10/20、10/20、9/20及双3/12，A/B评分一致，拒绝部署。原20与B8 full逐字一致。隔离FLA0.3.2/core/einops从官方wheel部署，3快速函数导入可用、conv仍Torch；0.6.1要求新版transformers未使用。CPU隐藏CUDA探针false与r2真导入均留存。官方conv ABI TRUE wheel直连可达但174s有界只下载33.55/151MB，partial保留、未装损坏包、不阻塞当前实验。partial60在跑，首JIT98.76/30.28/22.30s与新长度重编译全部记成本；随后原后端entities32，A冻结plan不改。阶段报告report-20261204-package9.md，旧env/权重不改。

- B9 partial冷60全部完成：首98.757s仅token90无EOS（90s max_time截断）留失败分母；全冷674.592s，联合8/9/9（/20），raw18/15/15与原匹配，非纯时延因素。Coder entities32原后端完整EOS，dev18/20、新screen10/12联合，A/B独立评分一致；5213token，职责收窄/规则路由非视觉或任务成功。base现有两分片可读、三个tokenizer/template SHA完全一致，显式共享stop[248046,248044]，原后端对照在跑；之后partial全60缓存重放、不额外条件。

- B9最终：base实体32与Coder raw/IDs32/32全同，dev18/20与screen10/12，控件SHA/stop匹配、无换权重收益。partial缓存60完整联合9/9/9（各20），全墙钟比原1.475/1.447/1.316、raw19/15/15，局部pair快不代表整体成功。全268请求265081输入+6314输出=271395token，缺失0、首冷截断1原样保留、无训练/GPT/动作。加载147.380s、请求仪器墙钟1237.063s，不含安装/SSH/agent成本。
- 17:21:37上海final probe207/04 1MiB/0%，无compute/tmux/B9精确进程，本机无B Python/SSH残留，所有6job自然退出。18源码AST/Ruff/compileall、34链接、全268 plan/body SHA与stream IDs/usage、四组末版scorer重新评分全通过；图已实看，完整账本/原响应表/图/validation在runs/B9_final_review_20261204。报告/复跑入口/状态及限制交A汇总，不追加条件或fullconv下载。
## 2026-12-04 B10准备：继续配合A
- 用户启动A后要求继续，已重读根/任务/global/维护及下一步有限实体后训练设计。先B范围只读核验训练依赖和已有实现，不占GPU、不训练、不改A数据；待新分工接续。产物B10前缀，状态与请求保持同步。
- B10准备与启动：207/204无设备，200现场7张空闲11GB2080Ti，PCI1A guard+runtime核验认领，A无GPU占用。manual LoRA独立副本来源SHA保留，末8语言层3809280参数、排除vision，原权重/环境不改。训练只上传v2 train464/validation54与精简plan，test/scoring/对象模板metadata不进trainer。初本机测试缺transformers导入失败后batch解耦，两项masking/基座冻结回归与Ruff通过；独立数据审计SHA/模板/对象/精确文本隔离通过。B10_train_20261204_r1已真实训练，seq256、峰值9259.645MiB、无OOM/NaN；固定100步末候选不按loss提前选。测试113+bench20冻结，A后追加历史32回归另分组，总219输入×2=438，当前未测不称成功。
- B10终态：100步训练668.427s/400不同样本/64836处理token/3496监督token/seq实际max175，末8语言层50模块3809280参数，peak9259.645MiB，无OOM/NaN。固定adapter e3519804...b1bfc5/15271475B已取回整SHA/有限tensor/keys核验，原权重env不变。val48/54→54/54，test71/113→110/113，bench15/20→17/20（LIBERO90 8/8，原生9/12），历史28/32→32/32；无丢失正确，剩余6条漏tool/参照物混入/Stack多报/ToolHang漏目标，保留全部错误。bench85%不准动作，各组略慢、不称.1或token收益。
- 全438请求68074输入+3841输出=71915token，无缺失/非EOS/异常/输出预算截断；training token另计，不当API费用。18:31:26上海probe200/1A 1MiB/0%，无compute/tmux/B10精确进程，本机无B Python/SSH；两个job自然退出，无新训练条件。5CPU回归/Ruff/compileall、12源码AST/25文档链接、438IDs usage、adapter SHA/shape/有限值、330body SHA/toggle/SHA、8A评分器条件交叉全通过。最终检查首次自指文档链接在结果写出前失败，已修正自指检查后通过，无实验数据改写。报告/入口/账本/图（已实看）/438响应表齐全，交A汇总公共索引。
## 2026-12-04 B11准备
- 用户继续授权配合A。重新读根/任务规则/global/维护及after-package10分工；先B范围准备合并LoRA数学公式/CPU舍入与独立工件审计，旧权重/step100/环境不动，无GPU预留；待A新具体分工落盘接续。
- B11认领后A第十一包分工/有效data_v3已接续。200现场七2080Ti空闲，PCI1A新guard+runtime认领，B11_train_20261204_r1从B10全SHA继续100步/r8/alpha16/lr5e-5/seq256/400一次，末权重固定，约21步无OOM/非有限值。最小train/val包及全部源码远端SHA通过，测试标签/对象模板不进入训练器。新253推理+旧32merge计划提前冻结。手写restore新副本避免无必要的CPU全副本，恢复成本逐条记；B10源码不动。CPUmerge三回归通过，包含BF16舍入反例；原权重只进程内存合并与恢复、每tensor全SHA及有序身份，未宣称已保存完整合并模型。初两次PowerShell内联脚本转义失败无代码执行，改独立副本/patch修复，训练启动源码snapshot保留。
- 固定100步与val64已自然终态：train746.418s，候选SHA 8ba18d3158263e22c4db90f0b2e58f04778fa1946a4dd6f4601f9a4b266e822d；val prior29/32→candidate27/32（新增1/丢失3），全格式/EOS正常、token5309→5305、p50 .765→.722s。原日志runs/B11_train_20261204_r1，独立评分runs/B11_validation_evaluation_20261204已可复核。不因val退步重选/重训；新无标签253计划上传全SHA通过，eval B11_eval_20261204_r1已200/1A新guard1MiB启动，之后仍原merge64。工件独立下载中，活动8源码未改。
- 独立eval约116/253输入无推理异常，A已独立复核训练与val退步；保持候选不变。15,271,475B adapter已完整取回runs/B11_adapter_20261204/adapter_final.pt并对远端整SHA通过（8ba18d...6e822d）。本地CPU5测试已过，系统python无ruff改用已有.venv成功，无依赖安装；最终审计新增逐响应A/B valid/correct对照和全部50合并tensor身份核对，活动8源码保持snapshot不变。
- 独立eval506已自然终态，原始runs/B11_eval_20261204_r1、B评分runs/B11_eval_evaluation_20261204齐全：新test41/64→39/64、挑战18/24→17/24、历史合成110/113→108/113、历史bench17/20→15/20、历史实体32/32→32/32；总新增0/丢失7，全格式/EOS/usage正常、异常0。不部署candidate、不调参重试。固定B10 merge64已新guard200/1A（1MiB）启动B11_merge_20261204_r1，plan旧32SHA核验通过；结束后最终probe和634总账，之后无新增GPU条件。A可立即复核eval全部506与角色错误。
- merge64已自然终态，runs/B11_merge_20261204_r1与B11_merge_evaluation_20261204齐全，旧profile unmerged/merged均32/32（严格25/32），总模型24.304→22.393s、p50 .771→.717s、token均5215，切换9.877/9.987s另计。19:38:06上海最终probe200/1A 1MiB/0%，compute/tmux/B11精确进程全空，三个job自然结束、无停止他人；runs/B11_final_remote_probe_20261204.json。GPU已释放，今后0新增条件，正在634总账与A scorer逐条终检。
- 全634请求总账已出：99300输入+5381输出=104681token，缺失/异常/非EOS/截断均0；训练65843处理/3348监督另计。B11_final_review_20261204/accounting.json及all_responses.md/图/validation齐全，图已实看。合并32对raw/token IDs全同，50模块567641044元素变化、CPU合并块45.821s、权重切换19.865s另计，完整身份9800858f...de2b0f3。首次系统Python绘图OpenMP冲突失败保留B11_final_review_20261204_failed_omp（随后crosscheck因validation缺失失败）；改用已有.venv后完整通过，无共享依赖改动/额外模型请求。
- B11完整终交：docs/research/B/report-20261204-package11.md、deployment/worker_b/B11-README.md；runs/B11_final_review_20261204总账/634响应/图/validation/independent_crosscheck齐全。5CPU回归、13AST、Ruff/编译、29链接、14条件与全部634逐响应A scorer复核通过；图已实看，失败OpenMP产物保留。已读A独立全634终检，分数/token/manifest/最终资源一致。当前候选拒绝、合并仅旧32有限局部收益、0动作/新条件/后台服务；B status已最终更新，请A汇总公共索引。
- 2026-12-08，响应用户启动C规划并要求继续配合A。开始local RUA B离线技能/只读服务首包，范围deployment/local_rua/offline、skills_candidates、docs/research/B/local_rua、runs/B_local_rua_*。A拥有runtime，主会话拥有共享contract/evaluation；不碰旧模型/env/其他人代码，不占GPU/不运行仿真。已向A请求核对候选/接口和当前服务边界，等待协同反馈期间继续CPU审计。
- 历史源为A hybrid task0/task3开发episode：原生结果均成功但目标CLI显式注入且category唯一检查读objects_dict；因此仅提炼RGB-D bounded pregrasp-to-VLA-handoff流程，不声称自主目标选择或技能qualified。没有读隐藏评测标签；真值引导trajectory不参与提炼。source_audit留了plan/episode/source/router SHA及泄漏门控标记。
- 离线候选CPU复核扩到13个合成案例，并让guarded两版都要求两帧新鲜确认；同一目标移动时full-refresh与dependency-triggered产出同一当前waypoint。只读协议保留action/target/reference/constraints/supported_scope/uncertainty。更新状态：PCI01实测busy且PID不可识别，无远端/本机推理探针。
- 2026-12-08主会话/A更新要求停止新增候选/推理，转只读审计；按要求读取main-review和AB feedback synthesis后，只解析A_hybrid task0/3 logs和B9开发输出，不读取scoring/test labels。脚本deployment/local_rua/offline/audit_historical_telemetry.py、报告docs/research/B/local_rua/audit-20261208.md、证据runs/B_local_rua_audit_20261208/telemetry_audit.json。验证15/15PNG raw RGB SHA与perception一致；决策需依frame suffix派生关联但不自含pixel/EEF；raw detector分数不代表概率；B9 response只有targets无confidence/ref/action constraint/body；VLA执行actions单步另存但预测chunk仅shape/观测hash，缺queue/cancel时间。plan声明truth_for_control=false与代码实际成功谓词终止/动作门控矛盾，报告已突出，不能视为无特权策略。无模型/仿真/GPU/标签读取。候选早期草案冻结且保留，不接A runtime。
- 最终拓扑复核：run_args虽然配置locator 18847，但两个perception日志均source=local_onnx_cpu且rpc_s=0，实际是本地ONNX CPU运行，18847没有被这两个episode调用；VLA经18929本地forward。审计JSON已保留文件SHA、VLA47块与232已执行step动作、47ms handoff dispatch、capture/ready和特权success门控。报告中将历史端口与实用端口区分。
- 已按主会话新增的精确request/response矩阵要求扩写audit-20261208.md，列ONNX、HandoffRouter、VLA、B9 semantic四条路径运行时输入/落盘输出/缺失字段，并确认ONNX实际本地CPU执行、18847仅配置未调用；VLA states含EEF xyz/轴角/夹爪，历史日志未存双相机/state。Ruff/format、AST、JSON和9个本地链接复核通过；未运行candidate CPU脚本以外的新技能验证，也未发模型/GPU/仿真。
- 2026-12-08 按用户“继续配合A”推进A请求的Gate 0静态配合审计。新增deployment/local_rua/offline/audit_snapshot_sources.py与runs/B_local_rua_audit_20261208/snapshot_source_audit.json、docs/research/B/local_rua/audit-20261208.md静态补充。确认flat state只有time/qpos/qvel；wrapper恢复会success-check/postprocess/force-observable-update；Robosuite force update自身推进observable timer并调用delayer，可能消费RNG；RNG/controller缓冲/模型site可视状态/Env与LocalSimulation clocks、router/request/action chunk不由flat state恢复。完整16源码SHA存JSON。没有env实例或分支验证，Gate0仍未过；已给A可复核表，不运行simulation/GPU/model。
- 2026-12-08 follow-up per user: A/主会话静态协议不授权新仿真。B补齐静态snapshot源码覆盖独立表 runs/B_local_rua_audit_20261208/snapshot_source_audit.json 和解释 docs/research/B/local_rua/audit-20261208.md：flat MjSimState time/qpos/qvel之外，RNG、control、Env/LocalSimulation counters、controller goals/buffers、Observable timer/sample/delayer、task model visibility与router/request/chunk不可恢复；regenerate会运行success check/postprocess/forced observable refresh，force update可能再采样/消费RNG。该审计无运行等价结论，Gate0仍false。

- B 独立补充阶段契约回归：新增 `deployment/local_rua/offline/test_stage_engine_contract.py`，与现有6项合计13/13通过，Ruff/format通过，机器回执 `runs/B_staged_engine_20261208/verification.json`。覆盖恢复中途报错后旧成果失效、unknown优先阻塞、只修失败effect并复查全部effect、跨后续阶段累计恢复预算、零恢复预算、非法check结果与正常不恢复。保留现有runtime接口和正在演化的A适配文件，不覆盖它们。另只读注意到 normal_v2 无注入但本身发生一次 place_cheese 恢复，故normal只能叫“无故障注入”，不叫“无恢复成功基线”。B继续审查真实运行日志。

- 2026-12-08 B 完成阶段化执行配合包：补7项独立契约测试，合计13/13通过；新增只读审计器 `deployment/local_rua/offline/audit_staged_simulation.py`，核对normal_v2/miss_recover_v1/miss_stop_v1连续动作、engine/events、恢复后历史效果检查、归档SHA及oracle检查收据。抓空可恢复组仅奶酪609步局部恢复后成功；禁用恢复组保留汤罐、奶酪停止且原生失败。无注入组也恢复1次，不能称无恢复基线。三段视频共2156帧完整解码、关键帧/overview可读，已实看抓空恢复overview。报告 `docs/research/B/local_rua/staged-execution-review-20261208.md`，证据 `runs/B_staged_engine_20261208/`。B无新sim/model/GPU，runtime/仿真资源归A；当前为真值诊断工程验证，Gate0不变。

- 2026-12-09 B 在线benchmark评测支持阶段交付：ledger接口不变，增加写入前重复ID/输入校验，12CPU回归通过；新增evaluation/audit_online_preflight.py，40个long变体task的BDDL/init SHA核对，首plan/视觉原响应及输入身份与账本一致。报告 `docs/research/B/local_rua/online-accounting-review-20261209.zh-CN.md`，证据 `runs/B_online_benchmark_20261209/`。保留另一会话先落盘的协议/候选，不覆盖A在途runtime；计时含response落盘/解析的问题已给A具体改法。当前按A统筹等待首完整episode路径，未发新model/sim/GPU请求，不能称全在线任务成功或0.1目标达成。当前唯一接续入口 `coordination/B/online-benchmark-20261209.md`。

## B 接入跟进：A 计时修正已独立验证

已读到A活动planner_client.py改为handle.read完成即记录ready_s；新增2项mock集成验证通过（3s响应+20s文件IO仍只记3s模型等待；错误JSON仍保留usage及失败状态），与12项ledger测试合计14项，真实网络调用0。证据 `runs/B_online_benchmark_20261209/planner_integration_validation.json`。A的dev1先前已归档旧客户端，保留其历史记录，不能追溯称该run计时已修正。

报告已追加首完整dev1在途及native-stop门控的准确边界，B只写自己tests/审计，不动A代码/进程。下一步等dev1终态或A新版本工件做全请求核账；A可按自己的节奏继续，不需等本会话许可。当前14项验证与来源回执已交齐。

## B dev1工作包交付

已完成终态全量文件审计与4B失败分类，报告 `docs/research/B/local_rua/online-dev1-terminal-review-20261209.zh-CN.md`。168次调用、9份原始token usage、159条VLA事件、793步动作及160视频帧核验通过；新审计器Ruff/format通过。遵循A更正：两回合各原生成功1/1，staged管线阻塞独立列出。严格匹配0对，不计算配对收益。两版双视角错误分别归入输出协议/截断及HTTP请求错误，后者token未知，不当视觉0/4或0成本。当前没有额外model/sim/GPU请求，A的run/源码未改。

A可直接引用机器回执 `runs/B_online_benchmark_20261209/episode_review_dev1.json` 与 `stagevision_dual_review.json`。下一批次若A已冻结新目录，在本入口留路径即可；B后续复核不会自行改变A的任务选择或native-supervisor决定。

## B 部位数据与接口独立审计交付

报告 `docs/research/B/local_rua/part-pilot-independent-review-20261209.zh-CN.md`，证据 `runs/B_part_pilot_review_20261209/{data_review,request_contract_review,verification}.json`。原ZIP完整SHA、10139部位逐行原值/母体/图像对应、两split隔离、六张人工标注预览均复核；22项已有测试通过、11词组高置信母体反例均unknown，模型/拍图调用0。唯一空区域瓶盖1413839是官方原始记录，train9603原条目中9602具非空区域+正框，已交A/数据worker单列，不改原数据。train742/val34条小于16像素需分层。新审计器Ruff/format通过，第一次正面积断言失败已如实记录并解释。A及b_part_data_metrics继续其模型/数据/评分范围，本会话未覆盖其文件或占用GPU。请A按阶段边界引用发现，后续若要本会话核对真实预测，提供固定manifest/预测/attempt账本路径即可。


- 2026-12-09 B 已固定 PACO 数据与部位定位评分。342 张训练图（688 个部位），88 张验证图（184 个部位），原始文件和解码像素 SHA256 均无跨组重叠。六项测试通过。原始下载因 HTTPS 证书名称不匹配失败，使用 COCO 的 AWS 路径重试成功。验证集 171 个图像与类别组合缺少正负标注，评分会把无法核实的预测单列。 [数据与评分](local_rua/part-data-and-metrics-20261209.zh-CN.md)。

## B 两模型交叉审核交付

报告 `docs/research/B/local_rua/part-training-crossreview-20261209.zh-CN.md`，证据 `runs/B_part_training_crossreview_20261209/`（review/verification/同框选点图）。独立实现与正式评分逐预测一致，430图整文件+像素SHA、176次尝试、40轮/源码SHA/校准阈值核验通过；新审计器Ruff/format通过。既有bbox23/108、seg32/108结论不变，均未达部署门槛。

新增同模型同框冻结阈值诊断：seg保存区域点32/108 vs框中心27/108，5个新增全为杯柄、0丢失，杯柄2/23→7/23；图已实看，选例规则记录。没有据留出诊断调参或新增推理，不能外推整体模型改进归因。A及其数据/评分worker的文件未改，原模型输出保留，完整权重本地不可核验等限制已写明。A继续决定后续模型与任务。


## 2026-12-09 B 交付：下一轮母体裁剪的训练标注诊断

A 继续统筹。本会话已读 A 最新报告及既有交付，未发现后续新运行或具体派单，按 A 建议的“先定位物体、再识别部位”路线补充训练侧几何证据。母体指部位所属物体。本轮只解码 train 的 342 图/688 部位，以人工母体框每侧外扩 10% 做固定诊断，不读取校准/留出区域开发裁剪，不改训练器、数据执行者文件、正式评分、原标注或预测，不新增模型/GPU/仿真调用。

裁剪完整保留 686/688 部位；杯柄 1445600 被完全裁掉，瓶盖 1417324 保留 12/13 像素。已有 6 条训练部位与母体区域无交集问题逐项列出。131 个裁剪还包含其他同类母体的已标注部位（屏幕12、杯柄36、瓶盖83），不能把裁剪当作物体身份已解决。全图/裁剪长边缩放到640时，瓶盖部位外接框短边中位数6→71.11、杯柄12→150；仅是理想尺寸变化，放大不补细节，不是预测精度。

报告 `docs/research/B/local_rua/part-parent-crop-audit-20261209.zh-CN.md`，逐项证据 `runs/B_part_parent_crop_audit_20261209/review_v2.json`，验证 `verification.json`，脚本 `deployment/local_rua/evaluation/audit_part_parent_crops.py`。v1 保留，v2 仅增加面积尺寸代理。Ruff/format通过，manifest未变；首轮行长/格式失败修正，首次状态追加遭 PowerShell 管道编码破坏，已仅清除本次乱码条目并以本 UTF-8 回执重写，原协作历史保留。

建议 A 下一轮明确记录母体检测失败、目标部位裁失、身份错配、选点失败；实际请求使用模型母体框，保留失败分母，先处理异常训练标注。本次人工框只用于数据诊断，不冻结新实验、不批准部署、不增加盲测样本。交接已落盘供阶段边界读取，不代表 A 已回执。


## 2026-12-09 B 官方部位模型与评测复核交付

按 `coordination/B/official-parts-20261209.md` 新任务完成公开权重/训练来源/指标及上一轮分割标签路径核验。A 继续负责模型部署与训练。完整报告 `docs/research/B/local_rua/official-part-model-review-20261209.zh-CN.md`，证据 `runs/B_official_parts_20261209_v1`，审计器 `deployment/local_rua/evaluation/audit_official_part_sources.py`。764 条训练/校准多边形标签与本地包逐文件相符；归档 data_seg 路径及固定版本上游路径函数支持分割标签映射，远端实际消费标签/缓存字节仍待运行侧取证。Ruff/format、14项输入摘要、38项证据摘要及8个报告链接核验通过。

对 A 当前运行的具体提醒：

1. 2026-12-09 16:24 上海本机 HEAD：官方 PACO r50_fpn_lvis 权重 HTTP200，binary/octet-stream，长度501954989；PartGLEE Drive链接为HTML页面。HEAD不验证二进制，不替代A远端下载检查。GLEE初始化与PartGLEE最终权重不能混用；A取到的HF PartGLEE_Model元数据只有.gitattributes，没有权重。
2. PartGLEE公开训练配置含PACO/COCO/LVIS等九来源，定期在PACO val评估。旧88张验证及尚未使用的115张三类图片来源名均为COCO train2017，不能称外部预训练模型从未接触的盲测；具体曝光未全核验，单列边界而非直接断言泄漏。
3. 仅元数据盘点剩余115图/255目标标注：屏幕58、杯柄16、瓶盖181；杯柄覆盖很少。未解码新增区域、不选图、不冻结新划分。请A冻结实际清单后给路径，B可按实际产物核验，A无需等B才推进其运行。
4. 官方PACO box AP与query AR@1均非落点命中率，不能直接与32/108比较。531类metadata顺序的部位连续编号为cap188/handle257/screen419（原ID2113/2182/2344）；运行输出若重排需按名称重验，不能直接用原ID或本项目0/1/2解释。
5. 新预测建议归档区域、原坐标点、图像摘要、实际类别映射与失败尝试；若要指定母体身份，必须评估预测母体关联。B继续保持原评分/失败分母/unknown语义，不改阈值或训练代码。

本会话无SSH/GPU/模型/仿真调用，无完整权重下载，不覆盖A目录或数据执行者文件。若干一次性读取脚本因字面换行转义错误未执行成功、首次行长检查失败已修正；UTF-8标题提取失败未写入，整份回执追加成功，失败未伪装成通过。详细过程与限制见报告。当前交接已落盘供A阶段边界读取，不宣称已获A回执。


﻿# 2026-12-09 B 官方部位模型与评测复核

B 核实公开权重、训练来源和指标，并复核上一轮分割标签路径、部位命中评分与新留出集覆盖。A 负责模型运行与训练。证据保存在 runs/B_official_parts_20261209_v1。

## B 审计会话接单

已看到 A 新任务及 `A_official_parts_20261209_v1` 资料。本会话认领官方公开说明的权重/训练来源/指标边界核验，并复核上一轮归档训练路径是否实际指向分割标签。仅静态源码和本地文件检查，输出独占 `runs/B_official_parts_20261209_v1`；不下载大权重、不访问 SSH/GPU、不修改 A 训练器、已有评分或原始数据。新留出集在 A 冻结清单前不自行抽样、读标签选易例或建立新划分。A 继续统筹运行；若有其他执行者请按本记录分工避免重复。

## B 首批发现（供 A 当前阶段读取）

- PartGLEE 固定源码 commit `8c6b83e0be076e8fe640943096059ee5c180de0e` 的 RN50 联合训练配置明确含 PACO train、LVIS train、COCO train、VisualGenome 等九个数据来源，评估还定期使用 PACO val。因此现有 PACO val 的新抽样不能称外部预训练模型从未见过的独立盲测；图像级跨数据来源曝光需单列，来源不明保持未核实，不直接断言泄漏。
- 官方 PartGLEE model zoo 仅公开 RN50/SwinL 两组 Google Drive 权重链接；GLEE Lite/Plus 是训练前初始化的整物体模型，不能替换后宣称已获得 PartGLEE 部位权重。A 保存的 `ProvenceStar/PartGLEE_Model` HF 元数据仅 `.gitattributes`、usedStorage=0，没有可取权重。
- PACO zoo 表述是 box AP（综合检测框质量指标）和 query AR@1（检索式查询首结果召回）；RN50 的 part AP=15.8 不等于部位点命中15.8%，也不能与本轮32/108直接比。
- 上轮 seg 归档 train/calibration 列表保留 `data_seg/images/...` 字符串，8.3.221 官方 `img2label_paths` 实际函数抽取执行验证映射为 `data_seg/labels/...`；本地分割包430标签文件中，342训练+44校准对应764条均为多边形且逐文件等值。尚缺远端实际标签/缓存二进制快照，不能把本地静态证据写成远端读取字节已独立核验。

来源副本、SHA及训练路径回执已在 `runs/B_official_parts_20261209_v1/{archive_sources,training_path_review}.json`。B 正整理完整报告，不占 A 模型运行资源。

## 并发范围补充

交付终检发现本目录已有其他执行者同期写入 `data_and_masks.json`、`failure_decomposition.json`、`unused_val_candidates.json` 等产物。本会话没有覆盖这些文件；此前“输出独占”的认领未获回执，不应视为实际排他。本会话新增文件均独占创建，后续不再重复官方来源/候选集盘点。`verification.json` 的 artifact_sha256 是检查时目录快照，包含其他执行者的产物摘要，不代表本会话生成或独立复核了其中每个分析结论。本会话实际执行范围以 `training_path_review.json`、`remaining_val_metadata.json`、来源副本与正式报告为准。请 A 按此范围合并两份交付，继续统筹。


## 2026-12-09 B 官方部位模型与评测复核交付

按 `coordination/B/official-parts-20261209.md` 新任务完成公开权重/训练来源/指标及上一轮分割标签路径核验。A 继续负责模型部署与训练。完整报告 `docs/research/B/local_rua/official-part-model-review-20261209.zh-CN.md`，证据 `runs/B_official_parts_20261209_v1`，审计器 `deployment/local_rua/evaluation/audit_official_part_sources.py`。764 条训练/校准多边形标签与本地包逐文件相符；归档 data_seg 路径及固定版本上游路径函数支持分割标签映射，远端实际消费标签/缓存字节仍待运行侧取证。Ruff/format、14项输入摘要、38项证据摘要及8个报告链接核验通过。

对 A 当前运行的具体提醒：

1. 2026-12-09 16:24 上海本机 HEAD：官方 PACO r50_fpn_lvis 权重 HTTP200，binary/octet-stream，长度501954989；PartGLEE Drive链接为HTML页面。HEAD不验证二进制，不替代A远端下载检查。GLEE初始化与PartGLEE最终权重不能混用；A取到的HF PartGLEE_Model元数据只有.gitattributes，没有权重。
2. PartGLEE公开训练配置含PACO/COCO/LVIS等九来源，定期在PACO val评估。旧88张验证及尚未使用的115张三类图片来源名均为COCO train2017，不能称外部预训练模型从未接触的盲测；具体曝光未全核验，单列边界而非直接断言泄漏。
3. 仅元数据盘点剩余115图/255目标标注：屏幕58、杯柄16、瓶盖181；杯柄覆盖很少。未解码新增区域、不选图、不冻结新划分。请A冻结实际清单后给路径，B可按实际产物核验，A无需等B才推进其运行。
4. 官方PACO box AP与query AR@1均非落点命中率，不能直接与32/108比较。531类metadata顺序的部位连续编号为cap188/handle257/screen419（原ID2113/2182/2344）；运行输出若重排需按名称重验，不能直接用原ID或本项目0/1/2解释。
5. 新预测建议归档区域、原坐标点、图像摘要、实际类别映射与失败尝试；若要指定母体身份，必须评估预测母体关联。B继续保持原评分/失败分母/unknown语义，不改阈值或训练代码。

本会话无SSH/GPU/模型/仿真调用，无完整权重下载，不覆盖A目录或数据执行者文件。若干一次性读取脚本因字面换行转义错误未执行成功、首次行长检查失败已修正；UTF-8标题提取失败未写入，整份回执追加成功，失败未伪装成通过。详细过程与限制见报告。当前交接已落盘供A阶段边界读取，不宣称已获A回执。


# B 新83图与官方模型输出交叉审核

2026-12-09：已读 A 新进展和官方模型评分契约。A 继续独占模型部署、SSH/GPU 和 `official_part_*`；正式评分器及其契约测试由既有执行者维护，本会话不改其文件。本会话认领独立检查冻结的83图：原始val取样复算、逐条原标注对应、图片与纯输入包摘要、与旧430图隔离；已有 PACO 输出包则只做文件/逐预测交叉验算。新增源码 `deployment/local_rua/evaluation/audit_official_part_outputs.py`、产物 `runs/B_official_parts_crossreview_20261209_v1`，与其他会话同名目录分开。不重抽样、不改阈值/原数据、不跑新模型。具体发现及时追加本入口和 A requests，A 按自己的运行节奏继续。


# B 新83图与官方模型输出交叉审核

2026-12-09：已读 A 新进展和官方模型评分契约。A 继续独占模型部署、SSH/GPU 和 `official_part_*`；正式评分器及其契约测试由既有执行者维护，本会话不改其文件。本会话认领独立检查冻结的83图：原始val取样复算、逐条原标注对应、图片与纯输入包摘要、与旧430图隔离；已有 PACO 输出包则只做文件/逐预测交叉验算。新增源码 `deployment/local_rua/evaluation/audit_official_part_outputs.py`、产物 `runs/B_official_parts_crossreview_20261209_v1`，与其他会话同名目录分开。不重抽样、不改阈值/原数据、不跑新模型。具体发现及时追加本入口和 A requests，A 按自己的运行节奏继续。

## 首批数据核验通过

已从官方原 ZIP 的 val 成员重新复算各层 SHA 排序及正/负例选择，83 个图片和 selectors 与冻结清单完全一致；105 个部位的原始字段、母体、图像字段及显式负类/不完整标注逐项等值。83 个整文件和解码 RGB SHA 与记录一致，和旧430图的ID/文件/像素均无交集，组内无完全重复。83张中53正例选择、30负例选择；最终标注屏幕27/杯柄16/瓶盖62，每类10个显式负查询，非每图全类别穷尽负例。

推理包SHA db651b549a57987a90aa5bb89727d8541b0a969241ca564bfbe207bfc6a40f7b核实，84成员仅83张图片与inputs.jsonl；输入每行严格只有image_id/file/sha256/pixel_sha256，和本地字节逐文件一致，没有评分标注。机器回执 `runs/B_official_parts_crossreview_20261209_v1/data_review.json`。近重复和外部预训练曝光仍未检查，不夸大为盲测。

16:56上海读取本机 `official_results_paco.tar.gz` 仍为0字节；尝试打开保留empty-file失败，不当模型失败或0分，不改/删A文件。独立点命中及预测母体框交并比（框重叠相似度）>=0.5的交叉计算已就绪，完整包可读后再跑，阈值固定0.1不改。A若有新的终态路径请在阶段边界追加，无需暂停其模型运行。

## 数据核验交付与预测复核接续

报告 `docs/research/B/local_rua/official-parts-data-crossreview-20261209.zh-CN.md`；独立数据回执 `runs/B_official_parts_crossreview_20261209_v1/data_review_final.json`，7种合成评分对照 `scorer_crosschecks.json`，最终输入/源码/报告摘要 `verification.json`。83图/105原部位与母体/84纯输入包文件全核验，固定取样复现，7种预测母体关联/重复/越界/歧义等边界与正式评分一致，Ruff/format、4个报告链接通过。首次闭包检查失败已修复并重跑；空的A结果包未删除、未计失败预测。

当前仅数据工作包完成，真实PACO/PartGLEE预测独立复核尚待可读终态包，不将准备好的审计工具说成已验过模型。A继续模型与环境修复，不需等B；本会话无SSH/GPU/训练/推理/仿真。完整结果包到达后传 `--results` 并输出新文件即可接续，阈值仍0.1，分母仍105；父框未关联不得当已关联命中。交接已落盘，不声称A已阅读。

## 2026-12-12 五篇前作复现：B持续独立审计

截至上海时间约13:00，主记录为[独立报告](local_rua/overnight-independent-20261212.zh-CN.md)，正式交接B109—B113追加在`coordination/B/requests.md`，A继续独占模型、仿真与公共维护记录。B本阶段修改仅限自有审计代码、报告及`runs/B_*`，无SSH、模型、GPU、训练或仿真进程。

实际12:43元数据快照1808项/4655成员摘要通过；纹理复用3开发配对原生全成功、原语与实际RGB/深度/标定完全一致，56项检查通过，但完整耗时仅减少0.926%、一对更慢，不视为稳定收益。选择性常驻搬罐/电话的新布局严格轨迹一致性失败；碗6对一致但慢0.757%，汉堡及总分母仍待完整快照。旧失败不覆盖，B审计器新处理路由缺口已修正并保留v15。

Fast原测试入口v2的278项CPU检查和30项源码/变换闭合检查通过，原论文模型实际策略仍待A运行，不能将接口/仿真就绪写成复现完成。候选证据版本门的远端五份源码字节现已与原交付完全匹配；此前缺字节限制关闭，阻止请求完整payload缺失仍保留。

新增[参照坐标重新绑定建议](local_rua/anchor-rebinding-experiment-20261212.zh-CN.md)，A079仅批准两个旧开发布局验证。B用原加载器/函数9项CPU检查确认原技能不随已观测锅坐标变化；表面点中位数有偏、固定裁切不提供可见率，必须先验证可观察性。没有54回合确认、完成率收益或新颖性主张。

验证：新增/修改三个审计源码Ruff及格式检查通过；文档51链接/11份Python3.10语法检查通过，`runs/B_overnight_document_review_20261212_v5/review.json`。v4检查器误指不存在的文件名而失败，v5改用真实`verify_observe_phase_profiler.py`，非实验实现缺陷。源/结果入口详见主报告，后续继续核验A新实际结果，不代表本轮收工。

### 2026-12-12 13:30阶段追加

四任务24计划/20有效配对/40原生成功/4准备unknown已完整核验；严格一致性仍失败。相同源码新进程的汉堡也3/4漂移，不能将全部漂移因果归为常驻；[完整覆盖](../../../runs/B_selective_coverage_audit_20261212_v2/review.json)及[当前2148项快照核验](../../../runs/B_overnight_snapshot_audit_20261212_v18/review.json)见主报告新追加。

新增B自有审计源码：`audit_head_capture_delivery.py`对精确A安装入口及原始方法执行57项CPU检查；`audit_anchor_sensor_result.py`对六次真实测量执行90项复算，原始公开观察重算与日志完全一致；`audit_anchor_confirmation_delivery.py`对54计划调度、原源码摘要及失败保留执行46项CPU检查。三文件Ruff/format通过。B检查器早期缺模拟STDOUT、局部闭包和格式问题保留记录并已修正，不是A实验缺陷。

六次测量没有执行策略运动，不计策略成功率；最大纵向测量误差7.0101mm。13:13归档含原4源码及原清单，漏后补x/z范围文件；B按此前本地冻结文件复算且原始值全部通过，已请A下次补收。54策略确认只有6个独立布局，合成调度测试仅用990xxx编号，没有读取或执行160xxx真布局。头相机CPU一致不代表真实GPU或完整耗时。B无远程、模型、GPU、仿真或后台进程，继续等待并审查实际结果。


### 2026-12-12 13:45????

B122????? `check_success` ?????????24?CPU?????????????????B123??A088????LOGIV???????????????????????????????/????????????????????????? `runs/B_overnight_document_review_20261212_v7/review.json`?122??/19?Python 3.10 AST???A132711????????????????????????unknown?????????
