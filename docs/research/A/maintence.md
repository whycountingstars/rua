# Agent A 研究记录

## 2026-12-16：架构演进图与历史边界整理

用户要求整理架构变化并提供架构图。只读核对项目历史、hybrid、online_pipeline/planner_client、stage_engine/OracleSimulationAdapter及anchor_rebinding源码，建立[架构说明](advisor-20261216/architecture/架构演进说明.md)与[图册入口](advisor-20261216/architecture/index.html)。交付1总览＋6详细流程，共7张16:9 PNG/SVG/独立PDF、7页PDF合集、可编辑Word和目标架构Mermaid；目标架构明确未整合验证，RoboTwin冻结技能明确为并行实验线，4B语义明确未全面接入在线路径。真实运行、真值诊断、受限原型与计划分开标注；无新仿真/模型/训练，未修改运行源码或旧主报告。

7图逐图/组合预览实看；首次预览发现箭头穿过模块，已调整早期反馈、真值验收返回、在线阶段返回与冻结传感器路线。11来源SHA、7SVG XML、7页PDF文本、Word7内嵌图、10本地HTML目标均核验，便携副本逐文件SHA一致、ZIP CRC通过，结果architecture/verification.json。绘图脚本F规则检查通过；未为图形文档编写镜像单测。首次长补丁JS转义错误未写文件，改模板字符串；一次内联校验PowerShell引号错误未执行，改独立verify.py后通过。字体子集器MERG警告保留，已实际查看中文图和读取PDF文本正常。

便携目录：D:/量化数据/harnessvla paper/打包带走的/12-16导师汇报材料/架构演进；新增独立架构演进.zip，不覆盖此前完整汇报ZIP及其清单。原根材料index未改，用户从新增链接进入。

## 2026-12-16：先导前提检查收口与导师汇报材料交付

承接用户睡眠期授权，复用LocalSimulation/OnnxLocator实现独立edge_pilot，不改旧运行/B源码/权重。实跑libero_object_swap0与libero_90/76两次零策略动作预检、同书桌seed0两次中央真值抓取诊断（各180控制步；第二次仅增仪器），原错误均保留。旧任务为连续地面，不具真实桌边；书桌存在未命名碰撞几何，最初只按名字筛选漏掉，经所属body核实geom14真实台面。当前固定闭集ONNX无合法杯子/收纳盒目标；中央下探未到达，复测距离0.0727938m，native=false。不是贴边恢复0/2，不是视觉策略成绩，未尝试生成/恢复/训练；按先导前提门停止扩展。完整范围、图像和失败见[先导结果](advisor-20261216/04-先导结果.md)、runs/A_edge_pilot_20261215。新step不使用native_success控制动作，oracle模式显式truth=true。

交付[材料入口](advisor-20261216/index.html)：9页主报告PDF/可编辑Word/HTML、约2000字口头稿、导师追问、一页使用说明、先导结果、7张PNG/矢量PDF和7页图表合集；29行图表数据、15项原始摘要来源、8篇PDF原文定位/整SHA、可离线evidence及用户原笔记。历史token/视觉/语义/坐标/混合执行与作者成绩分别呈现，不声称五篇完整复现/整体提速/新机制已实现。便携目录D:/量化数据/harnessvla paper/打包带走的/12-16导师汇报材料，ZIP68,996,060B、SHA363420270b13f7a96d968ca43fc062cf6916819b759c0e722416cdbe92210b1b；109项文件清单（不含自引用manifest）逐项复制核SHA，zip CRC通过。

实际验证：7图实看（前5图单独、其余见PDF全页缩略审查），9页PDF无空页且关键数值存在；5份Word可解析，全部HTML本地链接存在，8篇论文关键片段均定位成功；源文件SHA匹配，最终pilot与实际v2源码AST一致。pilot Ruff check/format通过，材料生成器F规则检查通过，数据/结构校验通过；新低影响文档不增镜像单测。raw操作失败包括一次猜测perception.py不存在、一次rg引号正则失败、一次AST内联括号语法错误、首次pilot lint失败；均修正，不伪记通过。首次Edge导出因PowerShell脚本中文文件名编码未生成PDF，改ASCII临时名后实际成功；仅临时名改变，不改原报告。最终维护记录在ZIP生成后追加，不属于ZIP自包含清单；先前历史原始产物均不覆盖。

资源：本轮无远程/新模型服务/训练，所有仿真子进程自然结束；PDF导出使用独立隐藏headless Edge配置，不操作用户浏览器。当前无本轮命令session待收。后续须先有兼容抓取和合法视觉关系证据再冻结贴边对照，不把本次前提关闭当整个恢复目标完成。

## 2026-12-15：单操作目标贴边先导实验卡（未运行）

根据用户转述的dsh共识编写[先导A卡](local_rua/pilot-A-20261215-edge-recovery.zh-CN.md)，仅该先导，不扩主实验。只读核对hybrid/simulation、OracleSimulationAdapter和anchor_rebinding_policy：旧step有原生success动作门控，旧恢复直接读真值，坐标更新不证明贴边调整可行。本卡将接口隔离/配对/合法边界观测列待办，临时600秒/1000控制步/最多3代码版本为开发提案，未冻结未执行。保留预算截断、不根据结果临时延长；失败/拒绝/重生成/人工帮助及完整成本分列。更新讨论稿并检查链接；无新仿真、训练、模型/远端资源或agent，不把接口源码检查当实际动作结果。

## 2026-12-15：实验室新组合与现场程序适配讨论

用户确认近期仅仿真，首轮聚焦已知物体/已有动作接口的新组合，允许大模型现场生成、有限修复并验证后复用，优先先后依赖与步骤0还原、保留有效成果。A核对12月3日token报告/冻结计划/源码和后续PlannerClient，细读Tripwire/ReflexMem方法、限制及补充，另核对FastHarness/LoopEngine摘要，保留前作重合边界。产物：[讨论稿](local_rua/brainstorm-20261215-lab-compositional-rua.zh-CN.md)，仅用户决策和候选问题，非冻结计划/创新证明。无新训练、仿真、模型/远程服务或agent。组合补丁首次因公共简记标题匹配失败未写入，改用正文锚点；文档链接检查以本轮实际工具输出为准。

用户随后确认视觉小模型优先验收、不确定升级大模型；步骤0聚焦物体恢复到可继续操作状态。讨论稿已更新，保留逐阶段大模型验收作候选对照，并补充与直接重试的等预算比较；具体恢复状态/任务尚未选择，没有新实验。

## 2026-12-11：五篇直接前作的实验核查

本地94份PDF建立清单/逐页文本，重点核读Compile Once、SCAR、LOGIV、ForkCast、Fast-RUA实验及三篇监测/时间基线。内容/页码、权限/成本口径和长程持续效果/低成本验收实验见[报告](local_rua/prior-experiment-design-20261211.zh-CN.md)，文件SHA及18原文锚点在runs/A_prior_experiments_20261211_v1。不是94篇全量精读，无新机器人/训练/GPU或外部方法复现；提案不当新颖性或已实现优势。公共简记追加范围/失败/验证。

## 2026-12-11：几何绑定与复合评分

A/B协议已双方确认，A实际读取并采用B首轮三项边界；新增174帧事后几何绑定和229条复合诊断（30正/189负/10未知），无新模型/仿真/训练。B独立复算一致并发现4个绑定反例，A已修复，21测试/174合法帧/24拒收通过，A复跑B29项探针全符预期。旧失败与快照保留；B新版本最终REVIEW待实际回执。完整目的、条件、源码、失败与限制见[本轮报告](local_rua/visual-acceptance-20261211.zh-CN.md)，公共操作记录见[简记](../../../maintence.md)。不训练当前杯柄点头替代完成后端，身份/参照关系及独立布局仍缺。

13:32追加：A已实际接收B新SHA独立终检与正式报告，29探针/旧四失败重放全符预期、174合法帧通过，B007问题闭环。独立核验与A自检分别保留，原“待回执”为历史状态。完整视觉后端未实现，无训练/在线准入。

## 2026-12-10：视觉验收VA-20261210

已完成四条历史轨迹174帧/229目标检查的整物体＋时序/加杯柄点实测，输出完全相同，可判14.41%，完整目标两组全unknown。暂不训练当前点头解决完整验收。目的、源码/环境、全部条件、失败、验证及限制见[完整报告](local_rua/visual-acceptance-20261210.zh-CN.md)与[公共简记](../../../maintence.md)。A/B已采用单一文件协议发布任务/结果，B本轮ACK尚未收到。7测试/6源码检查/4视频全174帧解码通过，模型仿真自然退出，无远程调用。

## 2026-12-03：动态轨迹与状态证据

- 状态：进行中。分工、验收与连续任务队列见 [双 agent 协议](../../parallel-work.zh-CN.md)。
- 本地仿真，独立 `runs/A_*`；当前不启动远程模型。

- 实现动态采集与因果时序标签初版；每个控制步记录动作、sim time、EEF、物体速度/pose、实际接触与法向力，图像按 stride 抽样。标注要求持续双指接触＋离开支撑＋抬高＋相对运动稳定，不由动作名打标签。
- 初次 `A_trajectory_20261203_probe01` 在 JSON 写入时因 NumPy bool_ 失败，已显式转为 Python bool。6 项时序边界测试通过。`probe02/03` 均完成采集，但下探伺服预算不足/抓取点偏高，没有触及目标，事件为空；这是有价值的抓空负例，不算夹起成功。进一步修正下探深度/步数，旧产物保留。

- `probe04` 修正采集动作后，真实双指夹起、搬运、主动释放和落稳均出现：step127 lifted、277 lost_grasp、284 settled。`slip01` 在 step265 后仅对夹爪/目标接触 geom 的摩擦系数缩放 0.0005，物理仿真自然脱落，step270 lost_grasp，此时仍在发送闭爪；没有直接改物体 pose 或写入状态标签。`miss01` 偏移 9cm 抓取全程无 lifted/lost_grasp。以上原生整体任务均 false。
- 已增加事件时刻额外采图，避免 4Hz 固定抽样错过短状态事件。4Hz 只指仿真时间采样，不代表 4B 实时帧率。

- 测试任务族 object_swap/task3 的 bbq_sauce_1 轨迹 test01 也出现真实 lifted/lost_grasp/settled。验证族 libre_10_swap/task4 首次将语言“白色杯子”误写为 white_mug_1，实际实例为 porcelain_mug_1，validation01 因 KeyError 退出；validation02 使用实际实例完成夹起/释放/落稳。新增目标名校验错误信息，避免继续静默错配。审计脚本初次补丁误写字面换行导致 SyntaxError，已修正实际换行后重查。
- 补验证任务族：`libero_10_swap/task4` 的哈希预先落 validation。初版 `A_validation_snapshots_20261203_v1` 暴露负例构造错误：场景有 white/yellow mug，却按 exact instance 名称把 coffee_mug 作为 absent。已在采集器根据 mug/cup 等别名回避该类查询，增加回归测试，v2 用 banana_1；旧 v1 不进入训练/评分。冻结 object_swap v3 没有该类物体，不受此修复影响。

- 窗口导出独立复核：`A_temporal_windows_20261203_v1` 的 364 个窗口混入真值事件触发的额外采样，可能让模型通过不规则时间间隔猜标签。v1 仅作调试产物；v2 改为固定 control_step % stride 网格，额外事件图仅作审计，不进入模型上下文。事件只标注在窗口起点之后、终点之前且有前后可见帧的变化，避免起点已经发生的状态或未来信息进入事件目标。

- 本轮正式窗口 `runs/A_temporal_windows_20261203_v2`：5 轨迹、355 窗口、185 train / 79 validation / 91 test，三组各一 BDDL 任务族；每窗 3 个固定时刻×2 相机，夹爪/EEF/动作只读；teacher state、pose、contacts、native success、stage 不进入模型请求。时序格式/身份/状态混淆和事件误报/漏报评分器已实现，输入摘要包含机器人状态而非只检查一张图。
- 检查：13 项时序标签/真值隔离/固定间隔/未来标签独立性/错帧/状态事件误报测试通过，Ruff 通过。静态负例修复后原 9 项增为 10 项通过；独立验证快照 v2 已采 12 查询并导出 validation SFT，旧错误 v1 保留排除。
- 真实轨迹可视核对：grasp01/validation02/slip01 的审计拼图显示目标确实随夹爪上升、脱离后落回支撑；与接触力/速度/标签核对一致。不是专家认证或套件成绩。已记录目标名误用、JSON bool、换行补丁和动作预算失败，未清除重跑历史。

## 本轮 A 工作包交付

- 状态：动态采集→真实对照→时序标签→跨族 train/validation/test→固定网格短窗监督→全量请求/数据审计全部走完。源码与用法见 [trajectory README](../../../deployment/trajectory/README.md)。
- 最终数据：[窗口结果](../../../runs/A_temporal_windows_20261203_v2/result.json)、[全量审计](../../../runs/A_temporal_windows_20261203_v2/audit.json)。5 条真实轨迹累计 1808 条逐控制步真值/机器人同步记录，748 张图像（含事件诊断帧）；模型监督只用固定网格上下文，355 窗口、185 train / 79 validation / 91 test。
- 全量审计：355 窗口与请求构造 dry-run 完成，实际模型请求 0、真值字段检测 0、跨 split 相同图片 0、未来帧 0；oracle 状态/事件回放 100% 只说明评分链路可用。正常抓取、低摩擦滑落、验证与测试轨迹均有 lifted/lost_grasp/settled；miss 对照没有事件。每个状态事件都有对应诊断图片；13 项时序测试、10 项静态边界测试、Ruff、compileall 通过。
- 训练仍未启动，training_ready=false：只有 3 个任务族、验证/测试各一条、稀有事件很少、无 native success 正例、标签阈值需独立审查。不能用轨迹内重叠窗口数量代替数据多样性，也不能据此宣称真实 4Hz 感知或 token 收益。
- 运行资源：A 的本机仿真与采集进程均正常退出，无远程模型/隧道操作；B 的 207 服务独立运行由 B 收尾，A 不停止。已看到并只读复核 `runs/B_compact_20261203_r4/result.json`，真实 1 Python＋1 finish、0 动作且明确身份未验证，补齐此前失败的精简报告链路；B 视觉基线仍在进行，结论等待其报告。
- 后续队列：根据 B 的固定视觉错误分布扩充对应图像/对象/视角，独立复核时序启发式阈值、补遮挡与接触边界、增加验证/测试轨迹和 native success 正例，再选择训练器与小规模 SFT/LoRA。研究结论和必要边界已写 global.md；双方通过 coordination 继续交接，无需用户逐步确认。

## 第二个 A 工作包：边界数据与标注质量

- 状态：进行中。用户再次要求持续推进；B 的服务/运行文件只读，A 继续本机/离线工作。先独立核对 B 的 24×2 视觉响应与错误分布，再补目标/遮挡、时序标签反例与质量筛选；首包运行产物不改写。

- B 独立错误归类完成，基于全部 v3 实例掩码区分正确目标/其他物体/背景/拒答/absent幻觉/格式；v2报告实际6图48请求。初版unique_images用了源数据40图，已保留v1并更正为实际预测图数，不改变B严格成绩。
- 新增标签v2：修复旧版已确认held后短暂失接触、单帧恢复就过早报告held的问题；长时间无接触且无位移证据时过期为unknown，不凭空打lost_grasp；恢复确认不再凭空重复lifted。旧labels.py/旧产物冻结，collector/audit支持显式版本，relabel工具把旧真值重标到新目录并保留源摘要和变化清单。新增回归覆盖旧版确实误报的输入，不只测试自洽。

- 补数据：对42张原始仿真图做6种对齐变换（clean/shift/zoom/partial/full occlusion/dim），得到252图1992查询，原任务分组保留。遮挡同时扣除实例mask并将patch内深度置NaN，所有扰动单独记录；这不是252独立场景。3项对齐/遮挡边界测试通过。规划LoRA仅使用128 train、16 validation、16 test，tiny目标6个排除，GT选点改为mask内最深点并量化4位仍复核命中；固定种子/64步/不按test选权重。
- 训练实现：采用独立手工LowRankLinear适配器，只训练最后8层语言投影（rank8），视觉和原模型冻结，不安装/修改旧推理环境；checkpoint与base分离。CPU测试发现detach().cpu()在CPU上共享存储导致快照被原地清零，已加clone修复，避免错误的保存/恢复；修复后再运行检查。训练是有限工程试验，deployment_ready=false，不能以loss下降当视觉提升。

- 207新任务A_locator_20261203_r1已真实加载权重，开始固定32查询训练前预测；原模型约9GB显存，未见OOM。此时还不能记优化步已完成；结果以最终result/训练日志为准。适配器只保存独立张量，原checkpoint/环境未改。复用coder-env，没有新增PEFT依赖。
- v2标注已重放5轨迹1808记录，只有slip/control267从held更正unknown，原12个真实状态事件全部保留；新窗口v3仍355且审计通过，首包v2不覆盖。新增合成数据全量1992查询审计通过，252文件对应250独特像素图，说明增强数量不等于独立样本数。

- 训练r1已实际开始反向传播与优化，前几个step loss/grad均有限，峰值显存约9.6GB；未按中间测试结果调参。GPU结果以终态/配对评分为准。
- 新轨迹 `runs/A_trajectory_20261203_success01`：脚本真值引导抓取→跨障碍→篮子上方→下放→释放→撤离，564记录/230图，native_success从step464起持续true直到563；held/lost_grasp/settled事件分别127/466/475，完成和落稳是不同时间。audit通过。只能称采集脚本在当前条件成功，不是4B自主或新训练模型成绩。

- 另补独立test族成功轨迹success_test01，792记录/324图、原生success=true、完整事件/时间审计通过。未把新原生成功标签送入当前定位训练；任务完成正例与现有v3状态SFT分开保存，未来需独立设计完成判断数据。
- 跟踪探索：使用已有cv2稀疏LK，第一帧用oracle目标mask/点初始化，后续只读RGB，不再用真值过滤输出。agentview正常放置92/92已跟踪帧命中，滑落68/68；但抓空对照只有6/21命中，15次跟踪了背景/遮挡物；独立test成功轨迹135/136命中、22unknown。说明高速光流一致性仍不能证明身份，不能把0.5ms局部跟踪时延直接当稳定模型FPS。原始失败结果已留档，不挑好案例。

- 细节限制：跟踪的latency统计包含失效后直接unknown的空返回，因此unknown多的序列p50很低，不能当实际光流计算耗时；oracle种子不是4B预测，未接动作。部分“错跟”可能是遮挡时仍输出原位置，不能当成新的物体身份已确认。
- 默认V2采集的labeller_sha256最初仍指向V1文件，已修正新代码按版本记录文件；已采两条success的旧字段保留，schema与事件审计均明确是V2，不用该旧hash证明可复现。新版本应同时保存源码/版本，不能只看文件名。

## 首轮真实LoRA结果：工程通过，定位不通过

- 207 r1完成64步，3,809,280可训练参数/约45.43亿总参数；777.35秒，peak allocated 9564.30MiB，adapter reload核验通过，独立适配器SHA256 `cb3309033f82877c62eca594f80c947f9f348e4714943a6d94a66295d0113aae`。训练source/base/adapter分离，未替换原模型。before/after各32固定查询均保存。
- 结果详见 `runs/A_locator_evaluation_20261203_r1_reviewed/summary.json`：after32/32严格四字段，但31条unknown、1条visible；真实可见validation0/7、test1/8。缺失目标均回复unknown而非正确absent。该适配器不可部署，不接机器人，不能把总semantic_correct7/16或8/16包装成识别可靠。
- before32/32格式不合规，典型是Markdown里的list与bbox_2d，不是B诊断成绩被复现为0：本轮256图/图先文本后/固定新任务族与B的1024图/文本先图后不同，不能归因于同一因素或宣称GRPO损伤。本轮前后输入完全相同，配对只说明当前输入与小样本适配的结果。
- 验证loss 0.8124→0.0243只在前4条absence/unknown查询计算，没有任何visible；这个命名过宽，reviewed报告显式列出样本，不能当全验证集或定位精度。train loss首末不在同一批，也不作为收益结论。
- before输出2475token/229.13秒、after919token/100.65秒，但主要因塌缩unknown，绝不称省token或推理优化成功；训练128样本仅一轮、unknown55/visible66/absent7且token级目标偏差/验证类别偏移，均是待对照解释，不能武断因果。
- 资源：终态result passed只是执行流程/保存完成，deployment_ready=false；作业自然退出、GPU2MiB/0%，已通知B第二包可重新核验接手。A不再启动GPU，继续离线总结与下一版质量约束。

- 末次独立base完整SHA核验两份权重均仍与manifest相同，A进程为空、A tmux不存在；证据 `runs/A_locator_20261203_r1_results/final_check.txt`。之后B已开始第二包，其GPU状态由B自行管理，A不停止B或宣称整机长期空闲。
- 下一版准备（未训练）：新增完全不同的goal/task5 validation和spatial/task5 test源图22查询，固定BDDL哈希分组。r2预案128 train=96visible+16unknown+16absent，旧r1保留集已视为开发历史，不能继续称未见测试；fresh评估尚缺unknown遮挡类，须先补齐与统一输入版式、全类loss再执行。B现用GPU，A未排r2，不为完成当前轮再盲目加训。

## 第二包收尾：本地产物与交接完成

- 适配器传输完成，15,271,475字节，SHA256与训练终态一致；CPU以`torch.load(weights_only=True)`核验100张量、3,809,280参数、全部有限、键名与配置一致。[完整性清单](../../../runs/A_locator_20261203_r1_results/artifact_manifest.json)记录手工LoRA格式、原模型revision、配置与当前本机源码摘要；当前源码摘要不冒充远程执行时源码证明。
- 本包累计17项perception、16项trajectory、2项adapter，共35项测试通过，Ruff/compileall通过；本次额外执行CPU产物核验与文档检查，未重复GPU训练。
- A第二包完成；r2仍prepared_not_executed，fresh验证/测试缺unknown遮挡覆盖，尚不具备执行条件。
- B第二包在207做长提示/版式对照，204下载基座；A不启动GPU、不停止B进程。final_check是A退出时快照，不代表当前整机空闲。
- 收尾文档首次经PowerShell管道写入时中文被替换为问号，已用直接UTF-8补丁修复；原实验数据未受影响。

## 第三个A包：0.10 token联合验收与新闭环

- 用户要求总token降至原来的0.1并提高成功率。验收与分工写入[token目标](token-target-20261203.md)，新增deployment/efficiency/（A独占）；B继续原版4B/通用基座，不启动额外agent、不修改B文件。所有实验仅本机仿真，不是真实机器人。
- 新增完整attempt账本、模型分组、失败unknown usage、缓存token仍计总量、raw provider total保留、成对任务/初始图像/预算核对。Codex聚合内部重试不透明时严格验收拒绝，只报reported量。曾发现网关total=input+output+额外推理，v2旧result少计439，后续review按raw ledger更正为31019，不改写原证据。
- 新增独立精简planner：同GPT-5.6 direct Chat Completions、短API、紧凑工具反馈、保留最新RGB和历史代码/关键结果/错误；不依赖4B、不使用真值控制，SAM3/VLA关闭。不修改src通用runtime。v1因错误引用robo._timeout在模型调用前失败，保留0请求结果，修复为_stop_episode后重跑。
- 同object_swap/task0/seed0开发对照600步、6决策：原版Codex原生成功，247控制步、196797 reported tokens（166144 cached input）；精简v2失败，167步、31019 tokens，比例0.1576，uncached input反增14.4%，不能称费用/成功收益。v3第二次请求余额403，unknown usage保留。之后B转述用户已恢复额度，单次15token短探测HTTP200，继续有限对照。
- v4精简器原生成功，209步、21137tokens、4请求，比例0.1074、81.76秒；仍比0.10高且是反复调过的开发场景，不宣称目标达到/成功率提高。v5最近仅留一轮，27027tokens后触发请求间预算终止，失败也保留。开发成本不丢弃，不挑最好版本当总体成绩。
- 已固定两任务smoke计划runs/A_efficiency_paired_20261203_v1/plan.json，task1和3、seed0、600步/6决策、源码摘要、candidate recent_turns=1，输出前固定并执行；结果不得用于修改此计划或换任务。不是正式benchmark，新任务也不能等同全新视觉类别。
- 确定性同帧cache要求episode/camera/frame/RGB/标定/机器人状态/model/prompt/layout/target完整匹配，运动失效、拒绝随机请求、不缓存错误。冻结真实B低温24输出各构造10次重复，216hit/24miss、理论token0.1，但actual_model_requests=0，真实定位仍8/18，不能冒充线上收益或改善。上下文离线回放只报字符/图片数，不能把字符当token。
- r2数据：新增真实1024 goal/spatial源RGB，fresh6种对齐变体24图132查询；train只增强冻结源的train组，28源图→168文件/167独特RGB、1344查询。全部mask/depth/RGB审计通过；选择128train/60validation/71test、117独特图，train96visible/16unknown/16absent，validation45/3/12，test51/8/12。数据preflight通过，仍是相关小样本、仅2个评估族；GPU、processor/token、上下文和显存未检查，training_started=false。
- r2修复：输入顺序显式text_image，保留r1默认image_text供历史复现；processor支持计划min/max像素；验证loss不再截前4条，要求visible/unknown/absent全覆盖并输出每条/每类loss，合成回归能揭示旧偏差。新源码尚未上传/执行远程，不能称新训练已通过。当前B报告207 GPU可见性变化，A不抢资源。

- 第三包最终配对：task1 baseline279666失败/candidate24264失败；task3 baseline222422成功/candidate20137成功。合计502088→44401，reported比例0.08843，双方成功1/2，无已成功回合退化；strict accepted=false（成功率未升、Codex内部retry不透明）。成功task3单独0.09054，不能用失败提前终止解释全部收益；也不能外推整体成功率或归因4B。完整[第三包报告](report-20261203-package3.md)。
- 研发已知reported总量826138，另1次quota失败usage未知及Codex内部不透明成本；固定对照与开发成本分开，不抹除失败。13efficiency＋4training＋3augment测试、相关Ruff/compileall通过，r2全量数据审计与选定259条preflight通过。终图/比较图已实际查看，源码快照/初图/动作与决策预算一致。A所有仿真正常退出，未访问GPU；B继续基座作业。

## 第五个A包开始：可靠定位 >90%（2026-12-03）

- 第五包最终收尾：纯推理权重39块全部SHA＋本机40,850,187字节完整SHA4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13通过，候选路径真实存在。23perception＋4reliability＋16trajectory共43测试通过，30源码AST解析、Ruff、全部报告相对链接/编码核验通过，清单runs/A_reliability_20261203_review/final_validation.json。原4B/VLA、B目录未动；全部训练/后检查模型退出并已交接释放GPU。包内限定新动态test门槛通过，不称所有相机/类别/分辨率达标，不称闭环成功率提高或全链0.1延时。

- 19:02 r2完整24轮已终态：动态val选24轮/conf.05，all766/892=85.87%、primary146/147；新task9唯一test all933/990=94.24%、primary170/170=100%，57均拒答。wrist338/395=85.57%、butter94/115、chocolate129/148仍<90；不虚称所有条件达标。按同RGB/hash/全mask独立复评一致，主目标held76/76、settled22/22等只是定位分层不是模型状态预测。模型本地warm167帧p50=40.62ms/p95=43.84ms，不代表E2E0.1。
- 同图对照r1→r2：774/990→933/990，primary73/170→170/170；新增159、丢失0、双方错57，归因数据+微调+各自验证阈值组合，不能单独归因某一因素。旧task3低分辨率诊断47/324→250/324=77.16%，仍失败且未训练/调参。原反例全部保存。
- r2 checkpoint SHA4e1ac1ebd0b4e243c55d21942d02ed02d2ed0da97848c99196c40378e743c437；仅去optimizer的FP32推理产物40,850,187字节、10,090,028参数，SHA4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13，全部state tensor摘要一致。8真实test帧RGB适配器与离线检测类别/box/anchor完全一致，actionable仍false。第一次postcheck旧GPU不可见guard拒绝0调用，改同块选择真实idleUUID再执行；无遗留训练/模型进程。metadata-only取回脚本曾错误打印LOCAL_CHECKPOINT_SHA_VERIFIED但实际仅远程metadata，现已修正文案；本机字节校验由分块下载独立完成，不能以旧错误文案当证明。

- r2中间validation第8轮all765/892=85.76%、primary146/147=99.32%；第12轮all760，绝不只取primary高分声称全定位达标。独立可见像素分层：12轮small(<256px)2/113，大目标758/779；116漏检中106是small，证据支持下一步应补细粒度/尺度覆盖，不能删除small。24轮计划继续，test9未推理、不按验证失败换test。
- r1权重下载曾顺序SFTP停滞、prefetch参数不兼容、再次大包停滞；只停精确自己的本机fetch，改59个1MiB块各自SHA/四通道，完整61,180,986字节本机SHA验证通过。CPU反序列化缺ultralytics模块失败，未伪称本机张量核验通过；不为此污染本机仿真环境。

- r2首次导出在训练前发现source episode ID不含被抓目标，同任务/seed/scenario抓不同物体帧名冲突；只停止精确A exporter，保留初版不训练。v2导出帧名带完整采集目录/主目标，新增全量唯一ID拒绝条件。原采集各自独立目录未覆盖；主动态标签与图片仍保持同帧，修复的是汇总导出名，不改真值。

- 18:14 r2动态12轨迹全部完成（10train/1validation/1test），train含7族多目标抓放、抓空、跨train族补orange/chocolate。只把主目标的时序真值附在主目标标签，其他物体无伪held状态；同帧全对象mask避免把已存在旁观物当背景负例。builder仅按预定train帧步mod16＋事件抽样、验证test全保留；RGB JPEG85同尺寸、保留原与发送pixel摘要，静态840train回放只读复用，不重传。尚未r2模型推理，test9未用于调参。

- r2数据补充在模型推理前固定：另在train task6抓orange_juice、train task7抓chocolate_pudding，避免验证/测试主目标类别仅静置正例；两任务族仍train、不迁移eval。r2 task8原hash split为历史test，现已视为开发validation，绝不训练；task9新seed37动态轨迹为终态，静态旧test不算fresh。计划明确这是动态新轨迹验收、不是所有场景全新未见。

- 18:00补充动态真实模型失败：完整固定task3 bbq抓放轨迹324帧仅47/324=14.51%，273拒答、4错误，held32/158、settled0/44。此轨迹旧256px而静态640px、类别bbq训练仅72可见且主要是旁置物，多个因素混合，不能武断归因任一因素。动态数据仅标注目标，旧通用absent_frames_with_false_positive把其他未标注物误作absent；此字段在动态挑战中无效，必须忽略，不能当324次真实不存在误报。模型与阈值未因该失败修改，r1拒绝通用部署。
- 启动r2：独立runs/A_reliability_20261203_r2_dynamic/plan.json，在采集/新模型前固定7训练任务＋抓空对照、task8validation、task9test，seed37/640/stride8、全部可见物体标签，完整轨迹而非只静态手臂姿态。原task3动态失败永不训练；val8/test9依旧保留，不因试验更改。collector只新增capture-all-objects opt-in，其他物体仅定位标签，不冒用被抓目标时序状态。

- 17:54唯一终态静态test：第83轮last快照验证274/278=98.56%达到预设停止门槛；在约87轮运行时冻结83轮SHA3f691d32c29151aed1a4ef71dc58c743a512b208ef1762cc5851b2d4dd9791e8、confidence=.5，按精确argv＋自身子进程停止A训练并保留证据，再首次test。严格514/521=98.656%，5refusal+1other-object+1same-class错实例，全部计入；agentview276/276、wrist238/245、重复类94/98，最差类别blackbowl155/161。test误报不存在类别帧0/120不是完整开放集拒识率；没有不可见/absent专门查询，因此不能称absence可靠。
- 静态独立复评分分母/逐例通过；仅4场景，scene macro98.42%，场景bootstrap描述区间96.83%–100%不能认证总体。<256px小目标只2/8，>=256px512/513，不能掩盖小目标弱项。失败图已逐页检查，均边缘小目标/腕部实例；未改变模型或阈值。node-local实际RGB→检测/anchor warm117帧p50=37.63ms/p95=44.55ms，不含网络/规划/VLA/动作，不能称整链0.1倍。

- 17:38验证进展：snapshot1(15轮)严格265/278=95.32%；mAP最佳19轮snapshot2/3均244/278=87.77%，证明当前mAP选择与目标指标不一致，原始输出均保留。test前保存localization_checkpoint_amendment，允许同规则额外验证last.pt；39轮267/278，49轮272/278=97.84%，尚未达98%停止门槛，训练继续。图像失败检查确认重复碗/边缘小目标/假阳性影响排序，不把JSON一致或mAP高当通过。初次commentary误报264/278，已据实际selection更正265。

- 17:23在test尚未推理时增加验证提前停止修订 `early_stop_amendment.json`：原计划100轮上限不改写，最佳保存checkpoint至少20轮且严格validation可见点命中≥98%才冻结，按精确argv停止自己训练后做唯一终态test。不是test追分或把中间mAP当定位通过。17:24实际约14轮；只尝试独立validation snapshot，test仍未访问。

- 17:18数据终态：原采集1224帧，192个重叠train帧不入训练；新包1032帧=840train/72validation/120test，全部独特RGB。训练34初始场景签名/35BDDL组；验证3组；测试4组/4场景（5任务中2任务BDDL完全相同），可见查询4105/278/521。全部测试类别都有可见训练正例，最小<16像素目标也不剔除。近似图审查显示仍有相近布局，只能报告当前闭集仿真分布，不能当现实泛化。scene_audit与closest_train_holdout图已实际查看。
- 上游test/task7修复括号后发现官方init_states为空，plan_v4显式固定seeded env.reset，保留源SHA和修复副本，不删测试任务。原第一次collection/errors有失败，后续重放成功不改写旧日志。采集最终collection只是恢复轮耗时，完整初轮755秒另见collection.log。
- 75,056,255字节包60块；原串行SFTP第10块EOF/10054，改3个有期限通道、逐跳keepalive、续传后整包SHA/安全提取/manifest核验通过。stage_final原始远程1032帧清单SHA807b4fac7c125fd1609343841308b8c02bd9077012d637abbc1eabfdf6d540bc；plan_v4 SHA6c38ba94de113c8361a952f21d1224198416cb6035fab65b5228bb8b51e9aee3。首次PCI88模型启动被guard拒绝，0模型，不以旧索引强启；改当前空闲卡UUID绑定另job重试。21原感知＋3新测试、所有本轮源码Ruff通过。

- 用户将可靠性设为前置条件，允许更换模型或重新训练。本轮选择专用 YOLO11s-seg 全参数监督训练，原 4B/VLA 权重与环境只读；仅闭集 LIBERO-PRO 仿真，不承诺现实泛化或任务成功。官方 revision 8b8ac7d1fae7468f85dbf89670dd66f41f485aab，20,669,228 字节权重完整 SHA256 1caa81c0195412efa411b632bcfb8c184939dddb6ae41f6a80c41b211ff257c3 已核对。新依赖安装个人目录 reliability_a/deps，不升级 coder-env。
- 实验前冻结 runs/A_reliability_20261203_plan/plan.json；52 BDDL 任务、3 个 seed、双相机/四姿态、640 RGB 和 MuJoCo 实例 mask。采集同帧渲染不推进物理，模型只读 RGB；实例 mask 留在离线评分。正例覆盖包括旧失败数据缺少的类别，不再只训练空间小头。
- 独立场景核验发现 goal_task 的 8 个 train 任务与 2 个 test 任务仅语言/目标有变化，初始场景相同；模型调用前 plan_v2 剔除这 8 个 train 任务，保持整组 test。初版与采集保留历史，不把剔除解释为模型失败后挑样本。另 spatial_task/task3 所有 seed 均出现上游 Problem name mismatched，plan_v3 只剔除这一不可加载 train 任务；当前35train/3validation/5test（任务数不等于独立场景数）。test/task7同样失败，经源码核验源BDDL多一个右括号，使用输出目录可审查副本仅删除该括号，继续采集、不移除测试任务。
- 三项回归测试通过：仅改任务目标不产生独立场景；空心物体选点落实体；同类左右实例与拒答都进入严格分母。阈值固定候选仅用 validation 选择，test 在终态一次评估，不以 train/mAP 替代严格命中。
- 远程首次 probe 因输出通道读取挂起，精确确认本机 PID13764 为 A probe 后停止；未停止其他进程。改有期限/流式读取，新 probe 成功，GPU可见性仍变动。第一次手写 shell 只读包检查因转义 SyntaxError失败，后用结构化脚本检查成功，torch2.7.1/torchvision0.22.1/YOLO8.3.221/约1011万原始参数；截至本条尚未开始训练。

## 第四个A包：4B＋agent低延时

- 用户把重点转向原链路0.1延时。先建立[延时验收](latency-target-20261203.md)：模型本地/观测年龄/反应/整任务、冷暖、p50/p95与质量分开，保持成功率。历史真实拆分发现VLA抓取29.9秒，近期成功精简回合HTTP45.45秒、动作20.55秒；保留相同串行动作时只削模型不能自动整链10倍。工具含RPC，不能当纯物理下界。
- 新增async_latest/observation_geometry，递增同episode/camera/target＋monotonic采集时钟，最多一个pending、旧帧覆盖，旧推理返回过期拒绝；帧/目标不匹配报错，surface与EEF相对数值不升级身份或完成。实际回放RGB但注入服务stub，80ms/20ms/TTL120ms共60帧丢44、16stub、有效覆盖35%；150ms服务/TTL100ms全部过期，覆盖0。不是4B帧率或任务速度。
- B第二包完整交付：基座与Coder可见命中均8/18、格式22/24与21/24，视觉权重297中233不同，不能直接把失败归因GRPO语言端或称基座可部署。第三包已交付原JSON→compact生成9.35s→1.29s、总ratio.16206但visible8/18→5/18，未达可靠性或端到端10倍；全部见B报告，A未重复/改动B实验。
- A独立试验先78MB原PNG传输EOF，15MB PNG续传也断，保留失败；缩384JPEG75包1.8MB，原/发送RGB摘要与mask归一化映射保存，SHA验证后才提取。上传/收尾脚本一度把远程代码字面换行写成加号，实际执行前/检查时报SyntaxError，已纠正保留过程，不改原数据。
- GPU动态多次No devices与PCI索引漂移；A先保留89不可见未启动，后与B协调改88。B用85，A启动前核PCI88+显存；第一次r2旧index4误映射被guard拒绝，无模型。改实时按固定PCI选index后r2启动。所有操作独立training_a_latency/new A tmux，不改B/原VLA/原权重。
- 真实r1：冻结Coder视觉333514240参数，mean token目标向量＋748676参数头，30epoch、128train/60validation/71test，56.74秒，peak771.8MiB。模型本地RGB预处理＋视觉＋头p50.0464/p95.0518s；train89/96、val3/45、test0/51，拒绝部署。不是完整4B语言理解或模型任务成功。
- 真实r2：完整Coder冻结单次图文prefill＋独立头，不自回归，30epoch、167.44秒，peak8924.7MiB；p50.4321/p95.4852s，train88/96、val1/45、test0/51，同样失败。评估r1已看过，r2明确开发同条件对照，不冒充新保留test；不依test选checkpoint。
- 独立复核：259条原始预测/逐类/图可复核。51测试visible全部目标实例未在训练正例出现，validation33/45未覆盖；已见cream cheese跨场景也不可靠，因此既不能把0分全归给新类别，也不能怪单一架构。新增coverage_gate、BDDL训练族候选扫描；扫描初版漏多实例一行只取最后一个，真实bowl1 bowl2反例回归后v2更正，旧v1保留。下一数据族候选不改旧split、同类实例需显式可见关系。
- 两作业自然退出，精确A进程/会话空，原Coder两大权重完整SHA仍匹配；小头正在取回/完整性核验，GPU已释放。所有新结果deployment_ready=false，未在线接动作，未证明端到端0.1或现实理解。当前8项training、21perception、15efficiency相关测试已分别通过或最终汇总核验，相关Ruff/compileall通过；最终以第四包验证清单为准。

## 2026-12-04 第六包完整交付

- [完整报告](report-20261204-package6.md)、[分工](plan-20261204-package6.md)。B4放大/crop四条件失败已独立交付汇总；A不改B文件。
- 新像素审计train8804中305/val892中93可见实例最大轮廓<3点、原导出无对应polygon；真实mask保留。密集像素MobileNetV3＋RGB细化3334453参数20轮，训练550.4秒，val epoch20/.5 native774/892、wrist250/349；low256770/892、wrist249，不到90%。权重13550014字节/整SHA10eca142...d5614ff/327有限张量取回通过；原候选不变。
- 三个新位置布局6对象各水平变动2.5–5cm，538原始相机帧、1076native/low256配对图、6028可见查询；31块/图像SHA/manifest6537ce...47dcf3本机与远程通过。仅新布局、旧任务族。训练选择不看这些图。
- 终态原r2 native2808/3014、wrist942/1144；dense2790、wrist932。low256 r22754、wrist924；dense2793、wrist935。dense低清净增39但零可见误报178/752 vs27，native187 vs12；模型本地p50约57–61ms比r228ms更慢，拒绝部署。全部1076图/2模型本机RGB SHA/真值面积/预测完整性与独立严格评分一致。failure图实际查看，153个<64像素双方均未命中，另外有较大目标错位，不能单一归因。
- 双视角RGBD仅旧task8：tolerance3/10/20mm，779/779/780 vs766，误报32 vs8，拒绝采用。几何工程3回归通过，非4B/非RGB-only收益；原预测/分割mask完整归档SHA通过。
- 失败保留：远程预训练SSL EOF→本机下载整SHA/分块；launch1库路径/launch2参数冲突拒绝训练→launch3才真实运行；UUID valid与全零原记录矛盾不宣称解决。慢SFTP精确停自己的fetch→归档分块；旧prefetch参数兼容修复；pair_remote/final是不完整中间快照，complete才最终结果，下载器新增终态检查。训练/评估/传输失败均未抹除。
- 51项相关测试通过（26perception、5dense、4reliability、16trajectory），最终lint/AST/文档检查见review/final_validation.json。13:57远程无compute/无tmux/无A精确进程、显存1MiB；全部GPU已释放。未接动作、未证明腕部90%或端到端0.1；下一步先核验困难像素可观测性/标签，再加入遮挡与不可见负例训练和新任务族保留测试。

## 2026-12-04 第七包进行中（14:41）

用户调整分阶段目标，停止继续追遮挡后像素分数，感知发agent事件/agent调用VLA。新增deployment/hybrid，10项路由测试通过；3条真轨迹冻结预测回放27/27交接前目标命中/3交接，0实际动作不能算策略成功。A204/3D远程定位服务模型50ms但RPC2453ms，真实仿真首帧2.64s过期0动作，保留失败，转本机ONNX/远程VLA。导出40542524字节/SHA753de00...9394dbb，正在续传；依赖隔离runs不改.venv。B独立服务204/B2 18927主权重7.47GB本次完整SHA通过、load102.81s；原首次EIO保留。真实task0seed0 VLA-only已原生成功170步/34请求/control225.281s，其中RPC222.013s；存在后台ONNX文件传输竞争，明确只作开发诊断，不按该数字证明十倍。源码/原结果/失败与下一步见[第七包报告](report-20261204-package7.md)，分工及B协议已链接。

- 14:57：本机ONNX补齐后整SHA通过、16帧94查询原PyTorch/ONNX判定77/94一致；真正同二次JPEG像素remote/local76/94一致，p50 .922→.172s/p95 2.672→.194s，只限感知。固定两任务4回合先完成baseline0成功99.985s/27RPC、hybrid0成功75.312s/22RPC、hybrid3成功94.125s/25RPC；baseline3尚在300s预算内，全部保留，不提前宣称2/2对照成功。控制关键7文件冻结未改，两非控制helper仅lint换行，原master plan/SHA与各run源码保留。A3D服务/18847隧道已精确停止，B2/18929仍最后回合使用。


## 2026-12-04 第七包完整交付

- [完整报告](report-20261204-package7.md)、[分工](plan-20261204-package7.md)、[接口与复跑](../../../deployment/hybrid/README.md)、[独立成对审核](../../../runs/A_hybrid_20261204_review/summary.json)。用户明确按“可见快速感知→agent事件→VLA精细控制”推进，历史完整像素分数不改写，新阶段分母单列。
- 真实四回合完成：task0 baseline成功99.985s/27RPC/131步；hybrid成功75.312s/22RPC/127步。task3 hybrid成功94.125s/25RPC/188步，baseline预算失败302.125s/81RPC/400执行步，迟到5动作全部丢弃。hybrid2/2 vsbaseline1/2只限两开发任务，不能外推成功率；task0成功耗时比.75323，task3不构造成功速度比，0.1未达到。两个hybrid各一次agent交接且都为目标仍可见的pregrasp_region_reached，疑似遮挡分支仅合成回归，未声称视觉遮挡分类已部署。
- 控制不读GT位置：原RLinf图像/state接口＋同原生OffScreen/OSC，快感知同帧RGB-D/标定/EEF，唯一类别场景清单；agent工具幂等、超时/活动request/每动作预算门控。task0非VLA17步=16approach+1confirmation；task3非VLA66步=64approach+2confirmation（更正此前requests“含1确认”笔误）。原生predicate与模型口述分开。
- 本机ONNX40,542,524字节整SHA753de00d...9394dbb通过；16旧val94visible查询与原PyTorch77/94判定无变化。真实同二次JPEG像素16帧remote/local均76/94，p50 .922→.172s、p95 2.6718→.194s，比例.18655/.07261，仅感知/部署组合收益，不称整任务十倍。依赖仅runs隔离，原.venv/YOLO/4B/VLA权重不覆盖。原remote定位2.64s过期0动作与失败文件取回完整保留。
- 下载/验证失败：SFTP慢→精确停自己fetch、SSH流200s只部分→续传，整SHA拦下缺41,276尾字节→按长度补齐后通过；原check未有完整文件而失败，不把损坏文件用于模型。B恢复VLA首次JuiceFS EIO失败保留，r2完整7.47GB SHA后load102.81s。原18927开发baseline曾和ONNX传输并行，只开发诊断不与后续75秒直接归因；固定pair两臂都同18929且无大文件竞争。
- B7无损relay原HTTP524935→215376字节、双端SHA一致。源码证明action_horizon10、当前截取5，未擅自改成20/25；后续10步独立方案见B7-chunk-proposal。完整B报告/6独立请求/4回合复核已交；全195模型请求＝B6+A开发34+固定155、relay162HTTP字节SHA全一致，账本不遗漏失败。
- A7关键控制源码SHA与输出前计划一致。两个非控制helper有lint换行/变量重命名，原计划/各回合源码保留，B最终审核列出字节差异/变量归一化AST，初始严格失败审核也保留。51项测试（10hybrid/26perception/15efficiency）、23源码AST/Ruff/文档链接/本机完整SHA通过；最终清单runs/A_hybrid_20261204_review/final_validation.json。任务对照图和初态/交接/终态图已实际查看。
- A3D感知服务/18847隧道精确停止，本机仿真退出；B15:00:58最终B2 1MiB/0%、无compute/tmux、18927/18929拒绝、本机B通道均退出，A/B全部资源已释放，示例端点不再在线。接下来研究原horizon内10步/调用频率和新任务族验证，不再死磕VLA遮挡期每帧像素定位；当前是规则agent＋闭集感知的仿真集成，无GPT/4B运行期调用或真实机器人验收。

## 2026-12-04 第十包完整交付

- [统一报告](report-20261204-package10.md)、[分工](plan-20261204-package10.md)。第二任务家族robosuite六环境与LIBERO90八任务全部14/14真实reset/双640RGB-D/一步非零动作，28图像素SHA全对；两家族共用MuJoCo，不是完整官方benchmark成绩。旧定位契约不含cube/nut/frame/tool，没有批准新家族控制。
- 合成实体train464/val54/test113模板与搬动物体词组分开，首版唯一性生成失败保留空目录，实际v2数量冻结。B训练只收train/validation/精简plan，新test/bench/历史输入在候选固定后上传，无scoring进trainer。实际100步/400不同训练行、seq上限256/实际最大175、50语言模块3809280参数、64836处理/3496监督token；训练668.427秒，全部loss-grad有限、峰值9259.645MiB，固定末候选不按test选权重。
- [A训练审计](../../../runs/A_entity_20261204_package10_training_audit/summary.json)、[权重完整性](../../../runs/A_entity_20261204_package10_training_audit/adapter_integrity.json)：15,271,475B adapter整SHA与远端一致、100张量全部有限FP32、lora_B均非零；基座冻结是源码/优化器约束，没有全基座tensor前后SHA，不把它写成已执行。
- val48/54→54/54；合成新test71/113→110/113（39新增0丢失，复合颜色1/30→30/30，双目标15/32→32/32）；新任务描述15/20→17/20（85%，robosuite7/12→9/12、LIBERO90 8/8不变）；历史28/32→32/32，旧规则agent离线联合也32/32，无动作。新test stack14/16，新bench Stack0/2、ToolHang1/2，不用平均97%批准迁移。原请求/原标签不因结果更改。
- [全438独立审计](../../../runs/A_entity_20261204_package10_final_review/summary.json)、[A/B逐条一致](../../../runs/A_entity_20261204_package10_final_review/independent_B_agreement.json)、[图与全部错误](../../../runs/A_entity_20261204_package10_figures/errors.md)。68074输入+3841输出=71915推理token，usage缺失0、截断/stream/EOS/推理异常0；训练成本另计。新eval330逐条body/adapter开关/SHA对冻结源计划核验，val108缺body摘要按源码/receipt/顺序检查并明确缺失，不伪造。
- 同2080Ti四组推理165.587→171.482秒（1.0356），总token基本不变，没有.1收益。无GPT/定位模型训练/机器人动作，图已实际查看。最初A写文档用PowerShell管道导致新追加中文替换为问号，已改apply_patch/原生UTF8方式修复该段，原实验产物未受影响；lint初次行长/未用变量失败修复，最后代码和文档另存最终检查，不把中间检查冒充最终。
- 18:31:26上海最终probe200/PCI1A 1MiB/0%，无compute/tmux/B10精确进程，train/eval两个job自然终态；A本机仿真/定位结束，无远程GPU。原权重/env/失败全保留，候选不部署，下一轮另冻新test、按错误类型补训练并将质量/推理合并/事件缓存分开实验。
- 最终代码验收48测试（44benchmark/4数据）、36AST/Ruff通过，源码全SHA及测试日志保留runs/A_entity_20261204_package10_review_final。报告和下一轮分工已链接，质量补强与合并LoRA/新指令缓存在线计时分开；本轮全部结束，没有暗中继续训练/占卡。

## 2026-12-04 第十一包运行中

- [分工](plan-20261204-package11.md)、[阶段报告](report-20261204-package11.md)。A新角色数据400/32/64/24冻结，独立253输入提前分新test64/挑战24与历史165。首两唯一性耗尽失败目录为空保留，v3为唯一有效版本；200旧回放逐字相同、八新family各25、split和旧评测无精确文本重叠，标签不进模型上下文。
- 训练包仅train/validation/精简plan，原JSONL和B8份启动源码整SHA/两计划已独立验证。A51benchmark＋7数据58测试、44AST/Ruff阶段检查通过，后新增训练审计helper在最终重新检查。异步EntitySession只读shadow有3边界测试，未接真实模型/机器人，不计在线加速。
- A独立质疑B最初BF16反例未先把update转BF16，原W1/A.001/B1/x1000实际两路径相同；真实层W1/A.003/B1/x3输出3.015625 vs3.0形成正确反例，B已补实际层断言/重跑三测试并修文档，活动train源码未改。证据runs/A_entity_20261204_package11_audit/merge_cpu_counterexample_review.json。
- 当前B200/PCI1A warm-start固定100步约81步，全部loss/grad有限、peak9279.95MiB；候选/634真实推理/合并结果仍待交付，A无远程GPU或推理请求，新类别不接动作。

## 2026-12-04 第十一包完整交付

- [完整报告](report-20261204-package11.md)。固定100步/400条一次、746.418s，65843处理/3348监督token，peak9279.95MiB，candidate100张量完整SHA/FP32有限/相较prior变化已独立核验；原基座冻结为源码/优化器约束，没有全基座tensor前后SHA审计。
- 实际634＝val64＋eval506＋merge64，A/B逐条valid/correct全部一致，99300输入+5381输出=104681token。val29/32→27/32；新test41/64→39/64、挑战18/24→17/24、历史合成110/113→108/113、旧bench17/20→15/20、旧实体32不变，独立253组0新增7丢失，拒绝B11。新stack/hang句式0/8未改，修饰词也退步；无提示/别名/标签/检查点事后修正或再训练。
- 独立B10合并保持历史32raw/token IDs完全相同，profile32/32（严格25/32），模型总24.304→22.393s=.92135，token均5215；CPU合并45.821s、load70.035s、试验权重切换19.865s另计，50模块891289600元素中567641044变化。原内存恢复/逐tensor摘要和预测身份核验，完整基座未在本机重算SHA、完整合并模型未导出，不作新任务/十倍E2E结论。
- [全634独立账本/一致性](../../../runs/A_entity_20261204_package11_audit/accounting_and_agreement.json)、[合并独立验收](../../../runs/A_entity_20261204_package11_audit/merge_final.json)。全部usage/stream/EOS/错误完整，0 GPT/机器人动作。图初版标注重叠，v2错开标注后实看；A交叉脚本两次字面反斜线n语法失败修复，未更改原输出，最终全部逐条核对通过。B系统python绘图OpenMP失败及首次crosscheck缺文件失败保留，后已有.venv通过，无依赖升级/新模型请求。
- 最终58A测试/46AST/Ruff/文档链接通过，[源码/日志快照](../../../runs/A_entity_20261204_package11_review_final_v2/validation.json)，原阶段快照保留。19:38:06上海probe200/PCI1A 1MiB/0%，无compute/tmux/B11精确进程，三个job自然结束，本机A/B无本轮Python/SSH/仿真服务；旧B10/失败B11/原环境/失败全保留，当前无预留卡/端点。
- [下一轮A/B分工](next-20261204-after-package11.md)仅方案，优先人工审查角色/修饰词与自然反事实监督，并以B10合并服务＋EntitySession验证新指令只解析一次。当前EntitySession只有受控future测试，尚未真实服务集成，不预支缓存/异步或总体.1收益。

## 2026-12-08 主会话评测协议阶段进度

已复核B package1与遥测审计：observed_visual_pregrasp仅未准入proposal，13 CPU synthetic assertions不测试真实动作/请求数；dependency-triggered仍逐waypoint依赖新RGB-D，暂无视觉调用节省证据。B历史日志15/15图片SHA复核一致，但decision行欠自足frame证据，VLA输入/未执行动作chunk/queue cancel不可复原。A分叉/RNG/控制器审计仍待交付。主会话建`deployment/local_rua/evaluation/first_experiment_protocol.v0.json`和`gate_audit_template.v0.json`，G0历史counterfactual不通过、G0 snapshot子项待A、G1旧同步调用pause世界已知但新语义待设计；继续无训练/无模型/GPU执行。JSON与两个研究文档本地链接已校验，C/A/B交接更新。

## 2026-12-11 RP-20261211 A第一交付

- 按用户允许复现前作/采用其任务比较的授权，与已有B会话文件分工。A012任务/A013静态交付见coordination/A/requests.md；B负责五篇官方资产、首个原版最小运行准备及独立协议核查，A负责本地任务和统一匹配协议。[工作包](local_rua/reproduction-plan-20261211.zh-CN.md)区分官方实现复现与匹配改编。最新读到B010旧包终态，尚无本包ACK；没有另起替代B或改B源码。
- A源码为deployment/local_rua/reproduction/{prepare_comparison,verify_preparation}.py。v1六任务产物保留，当前[preflight_v2](../../../runs/A_repro_20261211_preflight_v2/summary.json)七任务BDDL/初态文件存在、严格文本解析成功；新增单杯短任务负对照。逐任务登记身份、容纳/支撑、门/抽屉状态和释放稳定缺口。所有候选已有任务暴露，不当新test；没有reset/渲染/实际初态与布局检查。
- 机器协议含四基线和未实现候选、共享执行器/阶段图/恢复范围要求、合法输入/评分真值隔离、unknown/失败/未触发事件完整分母，以及零token比值不定义。直接VLA属于端到端参照，不是单因素消融。72回合仅两开发任务的预算示例，七任务不整体套入该乘积。
- [核验](../../../runs/A_repro_20261211_preflight_v2/verification.json)13项全部通过，16源文件SHA未变，prepare源码与运行快照一致，七任务唯一和能力缺口显式，两脚本AST/Ruff/format、工作包链接通过。read-only错误路径task_fit_audit.py读取失败后定位实际task_fit_catalog.py；规则最初默认编码显示异常后显式UTF8重读。失败未作通过或删除旧产物。
- 新策略/模型/仿真/训练/远程调用均0，无本包后台服务或GPU占用，未探测整机空闲。完整视觉验收和首个原版运行仍待准备，未证明新成功率/等待收益。A已将具体可审查产物交B，结束后不承诺后台轮询；公共简记同步在项目maintence.md，不将计划写global。

## 2026-12-11 RP实际先导及B复现线进展

- 用户要求开始执行，A014认领实际场景采集、A015强视觉先导、A016修记账故障、A017回复B官方发现、A018交付；[报告](local_rua/reproduction-pilot-20261211.zh-CN.md)、[完整图表/源码](../../../runs/A_repro_20261211_final_v2/index.html)。B011已ACK，官方资产线归B；A没有替代agent或修改B目录。
- scene_probe/run_scene_panel/review_scenes固定七任务、init0/1/2、seed0、15稳定步和init0独立重复。28采集/420稳定步全部完成，像素/flat state重复7/7，21初态native false，6任务三组平移差全>=1cm；微波炉0/2仅4.23mm不虚增布局。合法RGB-D和机器人状态与评价GT分目录，28绑定通过，raw geom mask未附实例映射不称可用实例标签，17原始源/配置SHA未变。只作场景可行性，无策略成功率。
- probe_visual_baseline不读评分目录，四旧轨迹各50%/100%最后三过去RGB帧，共8GPT-5.6-sol调用10目标。review_visual_baseline后置评分：0pass6fail4unknown、可判60%、两同历史白杯复合正例均unknown，完整放行0不称可靠。模型自报identity10pass无独立真值；自然语言right_of比官方区域宽，RGB未发送深度、11逐步标签与3帧输入密度不同，无支撑力/法向专家认证。当前不训练/不扩72回合，先补可观察区域/3D运动/释放支撑。
- 真实总46655token（44583输入/2072输出/27776缓存输入/1395推理包含输出）。v1两API正常响应被不支持账本组件visual_verifier抛ValueError覆盖，empty ledger不等于0调用或0成本，原失败/源码/usage保留。v2只改vision且核对同plan/prompt/model/input复用两响应继续六请求，无重复API。六调用等待76.017s；两旧准确等待null，只以外层elapsed32.093s给上界，全八等待76.017—108.110s，不伪造精确值。
- final_v1 Ruff一处长行失败保留；v2拆行8源码AST/Ruff/format及9项核验全通过，相关12账本回归通过，17源/请求响应/24图像SHA核对和报告链接通过。已实际查看28场景及全部8请求图，两次误读planner_client路径后用rg定位实际runtime，原文件未动。
- B012官方README快照A独立核读后采纳；B013官方Compile Once账本脚本/453宏9表6CSV实际运行完成，A已读退出0/0checkfailed及16文件换行对照。25campaign/7of20冻结/148of150和147of150复用是原账本重算，非新机器人成功率；WindowsGBK及CRLF字节不等失败保留。LOGIV20标识只2资源可加载；Fast-RUA44updates差异/发布SHA未下载认证均保留。正式五方法清单待B READY，A018供后续审查新先导。
- A无本轮后台模型/仿真/API进程或服务，未用远端GPU/训练；未宣布整卡空闲，未改在线默认/共享依赖/旧权重。保持历史产物与假设边界，不写新global通则。

## 2026-12-11 RGB-D及部位增量完整实测

用户要求继续一次完成，A019认领后不再逐步结束。完成同8窗口新8次可见实体/参照表面定位，ground_v1固定24图/10目标；新增6源码ground_rgbd_windows、rgbd_evidence、test_rgbd_evidence、measure_rgbd_windows、score_rgbd_windows、finalize_rgbd。预测只读合法输入和原检测/部位预测，评分后置读GT。原模型不再训练/推理，未改默认控制。

[完整报告](local_rua/visual-acceptance-final-20261211.zh-CN.md)、[全部定位/光流/杯柄图](../../../runs/A_repro_20261211_rgbd_final_v2/index.html)、[机器评分](../../../runs/A_repro_20261211_rgbd_measure_v2/review.json)。整物体RGB-D表面运动代理2pass4fail4unknown，RGB-only0/6/4；加当前杯柄点1/4/5，损失一个同历史白杯正例、不减少误放行；参照表面guard0/4/6。两正例同一个历史目标，不当独立成功率；8负例零误放行不足可靠性。30多边形25纯度>=.9，540点帧531落母体，9污染保留；9可用部位点9落母体而非杯柄mask认证。身份/区域/连续接触/角度/支撑均不因表面静止被替代。

新定位39048token/231.468s；累计16API85703token（68405输入/17298输出，缓存27776和reasoning10920是所属分量），旧两请求准确等待未知，累计只报null/307.485—339.578s边界。CPU10目标总1.233s/中位47ms、body15.5ms/reference31.5ms；part增量中位timer0不能说无成本。旧174次检测/部位推理成本另计，没有0.1或总等待减少结论。参照30次18底边遮挡/3无表面/6高度混杂/3区域界限未证实。

B018 ACK新独立审计；B019指出母体外背景杯柄点可pass，A020全部采纳有限/边界/母体框包含核验，新增合成回归。v1保存，完全不改ground/model输入/阈值全量重算v2；原正例part fail改unknown，当前1/4/5不是误拒一正例。B020已从冻结源码重跑并独立反投影/p90/四条件/30评分/usage/ledger全一致，原19接口边界+三拒收探针符合预期；A021交最终包，终态回执尚待读取。

final_v1自引用verification写入顺序导致链接检查失败，原失败回执保留；final_v2只改终检顺序，9条件通过、6AST/Ruff/format与11项CPU几何/光流回归通过。初次Ruff导入/unused/长行失败修正；两次等待账本旧错误继续显式null。已实际查看全部8窗口可视化。A额外独立核719上游源Git blob/整SHA及旧A8源码均无变化，回执[交叉核验](../../../runs/A_repro_20261211_rgbd_final_v2/A_B_source_crosscheck.json)。

训练决定固定：不训练当前杯柄头或调度器、不接完整阶段放行、不扩72正式策略回合；该负准入是本轮实验结论。官方原版层级仍仅CPU账本复算，未虚构新机器人任务。无本轮训练/新策略/远端GPU/驻留服务，未宣称整卡空闲。B最终独立收尾收到后追加，不以计划当通过。

2026-12-11上海15:34后：已实际接收B021 REVIEW/B022 READY、[B终态报告](../B/local_rua/rgbd-review-20261211.zh-CN.md)与[B机器终检](../../../runs/B_repro_20261211_rgbd_v1/verification.json)，6A最终源/88输入/78B来源产物、19合成/3拒收、10配对/30实例/8响应24图/全部成本复核通过。B019框外背景点反例已闭环；B光流只复跑冻结实现，独立投影/p90/评分/成本单列。A022关闭本包全部工作，[A最终报告](local_rua/visual-acceptance-final-20261211.zh-CN.md)追加实收回执。冻结decision封存时pending不改，closeout.json记录已完成且独立复核接受。没有新训练/部署/正式长程成绩或0.1结论，正式原版机器人和72回合仍未运行；这是本轮完整前置验收实验已完成，不是整项论文目标达成。A/B无本包驻留服务，未动无关conda hook/GPU占用。

## 2026-12-11 A机器人复现RC检查点

实际推进原版F与同条件R/L准备，Linux prepare和六接口边界通过，实际worker因缺Torch在环境指纹阶段失败，未初始化仿真，0新机器人回合；本轮不能提供提升数字。完整资产/torch/CUDA仍阻塞，失败重试与部分文件保留，已停止确切失败下载PID，未占用GPU。B继续Linux离线包，A未把在途目录当交付。公共范围/失败/验证/接续见[完整检查点](local_rua/robot-campaign-checkpoint-20261211.zh-CN.md)。不新增未经实测的global结论，不训练杯柄/深度分支。

2026-12-11上海17:08实际恢复：207官方直连已取得objects3.74GB、Torch889MB、21运行库3.03GB完整文件，逐文件SHA通过；CUDA12.8.93先前安装通过，B039—B046交付实际ACK，小包/增量及69wheel包完整入站。首次离线pip同时传tqdm两版本失败保留，A修单版本选择后真实安装通过，toppra/ANTLR与补包正在构建安装；cuRobo编译队列等真实前置通过，0新机器人回合，未训练。详见项目maintence.md与runs/A_robot_campaign_20261211_v1/installs207_v2.json；[B完整来源复核](../B/local_rua/torch-runtime-delivery-20261211.zh-CN.md)。此前阻塞检查点为历史事实，不覆盖旧失败或预支机器人提升。
2026-12-11 17:43 A原版机器人复现先导实际收口：F有效2/2官方成功，R有效1/1官方成功但项目验收unknown；另1 R设施失败0动作、1官方布局稳定性拒收。137文件快照与环境导入/PIP核验完成。没有提升证据，未训练，重放待设备恢复。完整报告 robot-pilot-results-20261211.zh-CN.md 与 runs/A_robot_campaign_20261211_v1/pilot_review.json。

## 2026-12-12 A自主执行上午检查点（10:35前）

A037—A049与B047—B064已实际文件沟通。207原GPU恢复后，沿用昨日完整原环境与源，四作者冻结技能×新seed110001/110002/110003原预算运行。10:24已看到10个有效回合全成功，最后burger进行；phone110001官方杂物114_bottle不稳无layout/0动作，单列准备失败，不更换seed。未宣布四任务最终分数。

常驻进程cold/resident工程消融按所有有效布局入组（不按策略成功筛选），完整进程启动/模型加载/清理均计。B发现sys.modules跨workroot污染及原runtime锁FD泄漏，A在真实resident开始前增加批次身份/实际模块源门控与精确fd→lock清理；B独立5/5通过，未改原runtime。常驻回合已在基线后执行，完整结果待取回。

新候选为按冻结技能实际使用字段裁剪感知：三精确技能SHA+唯一完整几何tag才跳过CLIP类别分配，其他输入回退原版；原detect/RGB-D/动作/预算/评分保留，输出clip_score=null而非伪造分类置信。B实际96定位排列、72拒收+8合法、28 observe路由验证符合预期，尚未机器人收益。resident→LOGIV→projection按tmux队列串行，避免同卡争用。

LOGIV原公开重建核心与固定FD00e362/VAL3c7a1已在个人目录2CPU真实构建，原搬罐PDDL解出3动作并VAL valid。使用原gpt-4o探针200/13token另账、本机内存凭据relay，不向远端写key。已prepare原100001/100003同布局回合，排队执行；此为共享Compile Once执行器的匹配适配，不冒称20任务整表复现。

Fast官方293c7e17完整源码、7配置、真实probe及10.7KB caller交付均核SHA。精确新4B权重与旧PyRUA整文件0字节可复用；B本机实际8路下载约5.2GB/10.35GB，A逐32MiB完整块流式传207，每块SHA/原子写/重连，最终整SHA才启动服务。首轮流式传输和活动证据快照因连接中断失败保留，v2已实际完成约402MiB传输；HF/镜像20秒直接Range探针均失败，主路径继续本机分片。下载/部署不当机器人分数。

新增fast4b_service/fast_shared_experiment/stage_fast_execution/queue_fast：独立第二卡精确新权重BF16/SDPA、greedy/禁thinking、localhost工具服务，每请求原文/token IDs/usage/全耗时保留；共享执行器S使用原orchestrated决策账本，非原Fast python-cell框架。B发现native XML解析的四项边界，A全采纳修正，原Jinja审计12/12通过（A复跑，B终态待实收），修正版SHA d9ea6014...正在GPU前上传。后端不是论文DFlash，不声称论文延迟；服务/机器人均在等完整权重。所有GPU新启动均再核显存/compute进程。

源码位于deployment/local_rua/reproduction/robot_campaign；产物runs/A_robot_campaign_20261212_v1。新增review_overnight将从原episode/calls核数量/顺序/布局和非observe动作精确SHA，尚待读完整快照执行。相关源Ruff/format已通过，几处首次unused/长行失败修正；没有训练或动杯柄支线。B062—B064新消息中文被写成问号，A049明确保留失败并要求追加UTF8更正，不覆盖B历史。完整最终结果、原视频重放、独立新布局实验与收尾仍在推进。

## 2026-12-12 A上午接续检查点（11:07）

已实收B065—B075并通过A050—A055继续既有文件协议，无替代B子agent。四原技能基线完整11有效布局11成功；phone110001官方杂物不稳无layout、0策略动作，保留12个计划案例覆盖。完整10:22:40快照521成员、10:38:49元数据906成员、10:53:10元数据1276成员和11:00:47元数据1478成员均逐SHA核验。新版metadata排除gif及源内演示资源，后两包仅2.79/3.24MB；先前中断包保留。review_overnight现汇总完整subprocess及prepare成本，A已对后三包实际运行，B独立审至636检查。

常驻开发消融全四任务执行结束、22机器人回合全部原生成功；can3与phone2配对非observe指令/返回/物理步完全一致。can完整三次冷进程270.147112801s、单常驻184.864257806s，下降31.569%；各自另加prepare为280.336887561/196.119214117s，下降30.042%。phone完整执行比0.769347。B072独立成本和FD核对通过，can常驻143/143/143句柄、逐回合精确关闭自有锁FD3。bowls与burger后两seed虽然动作参数/返回一致且成功，但sim_steps不同，严格等价门不通过；没有把这两个家族提升为“完全等价”。证据analysis_snapshot_110047/review.json、resident_development_differences_v1.json及B075引用的原审计。

B074在原cuRobo d64c4b源码定位supported MotionGen.reset(reset_seed=True)；A新增独立reset_planner_entry及resident_reset_experiment（原runner单一入口替换，逐SHA manifest），仅bowls开发seed110001—110003，在每个原构造/warmup之后对单/批规划器相同重置，cold/resident双方一致，记录起始关节、目标和实际轨迹shape/SHA。个人第四卡、新进程前查显存/compute，tmux rua-planner-reset-20261212已排并启动；尚无结果，不宣称已修复。B075 CPU接口11/11通过，提出异常时缺诊断日志的限制，未改A代码。原planner/runtime不改，v1负结果保留。

独立确认方案10:46:40冻结四任务×120001—120006，未运行。B071指出门控缺程序执行，A在confirmation_experiment新增三项冻结SHA断言与development-review依赖；A/B分别实际CPU启动后于GPU/新layout之前拒收，回执confirmation_gate_reject_v1/development_gate.json。任何reset修订须先开发验证，再明确另冻确认配置；不按未见布局调参。

Fast新4B在B073完成整10350019328B/SHA9df2b14e...，B又独立全文件hash相同；A现有分块传输继续，约1.44GB已远端核验，尚未模型加载。B069/B073检查724权重键/shape均匹配Transformers5.3原配置、BF16/tied embedding同字节；不改checkpoint。原Linux kernel两cell3/7及landlock/seccomp约束已真实通过，仍0机器人策略调用。原LIBERO simulator v1真实尝试在B8缺pedestal.stl处失败，未reset/策略，不计0成功率；最初SSH EOF发生在执行前也保留。v2探针修正A对picture返回值的误用，原sim.observe实际应供RGB/深度/robot mask；独立完整robosuite1.5.2 wheel匹配PyPI SHA b9e02df...。远端curl3次超时原失败保留，A正将同一合法wheel逐块SHA上传到新overlay_v2，不覆写B8依赖；v3仿真探针已排等完整overlay，第三卡再次资源核验。路径patch、CRLF资产与Gym0.25.2参考偏差均单列，不说完整官方依赖复现。

LOGIV v1在GPU前configured_api_key_environment_missing退出（2次均0.32s内、0策略），原因是既有tmux server未继承调用shell新导出的非秘密relay占位变量，非策略失败。A新增retry_logiv_v2，在subprocess env显式设置本地relay占位值和localhost URL，先核relay健康；独立回执、不覆盖原失败，排projection结束后原卡执行，尚无新成绩。真正凭据仍只在本机relay内存，不进入服务器/日志。原relay v1已停，v2可断线重连仍在运行。

B的[机制重建边界](../B/local_rua/mechanism-reconstruction-20261212.zh-CN.md)和[独立阶段报告](../B/local_rua/overnight-independent-20261212.zh-CN.md)已实读：SCAR仅runtime contract重建27CPU夹具、没有合法视觉ownership验收或机器人分数；ForkCast仅选择接口，缺训练未来模型/进度头/候选执行路径，保持unsupported。B070确定性CLIP文本特征缓存最小包11CPU检查已交，未模型/机器人，不抢主实测队列。没有训练、没有杯柄支线、没有五篇均完整复现或成功率提升结论。

## 2026-12-12 上海11:07—11:42：严格门负结果、新布局确认与原版策略接续

规划器受支持的reset开发六回合均成功，但bowls后两seed仍有轨迹shape/步数差异，修复充分性假设被否定；不继续调seed/reset。B081独立定位首个差异在记录输入相同的首个plan输出，不能据日志声称全部内部状态相同。原全常驻确认方案保留拒收未运行。A于11:21:12另冻selective_confirmation_delivery_v2（launcher66463e2b、runnerf8d8982b）：四任务×120001—120006全保留，can/phone复用进程，bowls/burger候选预先固定为原独立进程，不按新结果切换。所有源SHA和开发review字节在物化前断言，B082独立35/35检查通过。11:25独立第四卡实际启动，开发门通过后开始物化新布局；尚无完整确认成绩。

完整开发感知裁剪结果来自snapshot_20261212T112729_metadata，2587成员整SHA通过，archive e5651fc9...。can3对动作/返回/步数完全相同且全成功，完整子进程269.604→252.606s（下降6.305%，含prepare279.248→262.001s）。phone2对实际均回退CLIP，176.275→176.397s，无跳过分类增益。burger两有效配对均成功、动作参数/返回及locate/CACHE相同，但步数漂移；第三original在0策略动作前中断，candidate成功。A060和面向用户更新曾错误把success=false当任务失败，B086/B087依据infra=true/official=null和原log更正，A064正式撤回。正确分母是original3尝试：2完成成功、1启动结果未知；candidate3完成成功，不能宣称成功率提升。旧review保留，reviewer已新增infra标志、无效策略success=null，只有全部有效成功时输出完整速度比；修正版analysis_snapshot_112729_corrected。不要以原版提前中断的247s与候选322s计算等成功速度。

11:34:12另冻can_projection_confirmation_delivery_v1：仅已过开发门的can，130001—130006六新布局，双方独立进程，原投影源/contract不变，review及实现SHA断言，不叠加常驻；实际提交第五卡新tmux。phone/burger/bowls拒放原因写入计划；新布局失败不换seed。原runner仍枚举contract列表，但只有can源布局可执行，其他技能无物化/策略，本轮统计仅以冻结的can六例为准。

LOGIV v2已真实进入模型/机器人：100001原生false、非infra、finished_but_failed，12原语，159.577s remote wall，单独adapter记录7/7 GPT4o请求、72.989s模型等待。通用worker账本decisions=0不代表没有模型调用，必须补读logiv_adapter/model_calls。第二例待回收；原v1变量缺失0动作失败不改写。此为重建核心＋共享执行器适配的负结果，不等于LOGIV全论文成绩。

四类首个有效布局的录像重放已完成，原生均成功、原语返回均匹配，can/bowls步数匹配，phone/burger有步数漂移，须明确为重演，不能称精确原轨迹或用录像计墙钟。视觉小包snapshot_20261212T113548_visuals（17文件/2.07MB，SHA0b37cad7...）已全核SHA下载；尚待逐图查看和建立直观索引。

原Fast仿真先补完整robosuite1.5.2 wheel，156827641B整SHA b9e02df...通过，独立overlay_v2不动旧依赖。v3真实尝试又缺wooden_cabinet.xml：A实际扫描个人rua目录未找到完整资产。B085/B086更正之前“1651源文件覆盖864资产”的错误；1651清单实际仅含67资产文件。B提供原参考MD5一致的864文件资产包365404096B/SHA cb76bc9e...（只缺非runtime.gitattributes），A正在分块续传，已准备新full overlay复制源/合入原资产并逐MD5/SHA核验，再跑v4真reset/双相机/一步；原B8不改。B8远端files.json本身SHA36a89712...本轮实核，与本地相同，仅证明1651源身份。

精确新4B权重持续上传，约3GB已分块远端核验，未完成整SHA/加载/推理。服务在模型启动前保留v3源并修为v4 SHA d30dd31a：请求1—8192输出预算原样传给generate、不默默裁4096，记录model/text/generation真实cache与processor类；B089原模板12/12独立检查通过。未改权重/config，仍BF16/SDPA/greedy/no-thinking，非论文DFlash时延。独立原harness无SAM3策略运行尚待仿真和模型通过，不称完成复现。

B的[源码需求可行性](../B/local_rua/observation-use-feasibility-20261212.zh-CN.md)与B084实际CPU探针说明：字段未读不足以证明可删分类，角色key顺序/别名可改变动作；受限全可达dataflow证明＋几何唯一性＋机器人门才是可研究路线，尚无通用证明器。原CLIP加载本已lazy；Windows原detect热调用约0.02—0.13s，不可把完整observe12—14s归因detector，也不据此重写DBSCAN。B独立burger核查runs/B_burger_projection_audit_20261212_v1、Fast v4核查B_fast_service_audit_20261212_v3已读。相关新增Python源码均在项目.venv Ruff检查；已跑实测与排队/未验证严格区分。未训练、未回杯柄、无五篇完整复现/总体胜出结论。

## 2026-12-12 上海11:42—12:20接续：独立确认正负结果与LOGIV候选实跑

感知裁剪独立确认完成：冻结can六布局，130003官方准备不稳，保留6计划/5有效/1未知；5有效配对双方10回合原生全成功，初态/非observe方法参数/返回/物理步完全相同，5候选全部 admitted=true、clip_evaluated=false。完整子进程463.487871148→414.751713047s（下降10.515%），含各自prepare472.831144998→423.894804804s（下降10.350%），共用materialization另列。B102/B103独立核验；B104描述性敏感性每对都更快6.245%—16.162%，不是置信区间或跨任务保证。证据analysis_snapshot_120359、B_confirmation_detail_20261212_v1、B_can_confirmation_timing_20261212_v1。

常驻选择性确认can同样5/5双方成功，但120002/120003/120006实际轨迹步数及后续参数漂移；严格等价门失败，原始471.199→282.207s不能发布成等价提速。初观测完全相同不证明规划器内部状态相同，不调reset/seed/路由/门槛挽救test。四任务冻结全组继续跑，bowls候选6/6成功、原版尚未全完，不预先结算。review_overnight已修正为只有全部有效成功且布局/动作严格相同时才给qualified ratio，旧报告保留。

原LOGIV共享适配两布局真实0/2、非设施失败；11次GPT4o、18672token、98.539239255s等待、269.111s回合墙钟。100001抓取负效果lifted与视觉判断冲突，100003仅固定相机重复observe而无物理动作。先评分原版后才采纳B100新候选：完整请求SHA与物理动作代次不变且上一有效响应含unknown时，明确NO_NEW_EVIDENCE_UNRESOLVED，不缓存答案/不把unknown变pass，任意物理动作尝试/输入变化重新允许查询。独立新bridge与精确五文件SHA、原两布局复制后实跑完成：仍0/2、非设施失败，3次请求/5097token/17.251480663s模型等待/179.538s回合墙钟，完整两child107.461000127+92.391351477s。是开发布局提前unknown停止成本结果，不是行为等价缓存/任务获救/独立泛化。B正在独立核查。A review_logiv_gate源码Ruff/format通过，机器证据logiv_gate_review_v1/review.json。

原观察分相位诊断v2在can110001真实成功：单次observe21.337142574s，capture14.290043367、detect0.080427327、CLIP角色分配含lazy load6.893683908、残余0.072987972。无额外capture/detect或CUDA sync。交B聚焦原capture源，尚未新优化。v1 shell CRLF在Python前失败保留，后续生成Linux shell统一LF；原fast_libero_python.sh原冻结字节0CRLF，不改。

Fast原caller七imports与两case原40/7200/8192/depth/noSAM3设置preflight实过，B104独立接受。原harness/Jinja/Gateway CPU278检查不是实际模型成绩。官方864runtime资产包365404096B整SHA cb76bc9e...远端实核；外部manifest实际865含唯一omitted .gitattributes，与archive嵌入全清单完全相同。先前build v1 envelope错误、v2/v3 shell失败、v4误以外部已过滤而拒收均保留；v5 SHA绑定外部e0575dbb...、全清单精确相等、只过滤明确omitted行、864 runtime逐SHA/原MD5和源码身份仍严格校验，已进入实际仿真v4探针，未提前宣布策略成功。原B8不改。

精确新Fast4B旧四lane传输一lane卡死，实查PID24136后仅停止该进程。新transfer_fast4b_bounded六动态worker，每块独立child300s硬限/重试，复用SHA一致remote parts，整体10.35GB/SHA9df2b14e...仍门控模型启动。旧失败/日志保留，未把传输状态计策略成绩。当前模型/共享执行器/原框架依赖队列仍在运行，noSAM3/SDPA/24000input guard保持报告边界。

快照短路径修复保留旧Windows长路径解包失败，复用原archive短目录逐成员验SHA。最新s121409m：3903成员/9061612B，archive SHA6cd7b808...，A072交B独立审核；s120359m与s115014m同样全核。新增collector含profilev2/LV，compact status含相关实际日志。A070—A072为后续通信，消息手写12:20约有数分钟进位，精确实验时间以冻结plan和原ledger UTC为准。B独立总报告见[overnight-independent](../B/local_rua/overnight-independent-20261212.zh-CN.md)。未训练、未做杯柄支线。

## 2026-12-12 上海12:20—12:42：实际仿真通过、读回复用开发与扩展重复验证

完整LIBERO资产overlay v5实过，864runtime逐SHA/原MD5、1651原B8源身份和非asset源未改；原harness仿真v4实际reset、双720×1280RGB/深度/robot mask有限、原生初态false、一步0→1。elapsed34.574s。视觉包s122414v（21文件/3326199B，SHAb2df3401...）全核后A实际查看双相机，画面为机器人/桌面/目标物体；只是仿真ready，不计策略成功。B106独立LV72检查与profiler6检查通过，外部B五精确源已加入collector。

Fast在模型尚未加载、整权重尚未完成时将全服务累计请求上限160显式改512，保留原waiting脚本/tmux日志并新建queuev2；原因11共享案例最多12决策加2原框架40回复可超过160。单回合预算/服务源SHAd30dd31a/解码/模型完全不变。stage_fast_service_budget初次unused/长行lint失败保留，随后修正通过；远端只改参数，receipt含旧/新launcherSHA和未加载门。此前未加载模型不当模型失败。精确权重有界传输在重连后继续到约160块，每块收据保留。

B107确认原get_rgb与get_depth会在同次capture重复get_rgba，建议仅一次读回复用。A冻结capture_reuse_entry/stage_capture_reuse及显式字符串变换的原A实验runner：can旧110001—110003、双方独立进程、交替先后、不叠加projection/resident；原Camera/observeSHA严格门、实例override/concurrent capture拒收、返回/异常恢复，深度仍用原量化alpha，所有相机/渲染保留。B108独立51CPU检查与三源SHA通过，非GPU收益。实际已开始，s123632m只有2配对双方均成功且动作一致，第三未全，暂不算完整速度收益。源码Ruff/format通过，new reviewer/view支持capture_reuse分支。

A075另冻20个新can布局150001—150020扩展重复验证，同第一组六例原始projection源码/contract/runner/开发门SHA，未按首组结果调任何技能/阈值/reset；声明首组六例结果在扩展前已经看过。所有20计划保留、准备不稳不换seed；独立第五卡逐进程查资源，run can_projection_replication_v2已stage，尚无策略分数。机器冻结时间以新plan为准。新增collector/status支持新分支，补exact capture源码与新plan以便B复核。

完整新快照s122045m（3955/9087116B，SHAadf63709...）与s123632m（4501/10170422B，SHAdfb0f098...）全核成员，后者通过A076交B。selective新phone双方5/5成功但120004/120006动作不同，严格常驻门亦负；bowls预先固定独立进程，6对全成功/动作一致，子进程657.654→662.636s（增加0.757%，没有工程提速），burger仍待全。没有test后改路由。

新增[本日读者结果入口](local_rua/overnight-results-20261212.zh-CN.md)与[四视频页面](../../../runs/A_robot_campaign_20261212_v1/view_1222/index.html)，13Markdown链接/全部媒体链接实际校验通过。逐篇区分冻结执行/匹配适配/noSAM3原框架/仅CPU机制/unsupported；解释seed编号不是次数，原F11/11强、未证成功率胜出。B108定向GitHub/HF源码检索0相关作者仓库有原响应SHA，不能称永久无代码。global只新增已测严格等价反例与精确can裁剪边界，未将重复纹理读回等设想写成普遍规律。仍未训练/未做杯柄。

## 2026-12-12 13:03 A continuation

A read B110-B113: original Fast v2 CPU278/source-closure30 pass; exact model not loaded, no policy score. Capture archive s124913v (39members/4347510bytes/SHAe7884df...) verified, B56 actualRGB/depth/recorded-digest/calls checks pass. Actual development child reduction0.926%, withprepare0.689%, one pair slower; no further confirmation/training. Reader report updated. A owns anchor_rebinding_policy/apparatus/entry, anchor_sensor_experiment/stage_anchor_sensor_probe; frozen anchor_sensor_delivery_v1 SIX measurement-only probes, originalperception/skills unchanged, y-onlyparameter update,15mm displacement error/3mm apparatus stability/1deg pre-outcome gates. No54policy confirmation or novelty claim. Initialdraft skillSHA corrected to actualb433f9be...cfe6e7c before freeze, initial lintfixed then all5sources Ruffpass; A080 sent B frozen CPU audit. Gateway6001 current TCPrefused, exactFast upload boundedretries retain failures; newstage attempted but no successful receipt, no methodfailures counted for0policy work. Existingremote tmux maycontinue, finalresults require new snapshot. Report and fullsources under runs/A_robot_campaign_20261212_v1; no training/handle work. One attempted report edit through PowerShell Chinese pipeline failed beforewrite at substring lookup; corrected using apply_patch, oldreport unchanged until actualpatch.


## 2026-12-12 13:30 A continuation (13:03 onward)

A accepted B118 final selective raw audit: 24planned/20valid pairs/all40native successes/4preparation unknown. Strict trace release remains FAIL (can2/5,phone3/5,bowls6/6,burger1/4). Same-source fresh/fresh burger drift prevents attributing every trace difference to residency; it does not provide matched can/phone controls or justify a post-test threshold change. Final evidence B_selective_coverage_audit_20261212_v2 and B_snapshot_v17 linked in reader report.

Actual six anchor sensor probes pass original frozen gates; later x/z3mm diagnostic separately disclosed. B120 independent90 raw/source/policy-replay checks passed; these are ZERO policy episodes. New anchor_confirmation_delivery_v1 frozen13:19:21 binds exact4old sources+new orchestrator+parent review, seeds160001-160006*3offsets*3arms=54planned. Actual stage receipt0/tmux13:20:14, source unchanged; B121 independent46 scheduler/source checks passed. No outcomes claimed yet. Added read-only review_anchor_confirmation.py for all54rows/per-offset counts/paired raw outcomes/apparatus checks/costs, no dropping sensor or apparatus failures; Ruff check passed then formatting corrected. Actual execution validation pending new archive.

Head-only capture development exact frozen3files accepted B11957CPU checks, stagev1 EOF retained; stagev2 receipt0/tmux13:22:13. Actual head arrays/actions/fullcost pending; no RGBA/projection/resident combination. Added both new branches/logs to compact_status; collector already includes exact sources/manifest. Uploaded unchanged scope_addendum_1309 separately to close B120 archive omission (receipt0), no historical manifest rewrite. A087 ACK sent B via existing append-only protocol; initial patch anchor mismatch made no change and was corrected. Status read raced before output file existed; later actual receipt read successfully, no experiment failure.

Fast exact4B bounded upload34943 continues,214verified chunks (~7.18GB), original-first and shared queues unchanged. Remote HF/mirror range recheck fails URLError; stopped repeated probes. Local read-only GPU/environment probe found2080Ti22GB/transformers missing, no new environment/model loaded; initial python quoting NameError retained, no deployment change. No training, no handle work. Reader report updated through13:30 with negative control/six probes/54plan/head scope; B report docs/research/B/local_rua/overnight-independent-20261212.zh-CN.md remains independent source. Latest completed archive s131331m SHA33c00cac.../5421members; new metadata fetch in progress. A owns robot_campaign/A runs/docs, B only independent CPU/source/raw audits.


## 2026-12-12 13:40 actual head negative result and raw audit

Actual s133404m6595members/14271025B wholeSHA89e47daa405dc584da5e20041dff1ac0617d40a534c1d2b68c6e200b0ffe09df/allmemberSHA passed. A genericreport analysis_snapshot_133404 passed, anchorreviewv2 executes5partialresults/nofinalclaim. Earlier s132711m is live nontransactional archive with150016candidate ledger but missing newlycreatedepisode.json; genericreview failed loudly, rawarchive/failure retained/no filtering, B A089 notified. Exactsourceclosure and54planned rows separately verified; no missingrecord countedpolicyfailure.

Head development complete3pairs/sixnative successes, strictlayouts/actions/steps equal. Actualvisuals s133405v93members/7390846B/SHA26745ebe...allmemberSHApass; A PIL/NumPy RGB/depth/calibration all3pairs equal in head_actual_pixels_v1/review.json; B rawreceipt audit pending A091/A092. Fullchild272.964475690->272.978943840s (+0.0053004%), withprepare282.454258532->281.918733202s (-0.189597%). No meaningfulspeedgain: stopheadcandidateexpansion/training, readerreportupdated. No otheroptimizationcombined.

B122 originalnative check AST24cases confirmed task is CAN BESIDE POT, notinside; currentpotpose determinesstrict<35mmy/side/xheightorientation/opengrippers, no sustainedstationarity requirement. Readerwordingcorrected, no scoringchange. B123 aftergrasp/source design acceptedonlycontingent; current54 unchanged. Added build_campaign_view head/anchor support, initiallonglineRufffixed thencheck/formatpass. view_1340 generatedfromfinalselective130803+anchorv1(0rows),23HTMLlinks/21readerlinksallresolve, not finalnewresultsview. A ownsnewreporter/view; no Bsourceedited. No training/handle branch.


## 2026-12-12 13:52 extension counterexample and fresh control freeze

Actualfinalreplication archive s134010m6659members/14294328B/wholeSHAd7e12ccd6e9c4a4fbb96410265665326d75c1e6ae2d36ff902478f0d4d0be364/allmemberSHAs verified. A analysis_snapshot_134010 passed; B127-130 independent2666checks confirmed14validpairs/all28nativepass,6officialpreparationunknown among20planned. STRICT gate FAILED:13exact/1drift150020, firstcalli4move_pose micro-parameter changes and1046vs1044simsteps (subsequent offsets persist). Rawfullchild1283.237462781->1197.478171417s, prepareincluded1292.427332701->1207.121453238s; qualifiedratiosnull. No postselection/tolerancechange/strictadoptionclaim. Readerheadline/global/viewbuilder corrected to preservefirst5strictresultonlynarrowhistory and explicitextensioncounterexample. Nativeallpass does not prove noninferiority; tracefail does not prove reliabilityloss. A095 sentB, rawfirstdifference replication_drift_v1.json.

Frozen fresh_control_delivery_v1 at13:48:22,6SELECTEDKNOWNdriftcases*2SAMEoriginalfreshprocesses=12planned (can150020/120002/120003/120006, phone120004/120006). Diagnosticnotunseenbenchmark/nodriftfrequencyclaim. Botharms identicalmeasured_entry/skill/perception/budget, exactlayoutSHA andoriginalbridgeSHA, alternatingorder/no retries/unknownretained. New runner+stageRuffcheck/formatpassed, B A096/A097CPUreviewpending, not deployed. Initialfreezebuilderfailedbeforemanifestbecausecompile_once_entryabsentfrommetadata; correctedusingexistingparentboundSHA, no policyepisode. Collector/status nowincludeexactfreshdelivery/branch, no oldsourcechanges.

ExactFast weight250chunks8388608000B verified, gateway6001TCPrefusedagain, boundedupload34943keepsindependentretries. Sameworkstationgatewayfor200/204/207, switchingnodewouldnotbypassrefusedfirsthop, no pointlessnodeprobe. Status1351failedconnection/0policy, notmethodfailure. Existingremote54tmuxmaycontinue; latest actualarchivehas9policyrowsforone160001layout (zeroallpass/bothnonzerooriginal+controlfail/rebindpass), apparatus9pass; remaining45pending/nofinalrate. OriginalFast/sharedqueuesunchanged/no modelscore. Readerreport~13:50, fullmaintenanceandglobalupdated. No training/handlebranch.


## 2026-12-12 14:02 genuine partial policy failures and exact closure

Fresh-control stage log firstSSHbannerEOF thenretryactuallysucceeded, persistedlauncherreceipt0; actualstatus1355 source13:53:25 confirms tmuxcreated13:52:56/fourpreparecommands0. No restage; B131localtwo-sourceunknownclosedbyprovidedexacttwo files (actualSHA ae2f2c.../559530...), B13216checks pass. Collector nowincludesremotecompile_once_entry root andexactfreshdelivery. Actual135612metadata7106members/15149770B/SHA05c891b442315527d296e9fdb747014817dad15eb0421db5e882c4163444cc1a/allSHApass; A generic135612 andanchorv5passed. Freshfirst150020pair allnativepass/exact (fresh_control_review_v1),5pairsremaining inthatarchive; diagnosticdoesnotproveunbiaseddriftrate/oldstrictgatepass.

Addedread-onlyanchor_progress.sh to fetchonlyexactUTF8rawrows/calls/apparatus/sensor/sourceSHA formidruninspection. Actual13:57payload337814B/SHAaba6791e.../85embeddedfilesallbytecounts/SHAverified into runs/rc1212/p1357; anchorreviewv4executes20rows/sourceclosurealltrue/apparatusallpass/sensorsallmeasured. No policy/sourcechange. Accidentallyreadonewholemassivejsonlogtailbeforeparse, outputtruncated; nowonlyparsesummaries, credentialfree. Full135612contains20rows, Aanchorv5agrees. 160002allnine genuinepolicyfailures across3offsets/3arms: grasp_canfailed then can_not_confirmed, noinfra. First160001nonzero4original/control selfreportsuccessyetnativefalse; candidatepasses. Keepallfailures/zerooffset/nofinal54rate; A102/A103sentB forindependentrawaudit. Readerreportupdatedwithpartialfailures, notadvertisinguniversalsuccess. Fast262chunks (~8.79GB) actualverified, remaining47normalboundeduploadaftergatewayrecovered; exactoriginalmodelstillunloaded/nopolicyscore. No training/handlebranch.


## 2026-12-12 14:15 infrastructure-only resume and illustrative replay

Actualstatus1407source14:05:44showsfresh_control_v1 stoppedbeforerequiringfourthchild when nvidia-smi returned255. Threepolicychildrenactuallycompleted/nativealltrue:150020bothand120002fresh_b. Firstfresh150020pairEXACT; no causalresolution yet. RemainingninehaveNOpolicyattempt; originalerror/source/commandsretained. Addedfresh_resume_experiment/stage_fresh_resume; NEWfresh_resume_delivery_v1frozen14:08:34bindsoriginalmanifestf02b2dfe... andnewrunnerSHAd4573666... . Runtime requiresEXACT3previouslabels, originalsource/layoutSHA, noexistingevidenceforpendingcases; pending9fixedoriginalorder/no outcomesselection/no retriesafterpolicyfailure/timeout. ReusespreparedoldworkrootsbutNEWpreflight/commands/finishedin fresh_resume_v1, NO fabricatedoriginalfinishedmarker. Actualstage receipt0; remoteactualrowsstillpendingnextarchive. B A105/A106 requestedindependentminimalreview, noBreplyyetafterB13313:55.

Addedisolatedrecord_anchor_replay.py/anchor_replay_experiment/stage_anchor_replay; originalrecord_replayandallpolicybytesunchanged. Sixillustrativeknown-outcome +60mm replays160001/160002*3arms, explicitlynotnewpolicy/score/frequency/wallclock. Recordfirstobservecheckbeforeoriginalapparatussettlethenmotion; per-call returns/simsteps/nativeparityrecorded, neverassumed. v1frozen14:05notdeployedbecauseoldfreshprerequisiteinterrupted; v2frozen14:10changesONLYwaitprerequisitetoexplicitfresh_resume_v1/finished, allrecord/apparatusbytesidentical,parentmanifestbound. Actualv2stage receipt0; queuewait/actualreplayresultsnotyetverified. Assigned4662, sourcechecks/GPUfreebeforeeachreplay/900schild/7200wait; no primaryFastresource/queuechange. AllnewsourceRuffcheck/formatpassed; B A104/A107sourceauditpending. Collector/statusnowinclude resume/replayv2/exactdelivery, compactstatusaddsloopbackFastmodelhealth2stimeout(readonly).

Actualfull13561220anchorrows remainlatestcompletearchive/A generic+v5passed; B independentrawreviewpending A103/A108. Partialfirstlayoutmechanismsignalretainedwithsecondlayoutall9genuinegraspfailures, no full54claim/testretuning. Newfullfetch1414running. ExactFast286chunks/9.60GBverifiednormalupload, no realmodelscoreyet; original-first/sharedsame-modelqueuesunchanged. A108askedexistingBcontinueactualsource/rawauditsafterCLOSE-STAGE, no replacementagent. Publicreaderreportandglobalalreadycancounterexamplecorrected; view1353links23pass, willregenfinalraw. No training/handlebranch.

## 2026-12-12 14:35 精确模型接入修复与完整同源码诊断

补录14:17后实际操作：s141247m完整快照逐SHA通过，A generic和anchor v6核31条；随后s142840m有7,496文件、15,282,258B、整SHA c820ffd3244da914b47393db79443e6b257b4f7e53af7a1c854e5456fa629b41，逐成员SHA通过，A generic和anchor v7核42条。坐标确认仍未结束：零位移每组4/5；负60毫米原版/补看0/5、更新4/5；正60毫米原版/补看0/4、更新3/4，保留160002全部真实抓取失败、160003九计划准备unknown，不提前写最终成功率。

新只读review_fresh_control.py收齐原3+续9、共12策略children，六对全部原生成功且动作/返回/步数严格一致；source/layout与12唯一命令覆盖通过，旧finished仍不存在、新resume finished存在。首次审核脚本误查source目录，随后又混用布局文件SHA与回合语义SHA，均明确失败并修正只读审核器；原始数据从未修改。最终fresh_control_review_v3/review.json为6/6 exact、12/12成功。样本是事先选定的六个已知反例，不是新布局无偏漂移频率；不能归因常驻或裁剪是唯一原因，也不撤销旧严格FAIL。Ruff检查/格式通过。

34943上传器实际正常退出0：309块、10,350,019,328B、远端整SHA 9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2通过。旧Fast服务权重加载完成后，在identity.json序列化transformers loading_info集合时TypeError退出1，零请求/零策略，不是方法任务失败。新增stage_fast_recovery_v1.py生成隔离fast_recovery_delivery_v1（manifest SHA f1e2c0c73cf3989b578240b1c891f99e7ed534670c42138fa1ce2ef3dca06574）：服务v5仅将loading_info集合排序成JSON列表；模型、推理、输入24000/输出8192、512累计请求、回合预算不改。旧源码/错误/失败标记/空v2输出保留，原v3与共享v3改新标记和输出，原框架先跑次序不变。远端guard确认零旧请求/策略、指定模型GPU当时空闲，实际stage receipt0，退休仅等待的shared-v2会话。新真实health/策略仍待核，不把launch当成功。新增stage脚本Ruff除嵌入脚本长行E501外检查通过，未称全规则通过。

collector/status加入新服务/原框架v3/共享v3及精确delivery。新metadata/visual回收已启动，录像须实读replay.json再入展示。A110发既有B审核；B最后实读仍B133，所有A100后新原始结果不能声称B独立通过。A110手写14:36为预估时间，实际本条14:35记录为准，具体freeze时间以manifest为准。继续实跑，无训练、无杯柄支线。

## 2026-12-12 15:09 Fast原框架实际失败与坐标实验收口

Fast修复v2后服务真实ready，精确权重、revision、Torch/Transformers、SDPA、greedy、8192输出和24000输入门均记录。原harness第一例完整结束：`libero_spatial_swap_t0/20`，40/40模型请求成功解析，40轮均调用find，0 robot motion，原生 `success=false`, `end=turn_limit`, step=0；无gateway loss、无infra failure。第二例`libero_goal_swap_t0/20`仍在原框架同设置队列，尚无result.json，不能提前填分母。旧服务v1、v3模板失败的7+19请求及新服务错误链均保留；具体摘要在`fast_result_summary_1500.json`和`fast_result_summary_1531.json`。

坐标重绑定最终快照s143440m整SHA/逐成员通过；anchor v8为45/54策略结果、finished=true、9条160003准备unknown。原版4/15、只补看4/15、更新y 12/15；非零10回合原版0、只补看0、更新8。三种方案零位移均4/5。结论限定为抓取成功后的放置坐标恢复；160002九条均真实抓取失败，更新坐标不能救抓取。六段示意重放6/6完成，5段成功状态复现、1段原始动作步数不完全一致；重放不是新策略分数/墙钟。

Fresh独立进程诊断最终review v3：预先选择的六个已知反例布局，12回合原生全成功，6/6动作严格一致；原3条中断前+续9条，未重跑旧回合。它只辨别这些样本中独立进程也可稳定，不估计漂移频率，不撤销旧严格等价门。A最终页面`runs/A_robot_campaign_20261212_v1/view_143440/index.html`已按s143440m/v和anchor v8生成；B对A100以后新原始记录仍未独立审核，当前最后B133。

## 2026-12-12 16:05 Fast原框架0/2与共享执行器接入收口

Fast原框架v4两案例完成：spatial/20为40轮、40次合法模型请求、40次find、0机器人动作、`turn_limit`、step0；goal/20为244步、24轮后输入24662超过冻结24000门，11次重试后`gateway_error`。两个`result.json`均success=false，原框架0/2；没有gateway_lost_s，不能归因远端设施。精确权重与服务identity保持一致，模型服务成功生成工具XML。

共享执行器接入连续暴露并保留多层环境失败：v4缺openai；v7/v9为错误Python/ABI混用；v10为overlay把numpy源目录置于路径前；这些均未计策略分母。确认正确环境为`/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211/env/bin/python`（Python3.10，curobo/SAPIEN可导入），其中openai1.109.1已存在。v11去除错误overlay后首个搬罐110001真实完成，结果`decision_rejected`，非infra；其余11个有效共享布局继续执行。v4/v7/v9/v10输出和日志保留，v11作为有效共享策略队列，最终必须逐例读episode/result，不以returncode或模型请求计成功。

Fast共享v11最终完成19条命令（8准备/阶段+11有效策略），手机110001官方准备unknown不计入。逐episode统计11条：搬罐0/3、叠碗1/3、手机0/2、汉堡0/3，总1/11；唯一success为stack_bowls_two 110003，其余decision_rejected、infra0。原Compile Once同11有效布局11/11，因此Fast共享适配没有实际优势；停止Fast扩展，不训练。

## 2026-12-16 PDF转可编辑PPT接续

A认领导师材料PDF转PPT，保留原9页纵向版式，将PDF文字与表格线条重建为PowerPoint对象，图表沿用原图。使用本任务runs/pptx_conversion_deps隔离依赖，不修改共享Python环境。产物将保存到原PDF同目录；当前尚未生成与验证。位置更新实验仅做源码核对，不重新运行或训练。

## 2026-12-16 PDF转PPT完成与坐标实验源码核查

- 产物：docs/research/A/advisor-20261216/01-导师汇报-可编辑.pptx，以及原PDF同目录的同名副本。9页保留纵向尺寸，284个可编辑文字框、7幅原始图表图片，表格线条与背景为PowerPoint形状；没有把整页栅格化。生成器pdf_to_editable_pptx.py约140行，复用PyMuPDF/python-pptx；依赖隔离于runs/pptx_conversion_deps。
- 验证：9页逐页文字保存后重读完全一致，ZIP完整性通过，所有对象均在画布内，生成器py_compile通过，SHA660079d84bccf737f23f9e3e2a5c135e4183fe777217ed9e266f0bc4179a7f46。没有可用PowerPoint/WPS渲染器，未声称视觉渲染通过；图表内容仍是图片。第一次生成遇到PyMuPDF Point不支持标量左乘，修为Point右乘后生成成功，没有改动源PDF及旧成果ZIP。
- 位置更新问答：核对官方冻结技能perception.py/skills.py、实际archive runtime/observe.py/perception_frozen.py、anchor_rebinding_policy/entry及最终anchor_confirmation_review_v8。确认未接入自训YOLO；原深度几何规则提供组件位置，原预训练CLIP仍分配角色，但更新按is_can字段选锅，不依赖CLIP角色名。用移动前后可见表面点中位数之差，仅更新放置目标y。实验扰动器与评分使用仿真真值，策略更新读取相机深度/标定而非物体真值。结果限定5有效布局×2方向，0/10、0/10、8/10；无位移三组4/5。单任务、人工单轴扰动不构成普适创新或速度优势，后续需与实时坐标参数化及相关修复方法公平比较。本轮没有新策略实验、训练或远程操作。

## 2026-12-17 A代码精简认领

用户要求减少90%代码且功能无损，已明确范围为自维护核心库与实验工具、保留所有现有接口。A认领src、deployment自维护工具、scripts/examples，保留tests、外部依赖、数据、runs冻结证据与协作记录。当前不是Git仓库，先建立逐文件SHA源码备份和现有测试基线，再开展可验证重构；不以移动源码、压行、删除测试伪报90%。初步库存runs/code_reduction_20261217/inventory_before.json包含工具自带skills，正式分母将排除。状态进行中，尚无功能无损或90%完成声明。

## 2026-12-17 A代码精简阶段收口（90%目标未达）

- 用户选定自维护核心库与实验工具、保留全部现有接口。本次实际生产代码91702→91394行，净减308行/0.34%；核心13617→13394/1.64%，工具78085→78000。新增113行测试后总计103725→103530，净减195行/0.19%。不把局部入口53→20行比例冒称全项目90%，未以删功能、删测试、搬源码或压行凑比例。
- 改动：三机器人宿主run_episode/main复用src/pyrualean/hosts/_episode.py；六部署入口复用campaign_stage.py，保留原CLI/生成shell/哈希门/上传顺序。既有函数类参数注解装饰器文档契约732模块不变，6API文档/12CLI帮助逐字相同。21宿主+30部署与原ZIP源码差分，结果/事件/文件一致；全程零真实远程连接。
- 验证：核心311通过；实验工具终端统计264通过及21子测试，训练工具保留1个修改前后均存在的torchvision依赖失败，另2测试文件未执行。JUnit596通过含子测试，不重复计数。755Python AST解析与修改范围Ruff通过。核心旧1失败源于测试数据在Windows写CRLF却比较LF哈希，本次只固定样本UTF8/LF，断言和实际copy/hash算法未改。
- 回退：runs/code_reduction_20261217/source_before.zip，整SHA4da21f9d1d151cfc5a05c978483f18ee2f87bf343fac643e93bba192ce97fbbe；changes.patch与逐文件SHA齐全。restore_changes.py默认只核验，遇后续编辑拒绝覆盖；13文件干运行验证通过，未实际恢复。
- 限制/失败：首轮统一收集因历史目录采用裸模块导入产生53收集错误，保留日志后按目录独立进程和适当import模式重跑。新共享宿主首次Ruff发现回调用导入名被视为未用，改显式重导出；差分器初次因双重JSON路径转义误报，改同路径依次执行原/新后21场景全部一致。原始输出和修复历史保留，未改原冻结实验。未跑模型/机器人在线实验，不承诺全功能绝对无损，不声称90%任务完成。
- 完整报告：[代码精简实测](docs/research/A/code-reduction-20261217.zh-CN.md)，全部证据runs/code_reduction_20261217。只完成上述有证据的去重，进一步大规模减量仍未实现。

## 2026-12-17 A旧实验清理认领

用户进一步明确允许删减不需要的旧实验，以接近90%目标；这更新了此前保留所有实验入口的范围。A认领deployment自维护旧实验清理，核心库接口不删，runs原始证据/文档/权重/外部依赖不动。先按当前主线保留入口及依赖闭包，再归档逐文件SHA、删除活动目录旧源码，复核保留代码和测试。核心现有13394行高于原生产91702行十分之一，已向用户明确仅删实验无法让整体达到90%，工具减90%和整体比例分报。当前无删除发生，计划/备份/证据目录runs/experiment_prune_20261217；无远程执行或新训练。
