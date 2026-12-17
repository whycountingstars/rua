# PyRUA-Lean 协作与研究简记

本文件按用户指定名称 `maintence.md` 建立。规则见 [agent.md](agent.md)，经实验验证的经验见 [global.md](global.md)。2026-12-01/02 的详细原始历史保存在 [maintenance.md](maintenance.md)，不迁移、不覆盖。

## 2026-12-15：研究边界与头脑风暴

2026-12-16新增[架构演进材料](docs/research/A/advisor-20261216/architecture/index.html)：1总览＋6阶段详细图，PNG/SVG/PDF/Word/Mermaid，区分真实运行/真值诊断/计划，冻结技能为并行线。已核对源码、来源SHA/文件/图表与便携ZIP；不修改运行代码、不启动新实验。详细验证与失败修正见[A研究记录](docs/research/A/maintence.md)。

2026-12-16接续交付：[导师材料入口](docs/research/A/advisor-20261216/index.html)，含9页PDF/Word、口头稿、7独立图、数据与原文证据，便携目录harnessvla paper/打包带走的/12-16导师汇报材料及同名ZIP。实际先导两预检＋两次中央真值诊断，各诊断180步未到达；旧场景无真实桌沿，书桌视觉/抓取前提不满足，未做贴边恢复/生成/训练。按先决条件停止，未捏造成功率；详见[A维护记录](docs/research/A/maintence.md)与[结果说明](docs/research/A/advisor-20261216/04-先导结果.md)。图表/文件/原文定位和便携包逐SHA/CRC检查通过。

用户授权睡眠期间先完成先导任务，再制作次日导师汇报材料（非PPT，含数据与图表），要求复用与精简代码。A认领本轮独立edge-pilot源码/runs及docs/research/A/advisor-20261216交付，不改旧运行和B产物；先核对本地仿真与传感器，后保留先导正负结果，报告区分历史实测/原文成绩/候选计划。状态：执行中，未承诺既定优势。

后续形成[单操作目标贴边先导卡](docs/research/A/local_rua/pilot-A-20261215-edge-recovery.zh-CN.md)，源码只读确认旧恢复依赖真值、原生success门控仍须隔离，新增动作/视觉可行性未运行。先导预算仅开发提案，卡未冻结；无新训练/仿真/模型服务。详细范围与限制见[A研究记录](docs/research/A/maintence.md)。

用户确认近期仅仿真，优先已知物体/已有动作接口的新任务组合，允许大模型现场生成和有限修复程序后验证复用；重点先后依赖、补步骤0及保留有效进展。A核对历史token实现和后续调用路径，细读Tripwire/ReflexMem及相关前作，记录[讨论稿](docs/research/A/local_rua/brainstorm-20261215-lab-compositional-rua.zh-CN.md)。当前不冻结实验、不宣称创新/完整系统实现，无新训练/仿真/模型/远程操作；详细范围与补丁失败见[A研究记录](docs/research/A/maintence.md)。

后续选择已记录：视觉小模型优先验收，不确定交大模型；恢复重点是把物体变为可继续操作的状态。讨论稿同步修改，尚未选定具体任务或执行新实验。

## 历史索引（2026-12-03 整理）

| 阶段 | 已做工作与结果 | 记录与证据 |
| --- | --- | --- |
| 12-01 本机仿真 | 独立 Windows LIBERO-PRO、MuJoCo 兼容、英文路径入口；仿真和边界验证通过 | [详细历史](maintenance.md)、`runs/card_20261201_183200`、`runs/boundary_20261201_184035/report.json` |
| 12-01 远程 VLA 与规划 | 权重完整校验；本机调用远程 Pi0.5；Codex/GPT-5.6 执行真实工具与动作；组合回合原生任务未成功 | [详细历史](maintenance.md)、`runs/episode_20261201_192117/result.json` |
| 12-02 4B 接入 | 固定原版 4B 权重，独立远程环境；真实文本工具往返通过；不等于感知或完整任务通过 | [实测方案](docs/4b-perception-plan.zh-CN.md)、`runs/coder_http_20261202_145858/result.json` |
| 12-02 4B 失败诊断 | 同图低温两次稳定选错背景；兼容后端单图约 26 秒；长委派 SDPA OOM；给定像素的反投影成功，但最终报告未完整通过 | [错误选点图](runs/coder_replay_20261202_142803/repeat_00_selection.png)、[详细历史](maintenance.md) |
| 12-02 分工与训练方案 | 项目结构导读、流水线统计、感知＋确定性几何＋跟踪/状态建议；未训练，未证明省 token；远程服务与隧道已释放 | [结构导读](docs/project-map.zh-CN.md)、[训练与评测方案](docs/4b-perception-plan.zh-CN.md) |

## 当前协作分工

- 2026-12-10 A 接续视觉阶段验收，先旧轨迹对照、后按证据决定训练。职责/消息/资源归属统一在 [VA-20261210 协议](coordination/visual-acceptance-20261210.md)，A001 已发布，尚未收到 B 本轮 ACK。A 新写 offline/visual_acceptance_* 与 runs/A_visual_acceptance_20261210_*，B 独立审计范围见协议；不覆盖旧策略回合，不以 unknown 占位或原生成功冒充视觉通过。

- 2026-12-09 主会话认领部位视觉接入准备：维护 runtime/visual_requests.py、visual_goal_verifier.py 的部位请求边界、offline/prepare_part_pilot.py、部位试点清单及对应测试/报告。已抓取 PACO、PartNet 官方类别文件，核实 PartGLEE/GAPartNet 官方分支；最初 main 分支404记录保留。当前只做来源核实和可执行接口，不宣称新模型已部署或训练，不占用远程 GPU，不改 B 的账本/评测矩阵。

- 第五包交付完成：最终推理权重40,850,187字节已本机全SHA核验，`runs/A_reliability_20261203_r2_remote/inference.pt`；SHA4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13。43项测试、30源码语法与文档相对链接核验通过；GPU模型进程已退出。完整结果与未达标条件见[报告](docs/research/A/report-20261203-package5.md)，定位候选默认不启动、不接动作。

- 第五包最终模型阶段：YOLO11s-seg动态微调24轮，新640px测试全部933/990＝94.24%、操作目标170/170；同图原r1为774/990与73/170。旧256px动态仍250/324＝77.16%、wrist所有目标85.57%，未认证全面可靠或端到端0.1。8真实图接口一致性通过；训练/模型已退出，最终推理权重正在取回核SHA。[第五包报告](docs/research/A/report-20261203-package5.md)、[候选配置](deployment/perception/locator_candidate.json)、[验收](runs/A_reliability_20261203_review/r2/acceptance.json)。

- 第五包阶段记录：专用YOLO第一轮静态514/521＝98.66%，但冻结模型完整动态轨迹47/324＝14.51%，不批准通用控制；正继续动态全物体微调和新轨迹验收。[完整阶段报告](docs/research/A/report-20261203-package5.md)，原始失败/权重与计划修订均保留。

- 2026-12-03 第五包进行中：按用户要求先定位命中率 >90%，转向专用 YOLO11s-seg 全参数微调，原4B/VLA保留。新场景采集、场景去泄漏、严格拒答计分和独立依赖已准备；尚无训练成绩。过程见 [A研究记录](docs/research/A/maintence.md)、`runs/A_reliability_20261203_plan/plan_v3.json`。

详细职责、目录与资源归属、验收标准及给第二个 agent 的启动文字见 [双 agent 工作协议](docs/parallel-work.zh-CN.md)。后续细节分别记 [A 的研究记录](docs/research/A/maintence.md)、[B 的研究记录](docs/research/B/maintence.md)，公共索引由 A 汇总。

| 日期 / agent | 负责范围 | 状态 | 产物与约束 |
| --- | --- | --- | --- |
| 2026-12-03 / A：当前主 agent | 异步感知、4B感知头、agent延时联合验收 | 第四包完成 | [第四包](docs/research/A/report-20261203-package4.md)；两快速感知头46/432ms但test均0/51，不接控制；原权重与产物完整核验，GPU已释放 |
| 2026-12-03 / B：用户启动的新 agent | 4B原版/基座、解码瓶颈与短协议 | 第二/第三包已交付 | [B3报告](docs/research/B/report-20261203-package3.md)；完整JSON→短协议9.35→1.29s但visible8/18→5/18，不接控制，资源已收尾 |
| 2026-12-03 / 当前主 agent | 规则与简记；`deployment/perception/` 感知数据/离线评测；对应文档 | 本轮完成 | 独立采集、评分、SFT 导出与测试；后续动态采样/验证集/训练仍未完成 |

## 2026-12-03：协作规则与感知评测基础

- 已完成：将用户四条规则加入既有 `agent.md`，建立本文件并链接历史记录；保留原有部署约束。下一步用同帧仿真真值在标注/评测侧验证目标像素，而非仅凭人工看图或前一位 agent 的判断。
- 计划范围：先建立帧、目标、标签和预测的离线契约，保证真值不进入模型请求，按完整轨迹分组；运行本机采样与离线评测短测，再决定采集与训练规模。训练、稳定帧率和省 token 均未验证。

- 实际实现：新增 [perception 工具说明](deployment/perception/README.md) 与 `collect/dataset/predict/import_replay/evaluate/export_sft/audit`；代码未添加叙述性注释，研究说明集中在文档。仿真直接在独立进程内运行，SAM3、VLA、远程模型不启用；渲染时物理时间不推进，RGB/深度/实例掩码同向同帧。
- 采集迭代：`runs/perception_snapshots_20261203_v1` 先验 3 seeds、48 查询；`v2` 为 3 tasks×2 seeds、96 查询。发现同 seed 族的目标位置/掩码相同，后续把 split 从初态摘要加强为 BDDL 任务摘要，避免近重复 seed 跨组。早期负例名称有 `absent_` 提示答案，v3 改为普通 `coffee_mug_1`；旧产物保留且不用于 SFT 导出。
- 最终快照：[collection.json](runs/perception_snapshots_20261203_v3/collection.json)，10 个任务×2 seeds×2 相机，40 张独立 RGB、320 条查询，280 visible、40 absent；224 train、96 test，没有 validation。每回合仅 reset 后稳定 15 步，不做后续控制，不具备持有/滑脱/落稳时间窗标签。不是 320 张不同场景，也不是成熟训练集。
- 独立核验：新 t0/s0/agentview RGB 像素 SHA256 为 `d7f717361cc5d17fe47ff9e23a7b9e792f88d0fa1e871c8ff0e9d11c1f7dab09`，与历史模型输入一致。目标真值 bbox `[0.38671875,0.392578125,0.45703125,0.4892578125]`。历史三次响应经 [import provenance](runs/perception_historical_20261203/provenance.json) 导入并评分：[evaluation.json](runs/perception_historical_20261203/evaluation.json) 格式有效 2/3、选点命中 0/3、合规预测框 IoU 0。温度 1 的围栏响应严格拒绝。只有 1 图 3 次重放，不外推总体准确率；本次未额外调用 4B。
- 请求与 SFT：`runs/perception_requests_20261203/result.json` 对全部 320 样本 dry-run，真实请求 0；[SFT 导出结果](runs/perception_sft_20261203/result.json) 224 train 样本，测试组未导出，图片为本机绝对路径。未选训练器、未装训练栈、未开始训练。后续需额外任务族作 validation，并做外观/视角/遮挡扰动与动态轨迹，再接 Qwen processor/LoRA。
- 检查：9 项评测/真值隔离/错帧/缺失/分组泄漏/SFT 边界测试通过；Ruff 与 compileall 通过。新增 SFT 测试初次失败是 fixture 遗漏 visibility 字段，已补齐；一次 Ruff 发现长行，已修正后通过。首次搜索引用不存在的 card.py/目录通配符与 RPent/external 失败，已按真实路径定位，未据此修改外部依赖。全量标签审计见 [audit.json](runs/perception_snapshots_20261203_v3/audit.json)，oracle 是真值自检，不是模型成绩。
- 本轮限制与后续：没有 validation、近重复审查未完成、只有初态；故 `training_ready=false`。下一步优先动态数据采样与时序标注、补验证任务族和场景扰动，再复测精简 4B/通用基座。尚未证明稳定帧率、端到端成功率或成本收益。无训练/推理 GPU 被启动，本机采集进程正常退出。

## 2026-12-03：双 agent 分工与连续推进

- 用户将手动启动 B，会话 A 已写好详细工作包、独立源码/产物/资源范围和验收标准；不自动额外启动 agent。两线各自做完整工作包，常规调试与实验持续自主处理，跨范围通过各自 coordination 消息文件交接。
- A 继续动态轨迹与时序证据，B 负责远程 4B/精简完整交接/性能和固定样本基线。共享 v3 和 selection/manifest 接口冻结；B 只读 A 的感知评分器，A 不修改 B 的模型服务文件。

- A 已连续完成完整工作包：5 条真实轨迹（正常抓取/主动释放、低摩擦闭爪滑落、抓空、独立验证族、独立测试族），逐控制步采集＋同帧真值/机器人记录＋因果状态证据＋短窗 SFT＋全量审计。最终 [355 窗口](runs/A_temporal_windows_20261203_v2/result.json) 为 185 train / 79 validation / 91 test；[审计](runs/A_temporal_windows_20261203_v2/audit.json) 通过，仍非成熟训练集，未启动训练。详见 [A 研究记录](docs/research/A/maintence.md)。
- A 在过程中独立纠正了抓取下探预算不足、目标语言名/实例名混淆、负例类别别名、事件触发采样可能泄漏等问题；保留所有失败与旧版本。13 项时序＋10 项静态测试、Ruff、compileall 通过。本机仿真已退出，未操作 B 的远程资源。
- B 已完成精简 supplied-pixel 真实工具完整循环，证据 [result.json](runs/B_compact_20261203_r4/result.json)：1 Python＋1 finish、0 动作，数值报告与身份未验证说明完整；不代表自主识别成功。B 当前继续固定样本/性能实验，节点与资源动态状态以 [B status](coordination/B/status.md) 和 [B 记录](docs/research/B/maintence.md) 为准，A 不替 B 宣称实验已结束或 GPU 已释放。

## 2026-12-03：B交付汇总与A第二包

- B最终报告已完成：[报告](docs/research/B/report-20261203.md)。24固定查询（6图，18 visible/6 absent）×两温度；严格格式各21/24，可见选点命中8/18与4/18，缺失目标误报各2/6。真实定位48请求p50约8.918s，不能用要求输出OK的0.673s短测冒充定位速度。原始prompt仅文字7639token，完整长委派仍未复现；不能把此项直接归因于GRPO或视觉能力。B模型/会话/端口/隧道均结束，最终207显存2MiB，原始证据在B报告，A已只读复核。
- A独立复核：[48请求错误归类](runs/A_B_visual_review_20261203_v2/report.json)，低温除格式错误外主要是其他实例/背景选点；已对42张源图做对齐合成变换得到252文件/250独特像素图、1992目标查询，见 [增强数据审计](runs/A_perception_augmented_20261203_v1/audit.json)。这些是相关变换，不是独立场景。
- 时序标注v2修复接触中断后过早held的边界，旧labels.py/产物不改；5条轨迹重标到新目录，只有slip轨迹1个held帧改unknown，其余真实事件保留。新增反例测试，结果见[A记录](docs/research/A/maintence.md)。
- A准备有限工程LoRA试验：[预固定计划](runs/A_locator_pilot_plan_20261203_v1/plan.json)，128训练、16验证、16测试，最后8语言层rank8适配器、64优化步上限；视觉/base冻结、测试不作选模、原权重不修改。本阶段限定试验ready，不代表部署/成熟训练ready；独立training_a代码与新A会话，207启动前重新核验GPU空闲，不操作B或旧VLA。

## 2026-12-03：A第二包已实际训练与复核

- 完整结果：[A第二包报告](docs/research/A/report-20261203-package2.md)。64步真实LoRA与保存/reload流程通过，定位验收失败：32回答31 unknown，可见点命中仅1/15。正式结论不可部署、未证明省token；不把执行passed当能力passed。
- [配对复核](runs/A_locator_evaluation_20261203_r1_reviewed/summary.json)与[图](runs/A_locator_evaluation_20261203_r1_reviewed/pilot_review.png)保留before/after、全部查询、推理token和时延；loss前4条全为absence/unknown，统计范围已明确更正。原模型两份大权重训练后SHA仍不变，A作业/会话结束，GPU已交回B第二包；见[退出检查](runs/A_locator_20261203_r1_results/final_check.txt)。
- 标签v2重标/固定窗口v3、两条真值引导原生成功正例、RGB跟踪遮挡反例均已实测；各自边界与产物见[A研究历程](docs/research/A/maintence.md)。跟踪稳定不代表目标正确，真值脚本成功不算4B成绩。
- 下一版仅[准备](runs/A_locator_r2_prepared_20261203/plan.json)：更高visible比例、fresh goal/spatial评估族、全类loss/覆盖率门槛，尚未排GPU或训练。B继续第二包prompt/基座对照，A不触碰其进程/代码。

- A第二包收尾完成：适配器已取回并通过SHA与CPU100张量核验，见[产物清单](runs/A_locator_20261203_r1_results/artifact_manifest.json)。本包35项相关测试、Ruff/compileall通过，定位验收仍失败。B第二包继续；r2未排GPU、未训练，fresh未知类覆盖待补齐。

## 2026-12-03：0.10 token目标与A第三包

- [第三包报告](docs/research/A/report-20261203-package3.md)：真实本机固定task1/3配对，原版502088→精简44401 reported tokens，比例0.08843；原生成功均1/2、无成功回合退化，成功task3单独0.09054。尚未证明成功率提高，Codex内部retry不透明，严格验收未通过。无4B调用，收益不归因小模型。
- 新增完整模型账本、失败usage未知保留、同帧cache、上下文压缩、独立闭环入口与源码快照。保留quota中断/恢复与开发失败；本轮研发已知reported累计826138，另未知用量，不隐去研发成本。图与[完整结果](runs/A_efficiency_paired_20261203_v1/summary.json)可复核。
- r2准备：1024源图、text_image、三类验证/测试覆盖、全量loss与数据preflight，128/60/71；未训练，模型token/显存仍待确认。13efficiency＋4training＋3augment测试、相关Ruff/compileall通过，A进程已退出，不占B GPU。B最新状态为基座固定24查询运行中，A未提前汇总其未完成结果。

## 2026-12-03：4B＋agent的0.1延时目标

- [A第四包报告](docs/research/A/report-20261203-package4.md)：异步最新帧、过期/错帧拒绝、确定性表面与相对坐标、时延/质量联合验收；完成真实两种独立头训练。视觉分支＋头p50约46ms、完整4B单prefill＋头432ms，但test均0/51，拒绝部署/不接动作，未证明端到端十倍或现实世界识别。
- [数据覆盖复核](runs/A_fastvision_review_20261203_v1/coverage_gate.json)：test可见目标全无训练正例，validation33/45缺覆盖；跨场景已见类别也失败。已生成保持BDDL分组的下一采集族候选，尚未采集/新训练，不反改旧分数。21perception＋8training＋15efficiency测试、相关Ruff/compileall通过。
- B第二包完整对照：[报告](docs/research/B/report-20261203-package2.md)，基座与Coder可见命中均8/18，不能单因果归责GRPO。B第三包：[报告](docs/research/B/report-20261203-package3.md)，54请求36110token，节点解码占主要时间，full→compact模型阶段总比.16206但可见命中8/18→5/18，未保持质量、未达E2E10倍。
- A两小头已取回并SHA/CPU状态形状与有限值检查，原Coder两大权重完整SHA不变；[退出证据](runs/A_fastvision_review_20261203_v1/final_remote.txt)。两A作业自然退出，B独立收尾，未改旧VLA或其他agent进程。研究历程详见[A记录](docs/research/A/maintence.md)。

## 2026-12-04 第六包启动

A继续腕部/小目标/低分辨率可靠性，B接续独立审计与推理优化；[具体分工](docs/research/A/plan-20261204-package6.md)。原候选与全部历史结果保留，目前新训练/新测试尚未执行。


## 2026-12-04 B4交付与A第六包进行中

B独立复核与640/1024/1280/裁块对照完成，后三者均未改善，详见[B4报告](docs/research/B/report-20261204-package4.md)。A发现原多边形导出遗漏305个train/93个val微小可见实例，333万参数密集监督模型正在完成20轮；三条新位置布局1076配对RGB已冻结/传输SHA通过，未测试，详见[A第六包](docs/research/A/report-20261204-package6.md)。原YOLO候选与4B保持，未批准控制或声称90%/0.1延时普遍通过。


## 2026-12-04 第六包完整交付

新增333万参数密集像素模型已完成20轮和3布局1076图终态对照，低清命中92.67%略高于原91.37%，但腕部81.73%、不可见误报178/752且更慢，**拒绝替换原候选**。原图仍原YOLO较好；双视角补漏误报增多同样不采用。所有原预测/权重完整SHA、独立评分及失败图保留，GPU已释放。[A完整报告](docs/research/A/report-20261204-package6.md)、[研究过程](docs/research/A/maintence.md)、[独立验收](runs/A_reliability_20261204_review/acceptance.json)、[B4报告](docs/research/B/report-20261204-package4.md)。目标尚未完全达成，下一步为困难像素标签/可观测性核验、负例与遮挡建模和新任务族测试。

## 2026-12-04 第七包启动

用户调整为可见目标定位＋预抓取交VLA，不要求遮挡后的每帧像素定位。A实现路由/回放/仿真；B准备VLA服务与时延协议。[详细分工](docs/research/A/plan-20261204-package7.md)。历史分数保留，新分阶段验收单列；尚无本轮集成结果。


## 2026-12-04 第七包阶段进展

感知事件→agent工具分派→VLA接管代码与10测试完成；冻结真实轨迹交接前27/27目标命中仅离线。真实VLA-only开发任务已原生成功170步/34RPC，约225秒主要耗网络；远程定位2.64秒过期拒绝后转本机ONNX。实际hybrid与成对速度验证仍在进行。[进度报告](docs/research/A/report-20261204-package7.md)。


## 2026-12-04 第七包完整交付：感知通知agent、VLA接管

已真实跑通本机快速定位→agent事件→远程VLA精细操控。两个开发任务hybrid均原生成功，VLA-only成功1/2；双方成功的task0耗时99.985→75.312秒（.75323），task3基线预算失败而hybrid94.125秒成功，不据超时宣称成功加速比。疑似机械臂遮挡事件/幂等/迟到动作门控已实现，但实际两个回合都是目标可见的预抓取交接，未证明视觉遮挡分类器。0.1倍端到端与总体成功率提升仍未证明。

[完整报告](docs/research/A/report-20261204-package7.md)、[复跑接口](deployment/hybrid/README.md)、[原计划与全回合](runs/A_hybrid_20261204_paired_v1/plan.json)、[独立验收与图](runs/A_hybrid_20261204_review/summary.json)、[交接场景](runs/A_hybrid_20261204_figures/handoff_scenes.png)、[B7报告](docs/research/B/report-20261204-package7.md)。本机ONNX感知p50 .172s、同像素远程 .922s；51测试/23源码AST/Ruff/文档链接/整SHA通过。B完整账本195VLA请求，全部开发/失败保留。A/B服务、隧道、GPU已实际释放；端点示例当前不在线，下一轮重新检查启动。

## 2026-12-04 第八包启动

用户将重点明确为4B/agent延时与任务多样性，授权服务器同机仿真。A准备四套LIBERO任务筛查/观测与评分，B推进服务器EGL仿真及真实4B计时；不把第七包零4B调用归成4B收益。[分工](docs/research/A/plan-20261204-package8.md)。当前尚无新benchmark测试结果。


## 2026-12-04 第八包A：四套件10任务预检与4B输入已交付

[A阶段报告](docs/research/A/report-20261204-package8.md)：冻结10任务/20初始化，实际20/20 reset+双相机RGB-D+一步动作通过，物理每次推进.05s；40初态图支持类别174/174选点命中、目标类别32/32，仅静态开发覆盖，非任务成功/实例消歧/4B收益。CPU定位p50 .187s/p95 .203s。首次v1因中文路径解释器导致20次MuJoCo资源加载失败，v2英文入口全过，失败保留。9任务有历史暴露；修订首计划过宽dynamic标签，六任务实际仅静态回放。deployment/benchmarks新增清单/预检/观测白名单/审计/评分/画廊，8边界测试、8源码AST/Ruff、9文档链接与40图绑定通过。[最终检查](runs/A_benchmark_20261204_review_v1/final_validation.json)。B已读20条固定输入并冻结同SHA full/compact40次真实计时计划，先4B后EGL以免安装慢传阻塞；服务器仿真与4B本轮结果仍待B实际交付，A没有远程GPU/模型请求。本机预检进程已结束，无仿真后台任务。

## 2026-12-04 第八包：真实4B语义对照拒绝部署

B40/40真实请求已完成，A/B独立评分一致：full格式20/20、联合10/20；compact格式7/20、联合2/20，原正确8条丢失无新增正确。节点本地中位3.134→1.407s/总墙钟比.42169，首token .586/.591s基本不降；输出584→172但总token27176→27104（.99735），不算有效加速或.1总token达标。book内部名称评分问题在看输出前留修订并加第9测试，原标签/请求不改且实际分数未受影响。[A独立证据](runs/A_benchmark_20261204_semantic_review_v1/summary.json)、[阶段报告](docs/research/A/report-20261204-package8.md)。当前权重+提示/协议不通过，不归因所有4B或GRPO。B模型自然退出，服务器EGL仍在隔离离线依赖上传阶段，不能称已部署；A无远程占用。

- 第八包A追加复核：原4B日志明确fast-path缺依赖回退Torch（只记线索，不声称瓶颈占比）；输出前book别名修订、两项协议解析测试后共11测试，10源码AST/Ruff、15文档链接通过。[最终v2清单](runs/A_benchmark_20261204_review_v2/final_validation.json)，原v1检查保留。同输入配对审计无差异异常/无截断/流token一致，热19对总比.42906仍不通过质量门槛；[图](runs/A_benchmark_20261204_semantic_review_v1/quality_latency_tokens.png)。B离线依赖29/29与补包已上传SHA通过，正在处理实际sim导入缺依赖，A不改B环境或抢占GPU。

- 第八包提示审查更正：A复核发现compact首句空值none与后文use []冲突，A/B之前审查均遗漏。原输入、响应和分数保留；当前组合不部署，但不得将compact的10%全部归因模型或短协议本身。full50%不受该冲突影响。已通知B并补[报告](docs/research/A/report-20261204-package8.md)及[下一轮设计](docs/research/A/next-20261204-after-package8.md)。另提供可选matplotlib延迟导入补丁，git apply --check通过，未实际改external或B副本；B选择真实Linux wheel补齐路线。

## 2026-12-04 第八包服务器最小仿真已通过

B在207/PCI04完成真实object_swap/task0/seed0 reset、双256RGB/有限深度与一步动作；GL renderer RTX3090/NVIDIA595.84，sim time0→.05秒、EEF位置变化，native false。A已独立核对[原结果](runs/B8_sim_20261204_r2/result.json)。仅首场景资产齐全，不是10任务服务器全测、任务成功或同机4B/VLA闭环；reset15.279s/首次动作5.360s不当稳定FPS或网络加速证据。连接拒绝、pip代理、future、matplotlib失败和r1原记录全保留，未升级旧环境。采用真实Linux wheels，A可选延迟导入补丁未用。[B复跑入口](deployment/worker_b/B8-README.md)、[统一报告](docs/research/A/report-20261204-package8.md)。B在做最终资源probe，A无远程进程/占卡。

- 第八包最终资源收尾：A独立核对B远端16:33:40上海probe，207/PCI04已回1MiB/0%，无compute、B8进程或tmux；服务器两张RGB像素SHA/shape/std全一致，EEF变化.000228m、仿真推进.05秒。[独立终检](runs/A_benchmark_20261204_review_v2/server_and_docs_final.json)。A/B模型与仿真进程均已退出，隔离环境/资产和全部失败保留，下一次新job重查资源。[下一轮待执行设计](docs/research/A/next-20261204-after-package8.md)，无新模型训练或十倍收益声明。

## 2026-12-04 第九包启动

用户继续授权，B继续配合。[A/B详细分工](docs/research/A/plan-20261204-package9.md)：A修正语义优先级和观测压缩、开发对照与新任务评测；B现场资源核验、隔离快速后端和真实模型计时，不升级旧env。当前尚无第九包推理/训练结果。

## 2026-12-04 第九包阶段：新任务预检与原后端语义消融

12新任务/seed29 reset+双640RGB-D+一步动作12/12通过；支持类可见106/108、目标类别27/28，非实例身份/原生任务成功。与旧10scene无重叠，9任务有历史视觉暴露，漏检全保留。三条件60真实开发请求原完整/修正policy/压缩输入联合10/20、10/20、9/20；提前冻结新screen24两条件均3/12，不批准接动作。压缩有token收益但耗时小降且质量仍低；没有.1或训练成功声明。A逐项复核与B一致。[本轮报告](docs/research/A/report-20261204-package9.md)。职责收窄targets_only32在A看新screen输出前已冻结，后端partial FLA实际生成也在B独立进行，当前无新结果。A无远程GPU/模型占用，本机仿真/定位已结束。30A边界测试通过。

## 2026-12-04 第九包阶段：职责收窄与基础4B对照

Coder实体提取32真实请求＋固定规则agent：dev18/20=90%、新screen10/12=83.33%，总5213token，节点本地p50 1.046/1.279s；当前新组仍未>90，不接动作。基础Qwen3.5-4B同32/同原后端、显式共享模板/stop，A独立body/配置/PCI核验无异常，两模型原输出/token32/32全同，不证明换模型收益或GRPO因果。新增只读InstructionEntityCache＋5测试，32历史回放9hit/23miss、组合28/32不变，实际0新模型请求；不当在线省调用/十倍证据。partial冷60总墙钟比3.38～4.17且首条JIT时间截断，冷失败完整保留，最后缓存重放60仍在运行。[本轮报告](docs/research/A/report-20261204-package9.md)。A35测试/静态检查通过，无远程占卡，本机无仿真进程。

## 2026-12-04 第九包完整交付与资源收尾

[统一报告](docs/research/A/report-20261204-package9.md)、[B完整交付](docs/research/B/report-20261204-package9.md)。本轮268真实推理＝开发60+新screen24+FLA冷60+Coder/base实体各32+FLA缓存60，总265081输入+6314输出=271395token，usage缺失0、stream/suffix全匹配、1冷JIT无EOS截断完整保留。缓存FLA全量仍比原后端慢1.316～1.475倍，质量三条件均9/20，当前不部署。实体角色组合dev18/20、新screen10/12，显著低于完整路由开销但未达新组>90；base与Coder全部响应/token32/32一致，不支持直接换回基础权重。无训练、无完整机器人任务、无.1时延达标声明。36A测试/24源码AST/Ruff/22链接通过，[最终验收账本](runs/A_semantic_20261204_package9_review_final/validation.json)。17:21:37上海probe PCI04 1MiB/0%、无compute/B9/tmux，所有6job自然退出，本机A/B进程已核对退出、无GPU预留。旧环境/权重/失败/计划全保留。[下一步有限实体后训练方案](docs/research/A/next-20261204-posttraining.md)待执行，不算本轮训练成果。

## 2026-12-04 第十包启动

用户授权继续，要求更多样bench，B继续配合。[分工](docs/research/A/plan-20261204-package10.md)：A新增第二任务定义家族robosuite原生任务，冻结实体后训练数据与新评测；B实际LoRA小试验和原权重对照，不改旧env/权重、不再重复已失败FLA。当前无本轮训练或新bench运行结果。

## 2026-12-04 第十包阶段：第二任务家族与训练已实际运行

robosuite原生6任务＋LIBERO90 8任务，全部14/14真实reset/双640RGB-D/一步动作通过，28图SHA绑定全一致，每次推进.05sim秒；非完整任务成功，也非独立物理平台。原生cube/nut/frame/tool不在旧r2定位契约，新family不批准动作。合成实体数据train464/val54/test113已冻结，模板族/搬动物体短语分组、测试答案留A；首版唯一性失败空目录保留，v2实际数量如实记账。B在200/PCI1A已实际LoRA训练，固定100步末候选/原模型不改；模型结果仍待交付。A45边界测试/31源码AST/Ruff/8链接检查通过，[阶段报告](docs/research/A/report-20261204-package10.md)、[数据预审](runs/A_entity_20261204_package10_audit/data_and_preflight.json)。追加旧32仅历史回归，val54/test113/新bench20/回归32分组比较，不据已看test选权重。

## 2026-12-04 第十包完整交付：多样任务与真实实体后训练

14/14实际环境预检通过（robosuite原生6＋LIBERO90 8），不是完整任务成功。完成100步语言LoRA、固定末候选与438真实推理，A/B逐条独立valid/correct、完整usage一致。新合成test71/113→110/113（97.35%，39新增0丢失），新任务描述15/20→17/20（85%，原生9/12、LIBERO90 8/8），历史28/32→32/32；stack/工具装配仍失败，不批准接新任务动作。总推理token71915，训练64836处理/3496监督token另计；同2080Ti推理略慢、总token基本不变，0.1未达。adapter完整15.27MB整SHA/100张量/有限值已核验，原环境/权重/失败保留。18:31:26上海probe200/PCI1A 1MiB/0%，无compute/tmux/B10进程，所有job自然退出。[统一报告](docs/research/A/report-20261204-package10.md)、[A独立全量评分](runs/A_entity_20261204_package10_final_review/summary.json)、[比较图](runs/A_entity_20261204_package10_figures/quality_latency_tokens.png)、[B交付](docs/research/B/report-20261204-package10.md)。

- 第十包最终检查：A48测试（44benchmark＋4数据）、36源码AST/Ruff、文档链接/工件完整性通过，所有源文件SHA与日志保存在[最终检查](runs/A_entity_20261204_package10_review_final/validation.json)。[下一轮详细分工](docs/research/A/next-20261204-after-package10.md)已写，尚未执行新训练/推理/控制。

## 2026-12-04 第十一包启动

用户继续授权、B已启动。[详细分工](docs/research/A/plan-20261204-package11.md)：A补角色交换/支撑物/多阶段监督与新评测，B继续B10 adapter固定100步并独立测LoRA合并开销，不重复FLA。当前无本轮新结果，旧任务分数/环境/候选保留，新家族不接动作。

- 第十一包阶段：v3数据400/32/64/24已冻结、253独立eval输入已交；首两生成唯一性耗尽失败目录空保留。A独立核验八role family各25、200回放行/训练包整SHA、模型输入不含测试答案和B的8份源码/两计划SHA。EntitySession非阻塞只读接口＋3边界测试完成，尚未接真实模型/控制。A当前58测试/44源码AST/Ruff/文档链接通过，[阶段检查](runs/A_entity_20261204_package11_review_v1/validation.json)。B200/PCI1A实际继续训练约40/100步，训练/新评测/合并结果仍待交付；不提前称90%或加速。

## 2026-12-04 第十一包完整交付：继续训练拒绝，合并小幅收益

完成固定100步warm-start和634真实推理，A/B逐条valid/correct与完整usage全部一致。新test41/64→39/64、新改写18/24→17/24、旧合成110/113→108/113、旧bench17/20→15/20、旧实体32/32不变，独立253输入0新增7丢失；val29/32→27/32。B11拒绝替换，旧B10保留研究；B10对新test本身仅64.06%，不批准新类别控制。修饰词/支撑物/多阶段泛化仍未解决。

固定B10旧32独立合并对照raw/IDs32/32全同、旧profile双方32/32（严格25/32），模型24.304→22.393秒（.92135），总token均5215；CPU合并45.821s、加载70.035s、试验切换19.865s另计，无完整merged导出/服务/E2E十倍声明。完整账本634请求99300+5381=104681token，异常/缺失/截断/stream/EOS差异全0；训练65843处理/3348监督另计。19:38:06上海probe200/PCI1A 1MiB/0%，无compute/tmux/B11进程，三个job自然退出，本机A/B任务进程均结束。58A测试/46AST/Ruff/文档链接通过，旧环境/权重/失败全部保留。

[统一报告](docs/research/A/report-20261204-package11.md)、[独立总账与A/B一致性](runs/A_entity_20261204_package11_audit/accounting_and_agreement.json)、[最终验证](runs/A_entity_20261204_package11_review_final_v2/validation.json)、[B交付](docs/research/B/report-20261204-package11.md)、[下一轮详细分工](docs/research/A/next-20261204-after-package11.md)。异步EntitySession已有只读接口/边界测试，尚未接真实模型服务，未称在线省调用。下一轮方案尚未执行、不预留GPU。

## 2026-12-05：ICML 2027 投稿可行性审查（进行中）

- 负责范围：只读核查上游贡献、本地方法源码、原始实验与评测边界，形成 docs/research/icml2027/ 下的投稿分析和研究路线；不启动训练、远程模型或代理，不修改现有实验/代码。
- 状态：已阅读工作区/任务规则、简记和最新第十一包；正在独立核验关键结果与公开来源。已有 A/B 历史分工仅作背景，不自动启动其他 agent。


### 2026-12-05 审查完成与合作关系更正

- 用户确认：实际参与三人、GPU 充足、有真实机械臂；arXiv:2610.01939 不是本实验室论文。最终按外部前作处理，不将其 700 实例/GRPO/系列成果计为本团队新增贡献，先前对合作关系的临时推断不再适用。
- 交付：[投稿审查与路线](docs/research/icml2027/submission-strategy.zh-CN.md)、[独立证据核验](docs/research/icml2027/evidence-audit-20261205.json)。读取用户指定目录六篇 PDF 的相关内容及保存的记忆网页，比较 AoG、X-Harness、Auriga、RoboEvo²、Robo-MOPD 与 RSI 综述；另核验 23 个公开页面，读取 PyRUA-Lean 方法、实验和限制原文，存档均在新文档目录。
- 独立核验：解析 B11 原始 506 响应中三个严格评分组，复得 41→39/64、18→17/24、110→108/113；其余别名组未独立重算。hybrid/token 仅从既有 summary 重算算术，未重演。历史 hybrid 源码快照包含第 110 行仿真 inventory 访问，GPT/4B 调用为零，报告均明确说明。
- 方案：延迟条件下学习介入净收益，而非把通用事件触发/恢复视为新贡献；先做可证伪验证，再开展公平强基线、跨任务与实机评测。新颖性、有效性及录用前景均未证明；没有新训练/模型/仿真或远程操作，未启动其他 agent。
- 验证：核验脚本完整执行，Ruff check/format 通过；报告 18 个链接中的本地目标存在，四个 JSON 来源/证据存档可解析，9 个输入工件 SHA 一致。首次页面查询因 GBK 输出失败，改 UTF-8 后成功；首次脚本 lint/格式已修复；一次截断管道产生非零退出，完整捕获重跑通过；维护记录初次补丁因上下文错误未写入，检查后追加。PDF 库仅发弃用提示。
- 详细记录见 [maintenance.md](maintenance.md)。未改模型、预测、历史实验和 global.md，未将研究设想写为经验规律。

## 2026-12-05：新增 harness/VLA 论文调研（进行中）

- 负责范围：核对用户参考目录新增论文，阅读与学习型调度、延迟、执行反馈和小模型相关的方法及实验，更新 ICML 候选方向的重合判断；产物仅写入 docs/research/icml2027/，保留上一轮报告与来源存档。
- 当前状态：发现 8 篇新 PDF；不启动模型、仿真、远程/GPU 或其他 agent。

### 新增八篇论文调研完成

- 交付：[逐篇调研与选题修订](docs/research/icml2027/literature-update-20261205.zh-CN.md)。在上一轮报告开头追加更新链接与适用限制，保留当时结论及证据，没有重写历史。
- 范围：参考目录 14 篇 PDF，按内容 SHA 确认新增 8 篇共 219 页；提取全文，重点核读方法、实验、协议与限制，没有声称逐页审完全部附录。核对七篇对应 arXiv 版本、ThriftyDAgger，以及项目主页/仓库/README，共 22 个公开请求成功；HexaShell 仅确认本地手稿与官网，不推断公开版本或评审状态。
- 主要更新：RA-RT 已直接覆盖学习型异步调度/延迟对齐 DAgger/本地学生；FastHarness 覆盖经验可靠性检查；Body and Soul 已定义保留率、救回率与干预损害；CaPtain 已有 4B SFT/RL 和训练期物理 critic。宽泛调度建议不再单独成立，窄版延迟条件介入净收益与信息价值学习仍待检索验证，不作为已证明创新。
- 口径核查：区分 RA-RT 重置重试/单初态与无笔记对照、CaPtain host/strict 及 GAE 对感知信用、HexaShell 有无技能和评测回合集差异、ForceHarness PDF 与新留出 seed 成绩、uni-robot-agent 单次流水线与实机深度权限；未直接横比异权限的排行榜数值。
- 证据与检查：[清单](docs/research/icml2027/paper-inventory-20261205-v2.json)、[逐页文本](docs/research/icml2027/new-paper-extracts-20261205-v1.json)、[26 个原文定位点](docs/research/icml2027/new-paper-evidence-20261205-v1.json)、[检查结果](docs/research/icml2027/literature-validation-20261205-v1.json)。14 个原 PDF SHA 全通过，5 个新存档可解析，两份报告共 39 个链接的本地目标有效；新证据脚本执行、AST、Ruff/format 通过。
- 过程修正：首次提取的排版排序混合栏位，改用 PDF 原始文字顺序；初次证据定位因跨行连字符漏配两处，缩短检索片段后 26 点均实际命中，未改原文。脚本格式修正后检查通过。
- 限制：没有运行外部仓库、模型、仿真、GPU 或机器人，没有复现实验和证明新颖性，没有自动启动其他 agent。global.md 不写入文献推断。详细记录见 maintenance.md。

## 2026-12-05：本地执行 RUA 与 A/B 工作计划（编制中）

- 最新资源更正：用户明确目前没有实机、GPU 不多，可按需要向老师申请。覆盖此前“算力充足且有可用实机”的资源前提，旧记录保留历史，不据其启动实验。
- 负责范围：编制资源受限的分阶段研究计划、A 在线执行与 B 离线技能工作包、接口草案；写入 docs/research/icml2027/，不覆盖已有 A/B 状态和未完成工作。
- 状态：本轮只准备可直接交付给用户现有 A/B 的任务文件，不额外创建 agent、不启动训练/仿真/远程服务或实机。

### 本地执行 RUA 与 A/B 计划完成

- 最新资源：用户更正目前没有实机、GPU 有限，可按需求申请；已在原投稿报告开头明确追加资源更新，旧假设仅保留历史。新计划不以实机或大规模训练作为开工前提。
- 交付：[总计划](docs/research/icml2027/local-rua-ab-plan.zh-CN.md)、[A 工作包](docs/research/icml2027/local-rua-agent-a.zh-CN.md)、[B 工作包](docs/research/icml2027/local-rua-agent-b.zh-CN.md)、[接口草案](docs/research/icml2027/local-rua-contract-example.v0.json)。A 负责本地执行/观测/验证，B 负责开发历史提炼与候选技能/服务，总控冻结公共接口与独立评测；当前只是待执行分工。
- 技术范围：区分初始一次远程规划、零在线大模型与包括 VLA 的严格执行侧部署；候选代码通过前置条件/监测/恢复/回归后发布不可变版本。首轮冻结模型，对比精简远程、固定模板、普通程序与带条件程序，不把零 token 自动等同系统收益。
- 排期：0–2 天接口和资源画像、3–7 天最小配对比较、8–14 天新布局/新组合/异常机制验证。之后依据实际显存/时间提出卡时申请，仿真有增量后申请短时实机窗口；目前无资源预留。
- 验证：[文档与 JSON 检查](docs/research/icml2027/local-rua-plan-validation-20261205.json)记录四份文档共 30 个链接的本地目标、接口 JSON 可解析和未准入状态、五文件 SHA。首次校验中文字符串断言未通过，改为检查结构/链接并人工重读资源段，最终检查通过；没有由此改动实验或原始文献。
- 本轮未做：未向现有 A/B 发任务、未额外创建 agent、未启动模型/训练/仿真/远程/实机，没有写入旧 A/B 状态和 global.md。可将任务文件直接交用户现有会话执行。

## 2026-12-05：新增论文批次与本地 RUA 选题复核（进行中）

- 用户所称“论文”根文件夹不存在；工作区搜索发现相关新增资料在 harnessvla paper/_new_2026-12-05/，含两批索引与多篇 PDF，按此关联目录开展阅读。
- 范围：按 SHA 去重、实际提取摘要/方法/评测，重点核查离线技能、阶段契约、本地小模型、恢复和证据复用的直接前作；产物在 docs/research/icml2027/ 新文件，不覆盖 A/B 的实现或状态。
- 本轮不自动创建 agent、不启动训练/仿真/远程 GPU；当前无实机和 GPU 有限的最新资源前提保持。

### 新增批次与选题复核完成

- 实际目录：harnessvla paper/_new_2026-12-05/，80 PDF，其中5份内容SHA与前轮原文件重复，75份此前未索引。全量提取文本/首页/可识别摘要筛查；重点20篇共359页，核读相关方法与实验，未声称逐页读完359页或全量80篇。
- 交付：[第三轮调研与修订](docs/research/icml2027/batch3-research-revision.zh-CN.md)、80文件清单、重点20逐页文字、20个对应arXiv版本页面、40点证据定位和batch3-validation。已在原投稿报告、A/B总计划和两任务文件顶部追加研究适用更新，旧正文保留。
- 重要更正：Compile Once, Run Cheap直接覆盖离线强作者/冻结技能/廉价caller，SCAR覆盖typed receipts与新鲜状态/保留进展，LOGIV覆盖依赖验证和局部修复，ForkCast直接比较COMMIT/REOBSERVE/REPLAN。此前宽泛技能/契约/反事实介入叙事不再作为未经研究的空白。
- 新候选仅为待验证：固定技能/执行器，研究以小模型可判定的证据依赖检查技能适用性、动作后证据失效及重新观察/拒绝的开销。ReflexMem、LOGIV、RoC、Pass-Critic已有相近机制，不能据本轮认定原创。建议三天配对判别实验，未执行/未派发给A/B。
- 口径核查：Fast-RUA主27B与4B/9B SFT对照、650GPU-hours RL与总成本、训练学习曲线与独立测试；Compile Once的继承/选择对照；RegHarness reset/replay；SCAR重启/人工指导；LOGIV逻辑验证不保证感知；ForkCast构造观测候选的探测权限；ActiveMoMa无可恢复只对候选集与预算成立。索引评价不当原文事实。
- 验证：80源PDF整SHA、20 arXiv版本页面HTTP200与标题、40文本片段逐页定位、5文档46链接本地目标和9工件SHA留档通过。初次“论文”根路径不存在后rg定位真实目录；两处证据探针跨行连字符不匹配已缩短检索实际通过，原PDF未改。
- 限制：没有下载重复PDF冒充新下载，没有运行外部代码/模型/训练/仿真/远程GPU/实机，没有新agent或向现有A/B发送任务。资源仍为无实机/GPU有限；global.md不写入未验证文献假设。

## 2026-12-08：接纳 A/B 反馈并重规划（完成）

- 用户要求依据 A/B 反馈继续研究规划。已核查 coordination/A|B status、requests，以及 A/B 第十一包报告与项目新增论文清单；现存 A/B 状态最后更新于 2026-12-04，未找到此后的新反馈/运行结果。因此本轮把已完成实测作为历史反馈综合，不虚构他们对新方向的认可。
- 当前资源前提仍是 2026-12-05用户最新更正：无可用实机、GPU有限，可申请。禁止按此前最早的“有实机/算力充足”说法排任务。
- 计划重点：吸收 A 线定位身份/场景/动态失效边界，B 线4B实体解析回退/压缩质量回退、服务延迟和调用成本；结合第三批文献重新判断研究主张。仅文档与小规模可证伪计划，不启动训练、仿真、远程或实机。

### A/B 实测综合与候选收敛（完成）

- 进一步核查 A/B 报告、ICML 文献报告、文件更新时间及 agent 状态；没有找到 2026-12-04 后 A/B 针对该选题的反馈或运行结果。因此明确按“历史实测综合”表述，不虚构 A/B 对新研究问题的认可。
- 新增 [A/B 实测反馈与研究路线收敛](docs/research/icml2027/ab-feedback-synthesis-20261208.zh-CN.md)：纠正“已有工作离线测试代码、我们用两个在线模型”这一差异概括；汇总 A 动态视觉/动作结果边界与 B 实体 LoRA/服务延迟/token 实测；提出冻结系统下的延迟条件介入价值选择作为高风险候选，并给出近期方法重叠、可证伪对照、停止规则与 A/B 任务草案。
- 计划规模 30–50 个匹配状态只用于低成本判别，不作为正式统计结论。当前无可用实机、GPU 有限；本轮没有发消息给 A/B、启动代理、训练、仿真、远程服务或 GPU 作业，也没有修改代码、模型或实验数据。
- 验证范围为已读本地文档与记录；本轮仅增加研究文档和维护记录，没有运行实验或测试，也没有宣称候选方向新颖、有效或可录用。

### 接收 A/B 独立评审后的修订

- 用户要求接纳 A/B 反馈后，分别委托现有 A、B 会话只读评审；两方均未运行代码或实验。A 认为现有日志只能提供失效类型/延迟，需从匹配快照实际执行分支；B 指出没有已校准的不确定性信号，并要求分支重复 rollout、同一后续控制器与物理推进、独立/交叉拟合 oracle、任务/布局族切分和更强规则基线。
- 据此修订 [综合计划](docs/research/icml2027/ab-feedback-synthesis-20261208.zh-CN.md)：新增系统架构边界和 A/B 评审段，将“价值模型”推迟到日志可观测性、无泄漏快照/队列分叉及简单规则剩余空间均通过后；补充 FastHarness/ForkCast/LOGIV 等对照和明确停止条件。
- A/B 评审是意见而非新实验数据；当前无实机、GPU 有限。本次仍无仿真、训练、模型服务、远程/GPU 或实机运行，也未修改代码/模型/实验记录。候选新颖性与有效性仍未知。

### A/B 指标化任务分配（文档阶段完成）

- 用户要求把任务细化到可核验指标。新增 [首轮任务单](docs/research/icml2027/first-experiment-task-assignments-20261208.zh-CN.md)，明确当前 B 遥测审计和 A 静态快照审计现状、A/B 的具体只读交付、覆盖率公式、策略/成本指标、Gate 0 门槛及未来 pilot 的候选规模。
- 已给 A、B 分别派发文档任务：A 写快照状态字段、合法 checkpoint 与 replay 验收/估时模板；B 写字段级遥测 schema、策略合法输入/成本和覆盖表。两项均禁止仿真、GPU、模型请求、隐藏标签及源码/历史数据修改。
- A/B 文档交付已收到并检查：A `docs/research/A/local_rua/metrics-gate0-20261208.md`；B `docs/research/B/local_rua/metrics-schema-20261208.md`。综合任务单已加入回执与交叉链接。链接检查初次发现综合文档中 B audit JSON 相对路径多退一级，已修正；没有实验检查。
- 任务单拟定后续 3 个 checkpoint×10 次 replay 与 6 个状态×4 分支×3 seed（72 rollout）仅作经审批后的先导设计，不是当前授权或实验结果。现阶段 Gate 0 仍未通过，任何实机运行需后续另行审查。

## 2026-12-08 ICML2027本地RUA计划复核与A/B首阶段协调

按用户要求阅读C制定的local-rua-agent-A/B任务与ab-feedback-synthesis，主会话独立复核后写[详细评审](docs/research/icml2027/main-review-20261208.zh-CN.md)，通过coordination/C、A、B requests共享反馈与审计任务。首阶段收窄为只读日志/模型信号/snapshot分叉审计，不先实现技能、不训练、不启动GPU或长仿真。

静态代码核查发现历史hybrid `run_episode.py` 用`objects_dict`筛唯一目标且用native `simulation.success`在线终止动作，故旧hybrid成绩不能描述为完整无隐藏inventory决策；旧日志缺每次VLA完整输入状态及未执行动作，不能充当反事实分支标签。MuJoCo wrapper虽有flat get/set state，项目无完整controller/RNG/队列/物理时钟恢复与同checkpoint重复回放验证；同步VLA RPC期间sim暂停，未测延迟中物理世界变化。证据runs/A_local_rua_plan_audit_20261208/evidence.json及源码SHA。未运行仿真/GPU/模型。

本会话没有A/B/C实时agent消息工具，分工/反馈已写共享coordination文件；后续看其回复前不派新模型作业。原hybrid源码/runs未改，旧指标保留原范围。

- 2026-12-08继续主会话总控工作：复核B第一包observed_visual_pregrasp候选。其13 CPU synthetic验证proposal依赖几何和guard，0仿真/模型/动作；三种policy目前仍同位置输出，dependency版本也每waypoint依赖当前RGB-D，无实测视觉/服务调用节省。保留为未admitted程序基线，不接A runtime。
- 新建[首轮判别协议草案](docs/research/icml2027/first-experiment-protocol-20261208.zh-CN.md)与[Gate审计模板](deployment/local_rua/evaluation/gate_audit_template.v0.json)，明确G0完整快照/队列/观测绑定及replay等价，G1等待时物理世界是否推进，分支/强基线/主指标/oracle边界。当前未冻结实验、未运行仿真/GPU/模型。反馈和任务分界已更新C/A/B coordination。

- 2026-12-08后续：B完成旧日志只读审计，15/15图像SHA重算相符，但decision不自带图像摘要/EEF、VLA原始双图/state/chunk和队列取消字段缺失、conf未校准。证据docs/research/B/local_rua/audit-20261208.md、runs/B_local_rua_audit_20261208/telemetry_audit.json；零新推理/GPU/仿真。主评测协议已标历史telemetry gate不通过、A中期snapshot/replay gate待审，继续收敛为只读审计阶段。

- 2026-12-08：补齐旧paired运行实际服务拓扑字段。`runs/A_local_rua_plan_audit_20261208/evidence.json`新增`historical_actual_topology`，注明18847是runner默认端口而非本次locator RPC；B审计确认15/15感知行来自本地ONNX CPU、rpc_s=0，checkpoint SHA与artifact一致；VLA配置为localhost转发18929。证据见`runs/B_local_rua_audit_20261208/telemetry_audit.json`、`runs/A_hybrid_20261204_onnx/artifact.json`及paired plan。A快照/RNG/队列/恢复重放审计尚未交付，本轮未运行模型/仿真/GPU。

- 2026-12-08主会话：修正此前提到已写入、但实际缺失的`historical_actual_topology`机器字段；记录实际ONNX CPU拓扑（15/15行、rpc=0、SHA匹配）与VLA转发端口18929，18847仅为runner默认locator地址。已核对B telemetry audit、ONNX artifact与paired plan。协调记录补问A对snapshot/RNG/controller/postprocess/clock/队列/重复replay各项的源码覆盖及实证状态。JSON结构/一致性复核待本轮完成；Gate 0仍不通过，未运行模型/GPU/仿真。
- 校验完成：`evidence.json`与B遥测JSON均可解析；跨文件核对15条记录、0次locator RPC、ONNX SHA与VLA endpoint一致。Gate 0仍待A实际snapshot/replay审计，不把静态字段核对写成恢复验证通过。
- 2026-12-08 主会话回补：完成`historical_actual_topology`的JSON解析与B遥测交叉校验（15行、0 locator RPC、ONNX SHA及VLA endpoint一致）。Gate 0仍未通过；等待A提供快照/恢复/replay审计结果。详见协调记录与[evidence.json](runs/A_local_rua_plan_audit_20261208/evidence.json)。
- B 独立复核拓扑机器证据：`evidence.json`的ONNX SHA同时匹配B遥测和`artifact.json`的manifest；两episode共15条感知请求均标记`local_onnx_cpu`，paired计划和遥测的VLA地址均为localhost:18929。18847是runner locator默认值，不构成本次RPC证据，遥测locator rpc=0。检查相关ICML研究文档和B报告未发现其余误述。只读核查，没有评分标签、模型/GPU/仿真；不能由此推断远端服务的运行状态。记录：coordination/B/requests.md。
- 2026-12-08主会话新增源码静态覆盖审计`docs/research/icml2027/snapshot-static-audit-20261208.zh-CN.md`，分别列出MuJoCo state、restore副作用、RNG、controller、episode字段、router、VLA chunk消费、RPC/物理推进、时钟/观测与历史遥测缺口。核对来源为`deployment/hybrid/{simulation.py,run_episode.py,routing.py,execution.py}`及LIBERO-PRO `env_wrapper.py`。只读检查，无新运行；A仍需报告snapshot/RNG/controller/postprocess/队列/replay等价实际覆盖，Gate 0不变。
- 本轮完成并存档Gate 0静态快照审计：[说明](docs/research/icml2027/snapshot-static-audit-20261208.zh-CN.md)、[机器记录](runs/A_local_rua_plan_audit_20261208/static_snapshot_audit.json)。6个检查源码均记录SHA256。JSON解析与文档本地链接检查通过；未运行仿真/模型/GPU。审计结论限于静态源码覆盖，所有replay检查仍标`not_run`，Gate 0等待A的实际快照与恢复回放审计。
- B第二轮只读反向复核指出底层robosuite `MjSimState.flatten()`包含`time,qpos,qvel`。主会话独立查看当前安装的`binding_utils.py`第219-247、1169-1181行并确认后，已更正源码审计与机器JSON：MuJoCo `data.time`随flat state，但项目无组合checkpoint；墙钟deadline、LocalSimulation步数/状态、router monotonic TTL、controller/chunk仍需独立处置。另将“恢复副作用”收窄为调用success checker/postprocess/observable刷新，等价性未测，不断言其必然改变状态；补入obs/trajectory及close时写盘缺口。依赖源码SHA=`c8463cdd...f32f480`。尚未运行仿真，replay仍not_run。
- 2026-12-08 A线独立只读复核Gate 0静态快照审计，新增`docs/research/A/local_rua/gate0-independent-review-20261208.zh-CN.md`。补充flat state仅time/qpos/qvel（不等于完整MjData）、LIBERO `_post_process()`会调用tracked object-state update但幂等性未知、restore返回新obs需调用方赋值、chunk/trajectory延迟写盘及崩溃恢复缺口。未运行仿真/模型/GPU；所有replay仍not_run，Gate 0不通过。
- A/B独立复核收敛后的机器清单现有8个源码SHA（hybrid 5项、LIBERO 2项、robosuite binding 1项），并包含 tracked object-state 源文件共8项；全部核验通过。文档/协议已明确flat state不是完整MjData、tracking update幂等性未知、恢复需更新obs、动作/轨迹写盘延迟。协议和静态机器审计JSON可解析，本地链接通过。Gate 0仍not_passed，实际restore/replay一项未跑。
- 按用户指示主会话与B继续首轮任务单收尾。新增主会话综合验收表至`docs/research/icml2027/first-experiment-task-assignments-20261208.zh-CN.md`，逐项给出A静态覆盖/安全边界/未测成本、B schema/合法特征、G0/G1及运行权限。更新机器协议JSON：A静态审计complete但restore/replay not_run，G0仍未通过，权限保持false。无实验/模型/GPU运行。
- 按用户指令承接C的B线任务，完成首轮遥测schema/coverage交付复核并新增未实现的机器可读schema `deployment/local_rua/evaluation/telemetry_schema.v0.json`，由`docs/research/B/local_rua/metrics-schema-20261208.md`链接。覆盖字段来源/时钟/消费时可用性/当前缺项、四策略依赖与成本、共同ID、scorer-only分隔、队列与阶段成本字段、coverage门槛。验证：JSON解析及policy/scorer隔离/gate status断言通过，B文档本地链接通过。未运行模型/GPU/仿真/动作，未读隐藏标签。状态仅为文档提案，不表示runtime已实现；待主会话综合冻结与C回报。
- 对A/B静态机器审计做合并后复核：依据当前robosuite `Observable.update(force=True)`源码，强制刷新会更新timer/cache/sample状态并调用delayer；仅当配置随机delayer时可能消耗RNG，不能无条件表述成“会推进随机流”。已把条件和源码范围写入主静态报告；机器审计现含13项源码SHA。另需B复核telemetry JSON中 sentinel 和 parent ID 的语义；未实现runtime。
- 按主会话独立审查意见修正B遥测机器schema的可选关联语义：`request_id_or_no_request`与`robot_state_id_or_not_applicable`不再混合状态与外键；改为单独状态字段、nullable实际ID和条件`parent_id_rules`，runtime `parent_ids`仅纳入真实关联ID。同步metrics-schema文档说明。JSON和FK条件断言、B文档链接通过；首次校验脚本因取错状态枚举嵌套属性报断言失败，修正后检查通过。未运行runtime/model/GPU/sim。
- B字段schema关闭状态已复核：新增machine-readable契约，修正可选ID哨兵不能作parent ID；请求/观测/后动作观测分别用status字段＋nullable id，parent ids只允许实际记录。该协议尚未实施。综合任务单将B项标为完成，G0保持未通过。B指出的剩余运行问题不再归入文档交付：replay容差/噪声只能通过以后获批运行测得。
- C 首轮 A/B 任务单主会话最终收敛：A 文档/源码静态覆盖与独立复核完成，B 字段矩阵、四策略许可输入与成本、成本账本/coverage、scorer隔离及机器schema均完成。主会话独立发现并由B修正可选外键状态哨兵语义，确保 `parent_ids` 仅含真实存在的ID。更新文件：任务单综合验收表、首轮机器协议状态、A static snapshot audit状态表/安全点/未来资源草案；没有运行模型、GPU、仿真或新动作。验证：6份JSON解析与schema隔离/条件FK检查通过；4份主要文档本地链接通过；13项源码SHA通过。Gate 0仍未通过，恢复/replay未运行；未来30次replay与72 branch数量只是条件性草案，walltime/磁盘/GPU需求未测，不构成授权。
- B按A独立复核收窄Gate 0源码审计：flat MjSimState含`time/qpos/qvel`，但项目组合checkpoint缺失；恢复helper会调用success checker但丢弃返回值，等价性未知，调用方需更新`LocalSimulation.obs`。追加steps/max_steps/success/obs/trajectory与close时写盘边界，并限定RNG、observable与tracked object-state措辞。更新B审计报告、源码清单生成器和机器JSON；重跑静态清单生成器，16个被审源码SHA可复现。无环境、模型、GPU或分支回放；Gate 0仍未通过。记录：[B审计](docs/research/B/local_rua/audit-20261208.md)、[机器表](runs/B_local_rua_audit_20261208/snapshot_source_audit.json)。
- B只读交叉核对A flat9 partial restore smoke的机器摘要与报告，确认8动作固定回放、helper边界clock/observable差异、相机逐步SHA分数均一致；结果只支持组合helper路径差异，不区分子调用或泛化噪声。发现运行记录中的探针脚本SHA与当前同路径源码不一致（其余四项来源哈希一致），已交A归档精确运行版本。更新B研究报告及coordination/B；未运行仿真/GPU/模型。Gate 0完整checkpoint/replay仍未通过。[A结果](runs/A_snapshot_replay_probe_20261208_flat9/report.json)。
- B staged4 复核补充：逐项重新比对 NPZ 944 arrays，差分72/0/1/0/0/54/0与正确summary一致。发现旧analyzer分组漏统计标量`project_state`，其分组和为71，已记录在B审计和交接中；运行probe SHA与活动文件不同，建议存运行脚本副本。结果限单task/seed；仅文件处理，Gate 0不变。
- B只读复核A candidate4：两个选定恢复bundle在object_swap task0三个seed各10次固定8动作上均完整精确匹配；汇总/子报告及当前源码SHA一致。动作只含零位姿增量和固定夹爪指令，重复共享同seed参考与bundle，不能当独立样本或一般性controller必要性证据。candidate4范围为3 seed×2臂×10，超出当前机器协议记录的one task/seed短probe范围，已请A先核对权限记录再继续运行。未新增仿真。[摘要](runs/A_snapshot_replay_probe_20261208_candidate4_summary.json)。
- B按A最新请求对获用户授权的moving replay演示做独立文件核验：新增`deployment/local_rua/offline/audit_moving_demo.py`及`runs/B_local_rua_audit_20261208/moving_demo_review.json`。SHA绑定的历史truth-guided动作563条与实跑baseline逐条相符（478含非零平移）；step204 checkpoint干扰后，三条359步续段的ctrl/EEF/物体评分收据/RGB/depth digest与baseline精确匹配，错误摘要状态最大差0。任务最终native success true但属于历史真值动作回放，不是自主策略成绩；同seed同checkpoint三次非独立重复，Gate 0仍false。三个运行源码副本与report SHA一致；只核验既有产物，无新仿真/GPU/模型。Ruff/format通过。[A原报告](runs/A_moving_sim_20261208_v1/report.json)、[B复核](runs/B_local_rua_audit_20261208/moving_demo_review.json)。
- B线只读技术审查：为单本地固定动作checkpoint/replay整理保存对象、post-step安全点、restore顺序草案、单checkpoint smoke与3×10后续验收规模、主要停止风险；详情追加在`coordination/B/requests.md`。依据A/B静态源码清单与本机安装MuJoCo state enum；未改源码/文档、未实例化环境/运行仿真/模型/GPU。资源耗时和磁盘仍未测，不给虚构估值。供主会话决定是否另行申请真实checkpoint验证。
- 2026-12-08 Gate 0 首个本地固定动作探针：新增`deployment/hybrid/snapshot_replay_probe.py`，通过task0/seed0、8个固定动作比较一段baseline与flat-state restore后重放；无VLA/GPU/selector。首轮因robosuite中文路径丢失STL路径失败，后在该probe进程内切换`robosuite.models.assets_root`为D:/RUA_Local英文联接加载；另一轮动作完成但报告JSON序列化失败；脚本修正并补充像素/observable度量后最终结果在`runs/A_snapshot_replay_probe_20261208_flat5/report.json`，耗时8.375s、输出120607B。每步MuJoCo time/qpos/qvel最大偏差2.27e-15，EEF 5.55e-17，但项目cur_time恒差0.4s（timestep checkpoint15、baseline23、replay31）、observable 0/8完全匹配、main RGB 6/8 SHA匹配、wrist RGB 0/8（单次误差无重复噪声基线）。此为partial flat restore反例/诊断，不是完整checkpoint，也不能确定图像差异归因；Gate0继续不通过，不产生反事实标签。审计报告`docs/research/icml2027/restore-smoke-20261208.zh-CN.md`；机器状态`first_experiment_protocol.v0.json`和`static_snapshot_audit.json`已更新。ruff/format、JSON、链接与13源码SHA核验见本轮收尾。
- 2026-12-08 追加 flat6 对照：在同一初态、无step和restore下分别对agentview/robot0_eye_in_hand连续render两次，两相机SHA均完全一致、MAE/change fraction均0。这证明该静态checkpoint上直接render调用可重复，不代表动作过程中的整段no-restore基线，也不解释restore后 observation RGB偏差。最终report改指runs/A_snapshot_replay_probe_20261208_flat6/report.json（耗时8.266s/目录121316B），记录13项源码SHA。flat5作为较早仪器版本保留，不覆盖历史。首个结论仍是项目cur_time/timestep/observable不恢复，G0未通过；main/wrist mismatch比例同flat4稳定为6/8与0/8。
- flat6 report后处理逐observable对照：43项中41项至少一个内部字段不同，17项value digest不同；大多数sample timer从baseline约0.004s变成restore replay约0.006s（差0.002），sampled标志均true。仅是末状态摘要，不能证明具体差异由force update单独造成。该精细结果已补入restore smoke报告，并请B独立审查图像差异解释。
- B对A flat6 restore证据做只读独立审查，结论与最小可证伪下一步追加`coordination/B/requests.md`。复算得到43项observable中41项timer均偏+0.002s、17项value digest不同、sampled/delay无差异；main 6/8 SHA匹配但差异像素很少，wrist 0/8 SHA但MAE很小。静止点direct render重复确定仅限初态/未step，不是动态无restore噪声基线；图像来自observable/cache，无法归因renderer或helper单一因素。建议即时helper pre/post状态清单、逐step direct-render与cache并行记录、同动作序列no-restore重复基线后按单因素恢复clock/observable/RNG/controller/task字段。未运行仿真/模型/GPU。
- 2026-12-08 flat9最小对照完成：task0/seed0，第一实例baseline→flat restore helper（在动作前立即capture）→8步重放，再创建新实例同seed执行相同8步无restore。clean repeat初态flat差2.99e-14、时钟匹配，8步最大flat差3.13e-14，main/wrist SHA均8/8一致；helper立即返回时flat差0但env.timestep/cur_time已差8步/0.4s，43 observable中41 timer差~.002s、19 value digest变，main/wrist obs SHA都不一致；随后restore replay main6/8、wrist0/8，clean replay两相机8/8。直接原因定位在restore helper组合路径，但具体forward/success/postprocess/forced update子步骤未隔离。结果`runs/A_snapshot_replay_probe_20261208_flat9/report.json`，耗时12.922s、产物224205B、无GPU/model。B只读复核同意边界并建议下一步单checkpoint记录helper即时pre/post的raw observable/cache、RNG、controller、task visual state，再逐项消融；之后才做布局扩展。Gate0保持未通过。更新机器协议、静态审计pointer和实验报告。ruff、JSON、链接检查待末次收尾。
- flat9最终证据已独立复核机器报告：初态clean same-seed对照和8步两相机均精确重现（state偏差最大3.13e-14）；restore helper返回时MuJoCo flat完全相同，但Python timestep/cur_time不一致（0.4s），43 observable中41 timer差约.002s、19 values SHA变化，sampled/delay没变。位置在helper边界已经发生而非后续动作。仍是单task/seed，未区分helper子调用，不可泛化为所有环境失效。最终报告flat9替代flat6引用，Gate0仍false。
- B完成flat9 final证据与主文档/协议指针的只读复核。clean same-seed fresh instance 8步两相机8/8 SHA一致，而同一已演化环境调用partial restore后、动作前clock及observable/RGB已有差异，支持partial restore组合路径未复原checkpoint。不能区分未恢复的task/model可视状态、cache/RNG/controller与helper内部forward/check/postprocess/force-refresh副作用。发现任务单“恢复等价与分叉未运行”和静态JSON replay_checks not_run宜明确限定为完整项目checkpoint Gate检查；flat9 partial probe已运行。细项/下一最小阶段打点计划见coordination/B/requests.md。未运行runtime。
- flat9后续主会话收尾：将flat restore局部失败与完整Gate未运行显式区分。`static_snapshot_audit.json`的replay_checks改标`not_run_full_project_checkpoint_gate`等限定状态，不会误读为尚未有任何模拟；协议JSON与任务分工表链接更新为flat9。B的只读复核已完成，确认单点clean control和helper immediate boundary支持“flat-only helper未复建本次project checkpoint”，但不支持helper内部单因素归因或跨布局泛化。末次验证：7 JSON parse、5文档链接、Ruff/format、probe源SHA/机器artifact pointer全部通过；本机无残留Python/MuJoCo进程。下一步建议阶段化helper打点和逐项消融，不扩seed或做branch，除非能解释状态差异；Gate 0仍未通过。
- staged4阶段探针完成（前序staged1因wrapper调用层级错误、staged3因工作区/junction路径相对化失败，均保留）。最终staged4在baseline后按`set_state -> forward -> check_success -> _post_process -> force observable refresh -> get_observations`打点，回合12.985s，raw arrays 944项/约4.78MB，产物`report.json`、`restore_component_arrays.npz`、`component_summary.json`。baseline动作相较checkpoint变72数值项，其中ctrl/qacc_warmstart、project state、cache/observable、controller/robot buffers；flat set之后这些未变化，forward只改qacc_warmstart，success/postprocess所采数组不变，forced observable refresh改变27 cache+27 observable arrays；RNG与site_rgba未变。仍是单task/seed，success-check内部/未追踪字段未覆盖。Gate0未通过。本次新增component和阶段数据由Python analyzer逐项复算；验证待末次JSON/链接/源SHA检查。
- 2026-12-08将机器协议短探针范围更正为clean same-seed对照+staged helper capture；static audit probe artifact加入staged4 raw array与component summary，并仍明确G0 false。
- staged4收尾验证通过：8 JSON parse、5文档本地链接、Ruff/format，报告内probe脚本SHA与NPZ SHA校验、944 array数校验；本机无Python/MuJoCo残留。B stage review在请求中，等待只读意见，不阻塞已有阶段结论。Gate0仍not passed；当前进入“单一字段恢复消融设计”，不是branch/selector训练。
- B对staged4阶段差分及拟议clock/ctrl/warmstart/observable/cache subset restore消融做了独立静态审查。运行本地NPZ纯文件分析器复算944=8×118 arrays、相邻阶段改变72/0/1/0/0/54/0与分组和，结论与JSON/doc吻合。明确边界：`np.array_equal` changed计数不表明幅值；success/postprocess/observation无被采集数组变化不等于无其他副作用；27 cache/27 observable变化定位到force refresh阶段，不能单独归因返回图像全部变化。给出两臂A未恢复controller/robot、B追加恢复其字段的sufficiency对照，及正确顺序：恢复ctrl在forward前，qacc_warmstart如需回写则在forward后；强制refresh后需恢复observable timers/raw values/cache并以非force get obs，或避免再force refresh。需覆盖未采gripper/controller字段、逐步actual ctrl/action/state/image depth与baseline误差；单task/seed结果不能通过G0。详见coordination/B/requests.md。未运行环境/模型/GPU。
- candidate4三seed/两arm/各10重复最终合计60/60条8-action sequence全字段精确匹配；三组初态的main RGB和flat state SHA均互异，clean同seed对照初始时钟/相机均精确。总墙钟46.015s、文件总量24,994,591 bytes；结果汇总runs/A_snapshot_replay_probe_20261208_candidate4_summary.json。此为task0工程验证，不等同布局去重benchmark，也没通过全部project checkpoint gate。
- B对candidate4做最终只读审核：独立逐报告复算三seed×两臂，每seed/arm boundary 10/10、逐step 10/10（80步）；总60条固定动作序列/480动作步，但10次是在同一实例顺序反复，不能视为独立样本。发现`clock_observation_only`严重欠描述：实际还恢复MuJoCo aux/warmstart、task sample、RNG、project step、observable/cache/local obs等，只跳过captured controller/robot arrays；建议派生名`captured_candidate_bundle_without_controller_robot_arrays`，另一臂加`plus_selected_controller_robot_arrays`，历史原始名保留映射。边界/perstep比较不是全内部字段，且两臂均30/30不证明controller普遍不必要；G0保持false。完整建议见coordination/B/requests.md。无runtime运行。
- B最终review candidate4：主会话总表统计正确，3 seed ×2 arm ×10 repeats=60 sequence、480 action steps；每seed/arm边界与逐步均10/10。关键纠正：`clock_observation_only`名字过窄，实际恢复MuJoCo aux/project clocks/observable/cache/task-sample/RNG/local obs，只跳Python controller/robot arrays；两臂共享大多字段，均pass不能证明controller/robot普遍不必要。10次在同一env实例按相同checkpoint反复恢复，非独立N；3个不同SHA证明seed初态不同，不证明布局族独立。已在restore-smoke和机器summary加语义映射/非独立说明，Gate仍false。
- 本轮最终收尾：candidate4 summary源SHA与当前probe一致；逐report复核3 seed×2 arm×10次共60/60 full固定序列匹配、480步；三seed main RGB SHA及MuJoCo flat SHA均互异；总墙钟46.015s、原始run约24,994,591B。检查7 JSON、5文档链接、Ruff/format均通过，本机仿真进程空。Gate0仍不通过：结果只证明task0三组seed初态和固定open-gripper/no-delta 8动作的两份恢复bundle可精确复放；seed差异不等于布局族独立，重复不是统计独立样本，VLA/queues/其他task/full MjData/谓词外特征未覆盖。B独立复核和维护记录已补。

- 2026-12-08 主会话按用户最新授权开展有真实非零移动的本地仿真演示：负责新增 deployment/hybrid/moving_replay_demo.py、runs/A_moving_sim_20261208_*，保存抓放录像与 checkpoint/干扰/恢复后重放数据；B 独立只读复核。旧 C 文档的研究暂停不替代用户当前明确运行指令。本轮不启动远程模型，不把脚本回放成功算作 4B 策略成功。状态：运行前实现中。

- 2026-12-08 真实运动仿真演示完成：新增 deployment/hybrid/moving_replay_demo.py、summarize_moving_demo.py、run_moving_demo.ps1，产物 runs/A_moving_sim_20261208_v1/index.html。本机 LIBERO-PRO object_swap task0/seed0 回放历史真值脚本 563 步（478 非零平移动作），末端路程 1.255m、物体最高抬升 27.84cm，第464步官方成功且结束成功；第204步抓持现场保存后，从完整轨迹末尾执行16步其他动作（末端位移15.86cm），恢复后359步续跑重复3次，三次状态/实际ctrl/时钟/observable/双RGB/双depth/成功判定全部一致，共1077步。整套程序53.0s含1688动作步、初始化/观测/录像编码；不能算单任务延时。B独立逐行复算、4 MP4与2 GIF逐帧解码、源码归档SHA核验通过：runs/B_moving_sim_review_20261208/review.json。保留精确运行脚本，活动脚本仅增加zip(strict=True)。Python Ruff/format通过，PowerShell入口AST语法通过（未单独执行该包装器）；HTML生成并核验链接。完整报告 docs/research/A/local_rua/moving-simulation-20261208.zh-CN.md。没有在线4B/VLA/大模型请求，非独立benchmark样本，不声称十倍/token目标达成；完整Gate0状态保持false。

- 2026-12-08 用户确认实施长任务阶段化执行与异常局部恢复。主会话负责 deployment/local_rua/runtime/staged_simulation.py 与 runs/A_staged_sim_*；B负责 stage_engine.py 和逻辑测试。首轮采用明确标注的仿真真值诊断适配器验证任务状态机和物理恢复，不将其声称为4B视觉或在线VLA效果；要求恢复以机械臂动作实现，不调用snapshot/reset。计划测试正常与注入抓空、保留先前已完成阶段。状态：实现中。

- 2026-12-08 分阶段执行与局部物理恢复第一版完成。新增 deployment/local_rua/runtime/{stage_engine.py,plan_io.py,two_object_plan.v1.json,staged_simulation.py,run_stage_demo.py,run_stage_demo.ps1,README.zh-CN.md}。B负责通用执行器/逻辑回归/独立审查，主会话负责真值诊断适配、控制、故障注入、视频与报告。最终固定SHA四条件 runs/A_stage_demo_20261208_v1/index.html：normal1387步0恢复成功；miss_stop1115步未完成；miss_recover1796步成功（仅奶酪681步恢复一次）；displace_prior2109步成功（汤罐速度冲量移出21.14cm，第1437步奶酪pass/汤罐fail，仅汤罐672步恢复后双pass）。执行墙钟20.61/16.02/26.82/30.99秒，程序墙钟28.96/24.55/35.29/39.43秒，含视频/日志，不是现实控制耗时。恢复不reset/不snapshot，不重做无关已完成成果；unknown/预算/回调异常会停。13项有意义逻辑测试、Ruff/format、计划合法/unsupported拒绝、源SHA/本地链接、PowerShell包装AST通过；包装器未独立执行，实际调用Python批次入口。B独立最终复核 runs/B_stage_demo_20261208_final_review/review.json：全部3230视频帧解码、21链接、同源码/计划、1115步抓空前缀近似通过。早期失败保存在runs/A_staged_sim_20261208_*，详情docs/research/A/local_rua/staged-execution-20261208.zh-CN.md。明确限制：人工JSON计划、仿真真值定位/控制/检查，模型请求0，非agent自动拆解/在线4B/VLA/跨布局benchmark，不主张十倍加速；任意倒杯扶正尚未实现。

- 2026-12-09 用户要求推进真实在线管线、多benchmark长程任务，对照主指标为总token/模型阻塞等待（排除操作时间）/原生成功率。固定分工：主会话独占runtime online_pipeline.py、visual_acceptance.py、planner_client.py及模型连接/仿真；B独占evaluation benchmark_protocol_20261209.json、model_wait_ledger.py及tests、benchmark_catalog_20261209.json与B报告。B状态文件coordination/B/online-benchmark-20261209.md。先替换oracle感知/验收并运行，再扩大评测；原RPent在线与Flash分开做可比基线，PRO变体不冒充独立benchmark。不能提前保证显著胜出。状态：实现与资源复查中。

- 2026-12-09 4B 视觉验收子任务：在 204/PCI 89:00.0 单卡建立隔离后端与 Windows 18831 隧道，旧远程后端不支持 --run-dir 的报错已保留。历史单回合的四张主相机图裁去字幕后查询，冻结两负两正，4B 全部返回 FAIL，命中 2/4，两个真完成误拒。总 468 token，客户端等待 38.107 秒，服务推理 17.182 秒，均无机器人操作。产物 [summary](runs/A_stagevision_20261209/summary.json)、原始请求结果 [cases](runs/A_stagevision_20261209/cases.jsonl)，复跑脚本 deployment/coder4b/stagevision_smoke.py。结果仅覆盖这一回合的单视角取样。独立 tmux 和隧道已交主会话用于双视角在线实验，服务有 20 分钟限时。

- 2026-12-09 B 接单在线矩阵。负责 evaluation/run_online_matrix.py、summarize_online.py 与对应纯数据测试，产物为批次 manifest、独立汇总 JSON 和中文报告；仿真由 A 执行。

- 2026-12-09 B 在线批次交付 [运行入口、汇总口径与复核](coordination/B/online-benchmark-20261209.md)。新增 evaluation/run_online_matrix.py、summarize_online.py、test_online_matrix.py。7 个单测及三文件 Ruff/格式通过；仅生成试点清单与替身进程验证，B 未启动仿真。首开发回合原生判真与阶段未解决并存，详见协调记录。

- 2026-12-09 B 更正前条的计分，dev1 原生成功 1/1，管线完成 0、阻塞 1。批次默认复用 D:/RUA_Local，9 项测试及 Ruff/格式通过；详见[更正记录](coordination/B/online-benchmark-20261209.md)。

- 2026-12-09 完成真实在线阶段管线第一轮开发回合和同任务 reactive 对照。新增 `runtime/online_pipeline.py`、response-ready 计时修正、模型动作/未知视觉验收/单主体stage/持久效果复查逻辑、拒绝迟到无效动作的6项逻辑测试。task7/seed0两条件均 LIBERO-PRO 原生判真：staged 498动作/604.765秒/23751 tokens/586.778秒模型等待/末次验收阻塞；reactive 295动作/561.344秒/11633 tokens/547.266秒模型等待/管线结束。两次 RGB SHA相同，但 MuJoCo flat-state SHA不同，严格配对汇总排除此组；当前无相同初态效应估计，也无相对RPent结论。详情与证据索引[研究报告](docs/research/A/local_rua/online-staged-pilot-20261209.zh-CN.md)、[机器配对汇总](runs/A_online_matrix_imported_20261209/summary.json)。4B 双视角4例全部解释文本截断不能解析（1074 tokens、49.422秒等待、34.807秒服务推理）；后续服务不可连的重试token未知。remote simulator 100.3MB资产包在本地完成但两次远端上传流程未获SSH/SFTP完成回执，未声称server sim运行。测试：账本/计时/矩阵23项和online逻辑6项通过；Ruff通过。下一步恢复远程联通或在本地做state散列原因排查，并使用 exact matched reset 配对多初态/扩任务；4B formatter/视觉能力需要改进。

- 2026-12-09 按用户反馈，将术语解释要求补入工作区根目录 `../agent.md` 以及本任务 `agent.md`。明确 `staged` 是本项目开发的分阶段 RUA 管线，`reactive` 是逐轮决策对照模式，不是项目名称或 RPent 官方基线；RPent 在线基线仍待实测。只改文档，未执行代码或实验。

- 2026-12-09 按用户提出的“验收目标结构化写入高层 JSON，由视觉模型检查，不让 GPT 验收”实现在线试验版。高层 stage 现在要求包含目标、外观、关系、参照物、参照物外观五个 `acceptance_goal` 字段并校验主体一致/关系闭集；staged 默认单独调用 4B 视觉服务（18831/v1），GPT 仍只做任务规划。视觉提示要求单词 PASS/FAIL/UNKNOWN、最多生成8 token；截断/解析错误或未知结果不能通过，服务不通时不回退 GPT。`replay_stage_verifier.py` 的四个历史帧样例已切换为相同结构化JSON目标。10项online contract测试、Ruff及py_compile通过。当前18831本地转发仍返回502，子agent正核验是否可恢复；新prompt的真实4B测量待服务恢复，之前的解释型失败记录保留在 `runs/A_stagevision_dual_20261209_v1/summary.json`。说明见 [runtime README](deployment/local_rua/runtime/README.zh-CN.md)。

- 2026-12-09 同一组4张旧帧上继续试验验收提示。短自然语言目标（同帧4B/GPT配对）4B判对4/4、916 token/34.445秒；只给结构字段会把4例全判PASS，2个明显未完成的负例误收，文件保留 `runs/A_stagevision_goal_20261209_v1/summary.json`。对照后将验收字段再添目标断言，并明确断言是期待目标而不是图像证据；4B四例判定FAIL/PASS/FAIL/PASS，正确4/4，1356 token、33.470秒客户端等待、21.943秒服务端推理，证据 `runs/A_stagevision_goal_20261209_v3/summary.json`。没有GPT参与该四次视觉验收。旧帧取自同一个 oracle 控制演示，仅4例、非独立测试集；提示迭代和报告使用相同样本，存在适配样本风险，不能推断跨任务精度或长程提升。10项online逻辑测试、Ruff与py_compile通过。

- 2026-12-09 按用户澄清改由专用视觉模型负责验收；保留并不再把4B语义模型当作阶段视觉判定器。复核 YOLO11s-seg-r2 固定类别仅20类，含alphabet_soup/cream_cheese/basket而不含wallet或cardboard_box；新增 `visual_goal_verifier.py` 将高层 JSON 的目标类别与参照类别映射至 detector vocabulary、对双视角检测结果核验唯一性/阈值，并对 inside 做包容关系几何；未知类别/属性、遮挡/漏检、歧义或视觉关系不支持时返回unknown，unknown不提交阶段。新任务蓝钱包纸箱因目标类别不在词表拒绝判定；用户要支持它需另选/训练覆盖类的视觉模型。
- 同一旧手工 scripted 轨迹的四个两相机帧重放，局部 YOLO 类别+2D inside bbox 几何对汤罐/奶酪的两负两正边界判对4/4，8个CPU detector call共1.469秒（均值0.184秒/相机）。在线 staged 新试跑把GPT结构化计划、π0.5和本地视觉检测连接起来；首汤罐阶段在200步通过，奶酪阶段至600秒预算耗尽仍被视觉判fail且VLA反复执行，没有达到原生任务成功。结果 `runs/A_online_staged_yolo_20261209_v1/result.json`：570步，115 VLA calls，模型等待总581.470s（π0.5 564.064s、规划15.453s、本地检测1.953s），语言模型4520 token，step调用6.823s，status stage_unresolved、native success false。实验证据见 [报告](docs/research/A/local_rua/visual-model-stage-acceptance-20261209.zh-CN.md)；测试 11项online contract、Ruff、py_compile通过。几何器仅开发验证，单旧轨迹4帧不能估计准确率，basket矩形bbox不是完整可视容腔证明，且没有新布局/真机/正式 RPent 对照。

- 复核限制：`inside` 在 agentview 使用RGB-D锚点投影近似，wrist仍使用二维区域框；均未跨布局校准，不能泛化为3D容器判定。`settled/stable` 因单次视觉验收没有时间窗证据返回unknown；`on_top_of` 已关闭为unsupported/unknown，直到关系几何验证。4帧离线4/4只是一条旧轨迹的开发证据，不是独立样本。

- 2026-12-09 双视角4B/GPT验收零动作配对：固定同一历史真值回合4张状态，每例主/腕双视角、相同prompt、先4B后GPT。4B正确4/4、916 total token、模型等待34.445s；gpt-5.6-sol正确3/4、15268 total token（其中13312缓存输入；API口径非缓存1940）、等待21.973s。GPT错例为已放入的soup仍判fail。仅单回合四状态的冒烟，不是独立benchmark。报告 [配对分析](docs/research/A/local_rua/stagevision-paired-20261209.zh-CN.md)，逐例审计 [paired_cases.jsonl](runs/A_stagevision_paired_20261209_v1/paired_cases.jsonl)，汇总 [summary.json](runs/A_stagevision_paired_20261209_v1/summary.json)，4B运行报告 [health_4b.json](runs/A_stagevision_paired_20261209_v1/health_4b.json)，入口 deployment/coder4b/stagevision_paired.py。

- 视觉模型职责调整与在线试跑（2026-12-09）：按用户澄清，4B只负责语义，验收转为专用本地YOLO11s-seg-r2闭集检测+几何检查。词表核验包含alphabet_soup/cream_cheese/basket，不含wallet/cardboard_box；缺类/属性、遮挡、分割含糊返回unknown。agentview inside检查用深度锚点投影，wrist用二维bbox近似；on_top_of和settled暂不支持，避免无证据放行。旧人工演示双视角四边界重放4/4，仅开发数据，不能估计总体率。新的真实staged回合 `runs/A_online_staged_yolo_20261209_v1`：汤罐在200步视觉通过，奶酪反复判fail，600秒、570步预算耗尽，原生成功false，stage_unresolved；等待总581.470秒、tokens 4520、step调用6.823秒。结果和限制见[视觉验收研究报告](docs/research/A/local_rua/visual-model-stage-acceptance-20261209.zh-CN.md)。11项online测试、Ruff、py_compile通过。没有新布局/新类盲测或RPent配对。

- 补充职责边界（2026-12-09）：4B仍未接入当前在线语义整理流程；本次stage计划由GPT-5.6生成，4B仅做离线视觉探索、后来按用户方向不作正式验收。当前正式原型是专用YOLO检测器+几何规则。修正runtime README旧文，settled/stable及未校准on_top_of均unknown。当前在线失败结果不变。

- 2026-12-09 部位视觉数据与接口第一包完成，详见 [报告](docs/research/A/local_rua/part-perception-pilot-20261209.zh-CN.md)。PACO官方标注包134,514,081字节通过官方完整SHA256；提取屏幕/杯柄/瓶盖/盒盖/钱包翻盖/水壶提手六类，训练9603部位实例/4290图，验证536实例/267图，10139条母体关联检查通过、训练验证图片ID及文件名无交集，未打开test内容；原始segmentation/属性/母体对应保留在data/parts/paco_pilot_v1。只下载六张训练例图，未下载全部训练像素；[六类标注预览](runs/A_part_examples_20261209_v2/overview.png)是数据集人工标注，不是预测。钱包训练30/验证2、水壶104/5，不能据此声称可靠。
- 已核实PartNet三类官方层级和PartGLEE master/GAPartNet release的模型说明；第一候选PartGLEE-RN50，尚未部署/训练/测量。新增visual_requests.py：保留母体、部位、物体坐标系边缘、参照物、预期状态与所需测量。visual_goal_verifier.py对当前不支持的部位在拍图/推理前记录unknown，不能用整物体高分批准部位。4B尚未接入在线语义流程，此现状未变。源码归档与验证回执 [verification.json](runs/A_part_coverage_20261209_v1/verification.json)：11项新增+11项既有在线契约测试通过，8文件Ruff/format/py_compile通过，报告和README链接无缺失；旧四边界帧真实本地检测回放4/4、8调用共1.531秒，仅回归检查，非新增独立成功率。代码/数据工具在deployment/local_rua/{runtime,offline}，未占远程GPU、未改B账本/矩阵。
- 失败与修复：最初三个猜测main分支404保留；PartSLIP未完成官方身份核实，不列实施依赖。首次预览不支持压缩区域编码，6例均未生成预览；后将pycocotools2.0.11装入runs/A_part_preview_deps_20261209隔离目录而不改仿真环境，v2六例成功。初次Ruff行长/格式失败已修正；旧产物不覆盖。后续先隔离部署预训练视觉候选、补齐图像和独立评测，再决定微调；没有声称部位定位>90%、token/等待0.1或跨benchmark提升。

- 2026-12-09 新一轮部位模型实验启动：A负责 deployment/training/part_remote.py、远程候选部署/训练/真实预测与A报告；B（b_part_data_metrics）负责 deployment/worker_b/part_data.py、evaluation/part_metrics.py与测试、固定屏幕/杯柄/瓶盖小样本数据及独立评分。B不占GPU/SSH，不修改A runtime。A重新探测207两张可见3090，无计算进程；环境torch2.7.1+cu126，未发现nvcc或/usr/local/cuda。PartGLEE权重HEAD返回HTML确认页，正在实际gdown核验；若部署路径受阻则记录具体原因，采用隔离小型专用视觉模型训练完成可测工作包，不将换模型说成已提升。

- 2026-12-09 部位训练进展：B完成342训练图/688部位、88验证图/184部位，三重SHA/ID隔离通过。A固定按SHA划分44校准图/76部位和44留出图/108部位，留出瓶盖71/108需分项报告。数据包61322069字节经651.094秒流式上传完整SHA通过。PartGLEE远端gdown直连网络不可达、集群代理reset，且无nvcc；本轮先运行YOLO11s bbox/seg两组固定40epoch试点，未声称PartGLEE能力不佳。第一次要求两卡时可见资源已变为单卡故停止；第二次串行启动因共享home盘权重读取EIO在训练前失败。随后把权重和数据全SHA核验复制到个人/mnt/conda缓存，在207/显式UUID GPU-5343ed15-426f-d4c7-a4ac-02ac364101d7独立tmux rua-part-cached40串行两组bbox40_r2/seg40_r2。已见342训练/44校准扫描无坏图并Starting training；尚无最终预测评分。
- 分割导出保留原始mask用于评分，训练用最大外轮廓；872部位中7微小退化轮廓用显式像素外接矩形替代，无评分分母丢弃。48/872转多边形IoU<.9，孔洞和分离组件未完整保留，不能视为完整原mask监督。首次OpenCV Fortran布局错误保留v1，修正为连续数组后v2完成。bbox/seg还同时改变初始化架构与监督，不能将效果差异单独归因选点。B发现半条失败预测已修复为单图成功后提交，实际推理脚本SHA d5469cb3456329784c0a5ddb6e216daccd3adabe7109ae5483351d5b734f8c6d。

- 2026-12-09 部位训练工作包完成：[完整报告](docs/research/A/local_rua/part-training-20261209.zh-CN.md)，[机器汇总](runs/A_part_training_20261209_v1/summary.json)。真实207/3090串行40轮：bbox训练200.281s、seg379.727s；固定last.pt，两个阈值均仅校准选0.1。44留出图108部位，bbox23/108=21.30%、seg32/108=29.63%；屏幕6/14→7/14、杯柄1/23→7/23、瓶盖16/71→18/71；已确认误报27→18、标注不足unknown26→15、可判定预测精度46%→64%；局部同步推理中位21.998→32.359ms、p95 145.159→177.441ms，不含网络/加载/图片读盘摘要或机器人动作。两组均未达90%，不部署在线控制，不声称相对4B/GPT十倍或长程提升。
- B分别完成数据/打包/划分和真实结果独立复核，[最终审核](coordination/B/part-final-review-20261209.md)、[逐实例配对](runs/B_part_final_review_20261209/paired.json)：保留14、新增18、丢失9、双方漏67。176条推理尝试全成功、像素SHA一致、40轮/源码摘要一致；本地没有完整权重二进制，B未独立重验权重文件。权重留在远端任务目录，摘要随result保存。六张真实预测例图分别见runs/A_part_training_20261209_v1/{bbox_preview,seg_preview}/overview.png；标注红色、正确预测绿色、其余预测青色，命中/漏检例同图可并存。是选例解释，不是额外测试。
- B真值几何诊断：即使标注框中心，杯柄7/23、屏幕13/14、瓶盖68/71；杯柄16个失败中心都在部位外轮廓外，不声称都是闭合孔洞。准确框中心结果不是理论上限，更不是模型成绩；模型漏检仍需训练数据与母体定位改善。6条训练部位与母体mask无交集、有限负标注、轮廓损失和类别不平衡均已保留限制。
- 验证收尾：[verification.json](runs/A_part_training_20261209_v1/verification.json)26项相关测试（3推理事务/通道/环形mask、6评分、6请求、11既有在线契约）通过，9个相关代码文件Ruff/format/py_compile通过，报告和README链接无缺失。首次Fortran布局失败、远端不可达/代理reset、启动资源变化、共享盘EIO、一次SSH连接reset及最初慢SFTP路径全部记录保留；原结果不改。最终远程状态tmux会话空，两张可见GPU各1MiB/利用率0，无本任务GPU占用。后续方向：扩大三类数据、模型母体裁剪后二级部位定位、保留原始mask监督和预训练部位模型对照；本留出组已分析，后续需另设新测试，不再当全新盲测。

- 2026-12-09 B 完成官方部位模型与旧标签路径核验，并交付 83 张本项目此前未用的 PACO 验证图片。推理输入包和评分标注分开，逐图检查字节与像素 SHA，保留三类共 105 个正例部位及每类 10 张明确负例。图片属于 COCO train2017，官方预训练曝光未逐图核验。这批仅作模型对照，尚无推理成绩。分工、证据与限制见 [B 官方模型复核](coordination/B/official-parts-20261209.md)。

- 2026-12-09 A 继续官方模型实测，独占 deployment/training/official_part_* 与 runs/A_official_parts_20261209_v1；B 接续官方模型评分契约和新83图独立审计，不占SSH/GPU。远端下载完成 PACO-R50 501954989字节/SHA f45a7a65ee2e4bab46a4a8e3ce55bb80d4b92a29eb2faf4ef7ea4a649513b5a5、PartGLEE-RN50 831794672字节/SHA 537e222d3db5cd989d962d01ff03bdadb9c1aa0b1bebf07da2b1977dfca25353；源代码包摘要留在远端downloads.json。原始build缺torch，明确加入既有环境路径后CPU扩展已编译；import又遇缺tabulate及Pillow旧LINEAR接口，修复中。83图纯推理包12212782字节流式上传已全SHA核验，不含评分标注。PACO首次启动在模型加载前失败，未产生有效预测；保留v1，v2重跑准备中。未达到90%，未部署机器人控制。

- 2026-12-09 官方模型实际对照已取得：同83图105部位、预先固定评分阈值0.1，PACO62/105=59.05%（屏幕23/27、杯柄11/16、瓶盖28/62），预测母体关联56/105；PartGLEE84/105=80%（26/27、10/16、48/62），母体关联81/105。两组均83图零推理失败；明确负例均误报1/30，PACO可判精度66.67%，PartGLEE40.19%，均不通过90%定位目标。新增本机PACO同权重核验也62/105，JPEG在不同Pillow构建58图像素摘要不一致，已用原始环境解码并无损PNG固定输入，83图像素摘要全部一致；旧失败保留。本机与远端总体成绩一致不代表逐候选完全相同。远端PACO局部推理+后处理中位0.170秒，PartGLEE1.065秒；均不含网络、模型加载和机器人操作。
- 2026-12-09 PartGLEE部署修复保留了多个失败：旧detectron缺PACO接口，改用PACO官方固定0703e08源码；DeepLab配置从固定官方源码读取；统一detectron2.projects.partglee命名避免重复注册；导入前切换代码cwd读取内置词表；transformers5.3缺batch_encode_plus，隔离换4.40.2与tokenizers0.19.1（不改既有4B/VLA环境）。无nvcc故启用上游PyTorch注意力回退，保留补丁前后SHA；CLIP架构用源码配置初始化并从官方最终checkpoint加载全部参数，missing_keys为空，仅教师网络unused。SSH/SFTP多次中断，新的stream-download采用单次回传+完整SHA拒绝半包；首次SFTP空包保留，不计模型成绩。证据 runs/A_official_parts_20261209_v1/{paco_remote_score,partglee_score}.json、remote_all_v1、paco_preview_v2。
- 2026-12-09 同组开发诊断的PACO预测母体裁剪（每侧15%、不读真值）仅65/105=61.90%，可判精度降50.39%，未采用部署。PartGLEE任务词表6类试验已准备。B交付1805训练图/3734原始部位（屏幕805、杯柄1007、瓶盖1922），保留13无有效部位∩母体像素为不可选训练样本；训练包276254720字节/SHA b136bf8363741120fb9d317b91362339bfa70f33674e55fd6d0800eb8d3256f5，详情 runs/B_part_expanded_20261209_v1。后续须训练与另组评测，本83组已分析，不再称盲测。

- 2026-12-09 B 完成定位训练扩容，仅使用官方训练标签。固定 1,805 张图和 3,734 条部位，三类各固定抽 600 张正图、20 张明确负图，保留附带标注及母体各边扩展 15% 的裁剪框。219 张复用旧缓存，1,586 张新增。固定抽样、官方验证及测试 11,853 张图的编号与文件名排重、本地 171 张评测图的两种摘要核验见 [清单](runs/B_part_expanded_20261209_v1/selection.json) 和 [逐包复核](runs/B_part_expanded_20261209_v1/verification.json)。首次使用系统 Pillow 10.3 时有 162 张缓存像素摘要与历史解码器不同，文件字节一致的样例 id=2244；使用项目 .venv 的 Pillow 13.0 重跑后全部通过，[首次记录](runs/B_part_expanded_20261209_v1/first_attempt.json)。[训练包](runs/B_part_expanded_20261209_v1/training.tar) 已交 A。[几何验证](runs/B_part_expanded_20261209_v1/geometry_verification.json) 有 13 个裁剪内无部位与母体共同像素，联合选点训练应跳过，原始标注保留。近似重复未审计。此项仅为训练数据交付。

- 2026-12-09 B 完成在物体裁剪图上识别屏幕、杯柄和瓶盖的本地模型训练及逐图复核。[模型、数据和指标](runs/B_part_crop_refiner_20261209_v1/experiment.json)，[评分](runs/B_part_crop_refiner_20261209_v1/partglee_crops/score.json)。

- 2026-12-09 A 完成官方模型本轮部署、扩展训练及诊断，详见 [完整报告](docs/research/A/local_rua/official-part-model-experiments-20261209.zh-CN.md)、[十组机器汇总](runs/A_official_parts_20261209_v1/comparison.json)。同83图105部位，限定六类别PartGLEE候选覆盖92/105=87.62%，可判精度18.15%、已知错误415；不能按接近90%批准控制。A新增只读预测的候选排序器 deployment/training/select_part_candidates.py：部位置信度乘预测物体置信度、同物体重叠框仅取一个推荐点、无母体关联拒收、不改105分母；任务词表降至85/105=80.95%、精度49.71%，说明候选覆盖不是单推荐点可靠性。该规则未用人工标签选点，预测分组仍不等于已知真实目标身份。
- 2026-12-09 A在本机2080Ti完整训练256像素裁剪模型40轮，541.502秒；内部选择第36轮/存在阈值0.9，内部正例296/355、负例误报2/12。实际83图只用两套检测器完整预测物体框，80/105=76.19%、精度43.72%、明确负例误报4/30，关联76/105。权重SHA23562944ba688127471522b92bc79367728f96446c4a388c7507a381f7261849；40轮、原始源码/启动器快照/权重摘要均核验。局部裁剪头中位10.425毫秒，未包含上游物体检测，不声称整体高速；增分辨率和轮数未完成90%目标。证据 runs/A_part_crop_highres_20261209_v1。
- 2026-12-09 A完成204节点PartGLEE镜像合并第二版，83图零失败：86/105=81.90%、预测母体关联84/105、精度45.99%，三类26/27、10/16、50/62；明确负例1/30。相比同节点单图85/105只净增1个，中位1.222→2.795秒，不采用低延时部署。每个预测物体只选一点后84/105、精度75%、已知误报101→28，另有54个标注unknown。首次镜像83图中74图OOM保留；第二版首遍输出先移CPU再做第二遍，全部完成。最终下载包1123897字节，完整SHA3f7dec24636733a69b6d7088b8b8f6fa7952cb75ac6d31d9c21caf40748779f7；安全解包remote_final，源代码快照摘要与plan一致。首个查result.json失败，实际产物为summary.json，未产生伪造结果。
- 2026-12-09 本轮验证：评分器/评分边界/新增推荐规则12项测试通过；原始推理孔洞/回图坐标/候选去重3项测试在comfyenv通过，共15项。7个相关源码Ruff和format通过；首次包验证器有未用Path导入，已修复；一次日志补丁锚点不存在未写入，随后按真实末行追加。包核验脚本 deployment/training/verify_official_part_package.py 检查10份评分105分母/manifest摘要、83图attempt像素摘要、镜像源码、40轮/权重与报告20链接，通过回执 [verification_final.json](runs/A_official_parts_20261209_v1/verification_final.json)。B之前6组独立复算见 runs/B_official_part_metrics_20261209_v1/independent_remote_final_scores.json；新增镜像/推荐规则已另交B，不将旧审核当成新项已审。
- 2026-12-09 18:01上海最终远端只读检查：204无tmux会话、无GPU计算进程，六张可见卡1～3MiB/利用率0；输出 [资源快照](runs/A_official_parts_20261209_v1/remote_final_status_204.txt)，底层script_204回执exit_code0。PowerShell合并stderr时把Paramiko弃用警告标成NativeCommandError，外层命令exit1，底层实际检查完成，未将警告误判GPU状态。上次独立SSH检查连接失败仍保留。当前无本任务训练/推理长进程；未改VLA/4B环境、未部署机器人视觉。本83组已经分析，不再称盲测，官方逐图预训练曝光未全核验。90%目标仍未完成；下一轮应补同母体困难负例与按预测框训练、学习候选排序，冻结新的评测集后再验收。
- 2026-12-09 B最终独立审核交付 [review.json](runs/B_part_mirror_final_review_20261209_v1/review.json)：镜像86/105、任务词表推荐85/105、镜像推荐84/105三组完整评分与A一致，83图像素SHA/失败/分母无差异，两个排序产物由原始候选重新生成一致；镜像回图坐标只做源码检查，缺少两个分支原始mask，未做逐像素验证。另一B首点查询诊断PartGLEE50/56=89.29%、关联49/56，21次允许多目标任选，单标注31/35；杯柄9/13，四次全候选均无法命中（两次无候选），不能只靠排序解决。PACO仅在主模型没点时备用仍50/56；见 runs/B_official_part_metrics_20261209_v1/{top1_queries,top1_fallback}.json。A报告加入两套口径区别与限制；原105分母及90%未达结论保持。一次新子agent空模型参数被工具拒绝，未产生执行；随后新审核者完成实际复算，不以仅footer消息视为有效交付。

- 2026-12-09 B 复核每图每类只选最高分点的表现，沿用同一83图及固定0.1阈值。56个有标注查询中完整PartGLEE 50/56，分项屏幕19/20、杯柄9/13、瓶盖22/23；同时要求预测物体框吻合49/56。限制词表47/56、镜像49/56、高分辨率裁剪41/56、本地裁剪42/56。完整模型无候选时调用PACO仍50/56，明确负例误报1/30。多同类物体图允许命中任一标注实例；该组用于开发诊断。见[六组统计](runs/B_official_part_metrics_20261209_v1/top1_queries.json)、[逐查询名次](runs/B_official_part_metrics_20261209_v1/top1_cases.jsonl)、[备用模型重算](runs/B_official_part_metrics_20261209_v1/top1_fallback.json)。

- 2026-12-09 新一轮可信快速定位优化启动。A独占 deployment/training/part_point_refiner.py、配套推理/测试和 runs/A_part_point_refiner_20261209_v1：固定内部图像划分，新增直接监督推荐点的损失和定位可信度学习，再实际测量，未声称改善。B独占 deployment/worker_b/part_hard_negative_data.py、runs/B_part_hardneg_20261209_v1 和 runs/B_part_fresh_eval_20261209_v1：核对官方训练集明确负标注是否存在同类母体，另冻结尚未使用的评测图片，禁止GPU/SSH。A不修改B或旧训练源码。现有83图仅开发诊断，不用于本轮阈值/权重选择；训练前保存方案、源码与摘要。

- 2026-12-09 A完成直接约束选点的24轮继续训练，327.392秒，内部固定第14轮/阈值0.9，权重SHA d71c3f952acce0a7db2137b76395067dc985dfc12d45b19701b023b6e1a122f7。B核实旧1805图无可确认同物体显式负例（0条），新62图val缺杯柄，不冒充三类验收。因后续B子agent未实际接收新任务、只返回旧结果或footer，A自行接管官方test冻结/下载，独占 freeze_part_holdout*.py 与 runs/A_part_official_test_20261209_v{1,2}；未覆盖B。第一组89图120部位、30负查询，第二组90图152部位、33负查询，固定SHA每类20正10负，保留伴随标注，像素/编号与之前四清单及两组之间无完全重复，近重复未核。允许test标签仅用于评分，训练/阈值不接触。
- 2026-12-09 新test第一组对照实际完成：YOLO11s通用整物体检测+原256裁剪头90/120=75%、已确认误报66；新point+quality模型91/120=75.83%、误报60，最高分查询51/67→54/67，负查询均误报3/30。完整本地图像模型+框处理+裁剪头+后处理中位23.782→23.731毫秒，均不含读盘/摘要/网络/加载/机器人；PACO官方同机同像素88/120、中位320.085毫秒。速度比约0.074但首点54/67低于PACO56/67，未宣称质量全面超过或端到端十倍。PACO子进程完成89/89、summary零失败；PowerShell末尾原生stderr警告使退出码1，不删除真实预测。test数据已分析，不再称盲测。
- 2026-12-09 A仅内部选择集固定门槛探索：0.995时67/68、Wilson95下界0.921，但test第一组仅26个命中/33个可判候选=78.79%、另10unknown，总覆盖26/120；负查询0/30误报仍不足证明可信。这证明人工物体框校准不能直接批准检测器预测框输入，未部署控制。首次score脚本查询读取不存在hits键已在评分前修正；曾误读PartGLEE失败v5得0，随后改读实际v6复算84/105和50/56一致，不将失败v5当有效质量对照。
- 2026-12-09 为对齐真实预测框，A用固定YOLO11s在1805训练图生成4982裁剪样本（4491训练/491内部选择），保留2780标注不足候选unknown。训练像素使用comfyenv实际RGB并逐条记录，1198个已用图片和历史Pillow像素摘要不同，不能声称训练像素与历史解码完全一致；评测均用原环境无损PNG固定。人工复查12例发现部分低IoU负框仍含可见部位，后全量原mask检查排除545个冲突负例，清理后3987训练/450选择、三类正例3095、负例1342。初版错误负样本训练已在15轮前后核验本任务PID22884停止，历史权重/日志保留为失败，不部署。清理后重新固定24轮启动 runs/A_part_point_refiner_clean_20261209_v1，不接触新test第二组结果。检查脚本/样例图在 runs/A_part_predicted_crops_20261209_v1 与 clean目录。首次多次Ruff长行/导入失败已逐项修，尚待最终汇总验证。

- 2026-12-09 清理预测框训练与第二组最终实测完成，报告 [快速可信部位识别](docs/research/A/local_rua/fast-trusted-part-perception-20261209.zh-CN.md)。24轮368.129秒，内部固定第15轮/输出阈值0.1，权重SHA f31bd2b62987e26d2d5d9002e888da15d7ed56114020ce1c52f1cd5bb81b8e8b。相同90图152部位，修改前→后78→79命中（51.32→51.97%），母体关联75→77，已确认错误61→29（下降52.46%），可判精度56.12→73.15%，unknown100→43，最高分查询35/61→45/61；新增8/丢失7/保留71。负查询1/33→0/33；完整图像链路中位22.376→23.795毫秒、p95 45.031→47.953毫秒。这里只支持当前静态照片/本机，不推断稳定帧率/在线等待/真机，也不和第一组不同图的75.83%直接比较。
- 2026-12-09 评分诊断：当前YOLO物体框IoU至少0.5覆盖116/152（屏幕27/28、杯柄24/33、瓶盖65/91），因此仅改部位头无法达到90%母体关联定位；此诊断不限制点覆盖的普遍上限。152个标注均有可行联合像素，分母不删。内部预测框组的40个固定quality/parent门槛组合均未满足至少30接受点且Wilson95下界90%，selected=null；33/33的下界也仅89.57%。保持拒收，不降低标准，拒答分支0/152单列为未通过，不能把0误报当识别成功。见 runs/A_part_point_refiner_clean_20261209_v1/{calibration/result,comparison}.json。
- 2026-12-09 本轮验证与收尾：16项相关测试通过（选点梯度2、冲突负例2、既有候选选择2、评分契约10），16个相关源码Ruff与format通过；两次24轮/source/权重/内部图片隔离/清理后数据数组顺序和负mask检查通过。7组完整评分将通过 verify_point_experiments.py 再复算，报告/汇总/六例真实预测图已落盘，旧失败不覆盖。所有任务训练和推理进程已结束；最终进程检查曾短暂观察python25076，随后查询已消失，未停止未知进程。本机GPU仍约1262MiB/约40%是共享可见状态，不宣称整机空闲；本轮未占远程GPU、不改VLA/4B/仿真环境。可信快速90%目标仍未完成，不部署机器人；下一轮应先改整物体细小目标召回及训练负例权重平衡，再做独立动态验收。
- 2026-12-09 最终复算完成：verify_point_experiments.py 对两组共7份预测/attempt全量调用正式评分逻辑，point/母体关联/负例结果逐字段一致，首点查询计数一致，所有输入与评分摘要相符，89/90图组均零推理失败；回执 runs/A_part_point_refiner_clean_20261209_v1/verification.json 已更新。漏检分析与报告所有文件链接核验完成。没有独立B审核本轮新增模型成绩，明确为A实际运行和再复算；B本轮贡献仅0困难负例核验及62图元数据，不能沿用旧B审核替本轮背书。

- 2026-12-09 B 核查1805张训练缓存的同物体困难负例。官方明确部位负标签分别为屏幕27、杯柄29、瓶盖30，均无对应物体标注框，训练与内部选择样本为0。冻结PACO验证图元数据，排除四份既有清单共2099个编号后，余62张正图（屏幕31个、瓶盖119个、杯柄0个）及26次明确负查询。已有图片的逐像素排重和新图验收待后续。两份清单位于 runs/B_part_hardneg_20261209_v1 和 runs/B_part_fresh_eval_20261209_v1，脚本 deployment/worker_b/part_hard_negative_data.py，两分支实际执行、Ruff检查与格式通过。

- 2026-12-09 继续优化整物体检出阶段。A认领 deployment/training/{prepare_detector_selection,scan_parent_resolution}.py、evaluate_point_pipeline.py新增分辨率/半精度选项及 runs/A_parent_{selection,resolution}_20261209_v1。选方案仅使用1805训练图固定SHA内部选择179图，原项目Pillow解码后固定PNG并核验像素摘要。预先固定YOLO11s 640/FP32、640/FP16、960/FP16、1280/FP16四组合；以检测器中位<=40ms内最高三类平均母体IoU覆盖选择，不按已分析test分数选。模型权重/输入/源码摘要和选择规则先保存；本轮暂不启动子agent，避免上轮任务未传达造成假协作。未声明效果改善，待实际四组输出。

- 2026-12-09 179图内部检测比较完成：s640FP32/FP16均268/356，s960FP16为286、s1280FP16为289；按三类平均覆盖及40ms预算选s960（不是总实例数最大）。第三组90图119部位同权重头实测s640→s960仅72→73命中，已确认错误25→33，首点53/67→52/67，中位23.697→28.746ms，不采用该单独修改。新增官方m/x权重完整SHA：m40684120字节/d5ffc1a674953a08e11a8d21e022781b1b23a19b730afc309290bd9fb5305b95，x114636239字节/7bc158aa95c0ebfdd87f70f01653c1131b93e92522dbe15c228bcd742e773a24。为计算摘要，不冒充官方发布摘要核验；两模型均实际加载推理成功。
- 2026-12-09 继续内部模型比较：m640 287/356、m960 302、x640 302、x960 310。x960检测中位50.704ms超过预设40ms；按同一规则从八组合全局选择m960FP16（macro87.76%、中位28.702ms）。全局选择在第四组预测前写 runs/A_parent_candidates_20261209_v1/global_selection.json；如实标注加大模型比较始于第三组分辨率试验后。第四组89图171部位：旧s640→m960命中69→84、预测母体关联66→77、可判精度69.70→73.68%、已确认错误均30；首点均40/63、负查询1/30→0/30，中位24.273→37.455ms。只证明找回更多候选，未批准可靠推荐。新增第三/四/第五组均固定抽样、排除前组及原训练评测完全重复，近重复未核，外部预训练接触未知。
- 2026-12-09 m960＋旧头的完整内部预测进行40组合可信筛选，unknown按未证实计入保守分母，无组合满足>=30接受点/Wilson95下界90%，selected=null。首次直接将expanded schema交正式评分器被拒，保留失败calibration与日志；v2仅把schema适配为评分接口，原始图片/标签/分组不变，并保留来源摘要，运行成功。未按test调门槛。
- 2026-12-09 进一步训练启动：m960在原1805训练图生成5276预测框裁剪，未知2908另跳过，原mask清理489冲突负例，最终4281训练/506内部选择，3367正例/1420负例。独占 runs/A_part_m_crops{,_clean}_20261209_v1 与 runs/A_part_m_refiner_20261209_v1，固定20轮从clean旧头继续，存在负例权重13→2；这一配方同时改训练框/负例平衡/继续训练，不能单独归因。第五组89图117部位已冻结但尚未预测。代码修改不覆盖旧source快照/权重，待训练完成、内部选择与同组配对。

- 2026-12-09 m框新部位训练完整20轮349.716秒，内部第12轮/0.25门槛，权重SHA0ae4f44c1e14367df003f9880fd6822da1a5e262fc200b1f8fd1f30ab31c2c14。第五组89图117部位，同m960检测器下旧clean→新模型88→90命中、关联88→90，已确认错误35→37、可判精度71.54→70.87%，unknown68→75，首点53/63→52/63，负查询均2/33；保留87/新增3/丢失1。中位40.173→37.017ms、p95 78.267→65.561ms，同架构运行波动不单独归因训练提速。首点与误报没有改善，因此拒绝采用新权重。完整内部预测的40组合保守可信筛选仍selected=null（未知计未证实），不批准控制。
- 2026-12-09 本轮实测、失败和边界完整汇总：[整物体检测优化报告](docs/research/A/local_rua/parent-detector-optimization-20261209.zh-CN.md)、[机器比较](runs/A_parent_candidates_20261209_v1/comparison.json)、[真实新模型六例](runs/A_part_m_refiner_20261209_v1/preview/overview.png)。verify_parent_selection.py重新核对八组179图全部attempt/SHA/母体覆盖、1420清理后负例无已标注部位冲突、数组顺序和图像划分无重叠；finalize_parent_experiments.py重新核对三组六份完整评分/母体/负例/首点/源码SHA一致，五组与历史数据无完全像素重复，20轮与权重摘要一致，回执分别在候选目录及新模型verification.json。初次若干Ruff长行/导入失败已修复，失败日志保留。16项相关回归测试通过；所有本轮模型训练/推理结束，无远程GPU使用，不更改在线控制配置，90%可信快速识别仍未达标。

- 2026-12-09 A 启动当前保留模型的整体仿真演示：独占 deployment/local_rua/runtime/current_vision* 与 runs/A_current_vision_sim_20261209_v1。使用 m960 FP16＋clean256 部位头，不采用被拒的新20轮模型；先检查远程真实VLA，再接入观察/可见定位与保守交接，保留视频、原生成功和等待账本。不将未通过校准的点当可靠控制许可，不声称90%或正式benchmark。首次日志补丁锚点失败，改为追加，不覆盖历史。

- 2026-12-09 整体仿真中间记录：已启动本机常驻 m960＋clean 部位服务18771，远端204固定GPU UUID运行原LIBERO-130权重。首次远端冷加载期间GPU可见性变化导致busy/unavailable，失败日志保留；第二次先实际建立CUDA上下文，144.72秒后真实推理通过。原本地18927存在用户旧207隧道PID13924，改用任务独立18973后healthz成功；仅停止本轮4964/27112/26800，保留旧13924。首轮冷启0步失败保留。瓶子任务当前管线93步原生成功，视觉验收unknown；相同初态/像素的VLA对照84步成功。前者视觉0驱动动作，不能归因识别加速。6项接口边界测试通过；系统Python缺Ruff，改用项目.venv检查。当前正在双杯长任务，不提前声明最终统计。

- 2026-12-09 A完成当前保留识别模型的两个任务四回合整体仿真。[报告](docs/research/A/local_rua/current-vision-simulation-20261209.zh-CN.md)、[录像页面](runs/A_current_vision_sim_20261209_v1/index.html)、[机器结果](runs/A_current_vision_sim_20261209_v1/summary.json)。瓶子分阶段/直接VLA均官方通过，93/84步、等待85.623/70.689秒、token761/0；双杯分阶段267步官方通过、等待229.456秒、token884；完整指令对照800步未过、等待676.922秒、token0。VLA服务端随机状态未逐回合重置，双杯预算不同，均只演示不做因果/总体成功率结论。当前m960＋clean部位模型共15次，中位模型50.12ms/客户端110ms，视觉驱动动作均0；完成关系后端尚未实现，适配器保留unknown，两分阶段均stage_unresolved/0验收，不能称完整分阶段管线成功。
- 2026-12-09 双杯事后重放发现：分阶段白杯84步满足/97失效/103恢复，黄白杯267满足；一直只发送s1白杯指令，VLA仍操作第二杯。完整指令对照白杯104满足/108失效，黄白杯240满足，终点只剩后者。这是未稳定保留已完成效果的具体反例，需身份、关系/释放验收和低层阶段边界。原生成功仅官方条件，不证明松爪落稳。四回合重放初始状态/像素一致，逐步末端误差0、原生成功无差异；真值仅事后评分，重放不新增策略回合。15次PNG摘要/原账本全复核，远端5文件完整SHA核对；6项接口边界测试通过，当前9个Python源码Ruff/format通过。初次若干Ruff长行/导入失败经format和修复后复查，未将失败当通过。
- 2026-12-09上海20:24资源收尾：远端RPC shutdown已返回但最初2秒检查仍有显存，未提前声称释放；后续只核对本任务serve.py进程执行清理，再查本任务无服务/无tmux、目标GPU1MiB无计算进程。本机25604识别和9936独立隧道停止，未动旧207隧道13924。证据 runs/A_current_vision_sim_20261209_v1/{remote_stop,remote_cleanup}.txt 和 verification.json。未改默认VLA/4B/旧识别配置、无训练。

- 2026-12-09 最终产物检查：四条20fps重放均通过，完整报告及录像页链接目标核验通过，当前源码最终快照保存source_final。一次内联PowerShell/Python引号冲突导致解析失败、未执行检查；改入正式finalize脚本复查，不将解析失败视为通过。最终回执 link_verification.json；本机无本轮识别/仿真/隧道进程。

- 2026-12-09 A认领合理任务筛选：deployment/local_rua/evaluation/task_fit* 与 runs/A_task_fit_20261209_v1，另保留新控制演示独立入口，不覆盖旧实验。审计完整LIBERO任务指令/原生条件/资产，查官方RLBench/PartManip/ManiSkill/CALVIN/RoboCasa/robosuite任务源码；对可运行精细/依赖任务实际渲染与当前识别。先按能力需求固定候选，再看成功，保留不适配与设施失败，不把多目标数当阶段数、旧环境资产当正式部署、不把换任务当已证明优势。

- 2026-12-09 A完成合理任务筛选与真实部位接近对照：[报告](docs/research/A/local_rua/task-fit-and-method-comparison-20261209.zh-CN.md)、[12场景/三组录像](runs/A_task_fit_20261209_v1/index.html)。静态检查22套件295条LIBERO配置（非295独立任务），资产均存在；严格解析器记录3条额外括号拒收，不改外部源、不据此断言上游不能跑。libero_study_table五条语言截断，task1/2静态目标无变化，实际seed0稳定后均初始原生成功，排除。先前脚本用了中文ROOT导致12场景资产加载失败，scenes原始失败保留，修英文入口后scenes_v2完整12图渲染识别成功、所有像素摘要与响应核验，初始目标真值和几何实例仅评分、不发视觉。当前看到杯柄/瓶盖不代表支持书槽/碗口/门把手。
- 2026-12-09 核查6家官方固定源码，71份文件SHA通过：RLBench开酒瓶/关笔记本最匹配当前瓶盖/屏幕能力，ManiSkill侧插、robosuite挂工具/螺母组装需要新视觉/姿态和配套策略；CALVIN原评测1000条五步链、每子任务360步，评测逐个给子指令，不能称自主拆长指令；RoboCasa咖啡任务有启动时杯子位置条件，已具官方子阶段标注。PartManip主分支open_drawer适合扩把手但需IsaacGym和表单资产，未代提交。旧robosuite仓库404修为ARISE官方，失败日志保留。固定10本地＋12外部能力候选及公平对照要求在 selected_panel.json，不按成功筛任务。外部环境未部署；robosuite只有历史一步证据，不声称完整策略。
- 2026-12-09 单杯libero_90/task76/seed0三组实际完成：同初态/同像素/各300步300秒、每请求CPU/CUDA噪声种子26120900＋序号。直接VLA120步官方通过/24调用/等待94.594秒；整杯中心接近48步后VLA，共156步官方通过/22调用/89.049秒；杯柄接近56步后VLA，共300步未过/49调用/193.297秒，失败保留。全部未调用文字大模型、token0，不能算token下降比。中心等待少5.86%但动作步增多，不声称普遍增益；部位仅为点上方18cm接近交接，没有姿态/抓柄/接触训练，不当精细操作证明。原生通过不证明释放落稳，定位可信90%仍未达。三条20fps重放与状态/像素一致、末端误差0、原生序列无差异。95次正式远端调用逐条种子/指令/动作形状核对（另1次预热剔除），VLA实际计算中位约0.95秒而本机等待约4秒，余项是传输/编码/RPC等，不等于纯网络。
- 2026-12-09 本轮验证：7项边界回归通过、12个Python源码Ruff/format通过；首次若干Ruff长行/import与一次组合补丁锚点失败修正后复核，未将失败当通过。finalize核对71官方下载、远端5文件完整SHA、三组原账本、全部重放视频帧数、网页目标及报告链接，回执verification.json；最终源码source_final。无新训练、无默认在线配置修改。本轮远端任务单独tmux/指定GPU UUID，20:51清理只终止task_fit serve.py，之后无本任务服务及可见计算进程、用卡3MiB，本机23192识别/26364独立隧道停，旧服务保留；raw证据remote_bundle_and_cleanup.txt。后续完整长任务比较须先补身份/部位姿态/关系与释放验收及低层阶段边界，不能以换bench代替能力接通。

- 2026-12-10 A按用户讨论整理[视觉验收方向接续包](docs/research/A/local_rua/handoff-20261210-visual-acceptance.zh-CN.md)。包含最新诉求、保留模型/被拒权重、两轮实测/限制、当前unknown验收占位、10本地12外部候选、环境/入口/停止状态及建议实验。明确整物体中心仅单回合更合适，未核实VLA训练都在中心；部位识别可能用于状态验收但不等于关系/角度/释放完成判断。建议先复用轨迹做防误放行对照和时序验证，未开始新训练或验收实验；未将讨论假设写入global。资源仅引用12-09上海20:51历史检查，未冒充今日新检查。

## 2026-12-10 A 视觉验收首轮完成：VA-20261210

- 用户指定本会话为顶层执行A，先复用旧轨迹验证部位增益，再决定训练。[A/B通信协议](coordination/visual-acceptance-20261210.md)采用编号任务/ACK/证据路径；A001任务/A002结果已发布，尚无B本轮ACK，不声称独立审核已通过。未另起替代B。
- 新增offline/visual_acceptance六个脚本；四条旧动作、两任务组、174固定网格帧/229目标检查。初态状态/像素、逐步EEF（最大误差0）及原生序列均复现；零新策略回合。纯输入与评分真值目录隔离，按sample_id/像素SHA绑定；三single路线同组，不称新test。
- 原YOLO11m＋clean256实际推理174帧，完整SHA符合接续包。整物体＋时序和加入杯柄点逐例完全相同：30pass/3fail/196unknown，可判14.41%；115真阳性中30pass/85unknown，含unknown召回26.09%。104负例0误放行但101unknown，不称可靠通过。30子条件pass均发生在原生位置目标false，不能作完整完成；两组完整目标均229unknown。三个原生成功终态的黄白杯仍有机器人接触。
- 母体点45/46、部位点46/46落目标母体，缺部位专用mask，不称46/46杯柄准确或状态收益。整物体/部位增量p50 33.806/5.287ms，总推理6.961秒、加载预热1.813秒另计；无文字token口径、不称0.1 E2E。当前不训练点头解决完成验收，不改在线默认；先补身份/参照关系、适用部位状态、独立布局与标注。
- [报告](docs/research/A/local_rua/visual-acceptance-20261210.zh-CN.md)、[数据核验](runs/A_visual_acceptance_20261210_v2/collection.json)、[汇总](runs/A_visual_acceptance_20261210_review_v1/summary.json)、[图/四段标记录像](runs/A_visual_acceptance_20261210_review_v1/index.html)。7测试、6源码Ruff/format、运行/最终collector及predictor AST一致、文档链接、174视频帧完整解码通过，verification.json保留证据。
- 保留失败：采集v1设施字典KeyError，按body ID取速度后v2完成；首次format及finalizer长行失败修正。子条件真值仅用非机器人接触，无支撑法向/力验证，不称专家落稳标签。17:20:30上海无Python进程，本轮自然退出，无远程调用；GPU1637MiB/39%系统占用不称整卡空闲。只追加本轮证据，不升级为global通则。

## 2026-12-11 A/B视觉验收接续：几何绑定与复合评分

- A实际读取B001—B004独立审计、B005恢复及B006接单，协议双方正式确认。A004全部采用B002三项边界：双杯110全unknown、完整目标unknown为缺后端显式阻断、旧几何缺预测前摘要/256px初图与640px输入分开。首轮报告追加更正，旧产物/六源码不改。A005—A010派发及逐项交接，B007发现与B008回执均已实际读取。
- 新增offline/visual_acceptance_binding.py、composite.py、binding_tests.py、composite_finalize.py；纯CPU封存174帧几何/样本/step/camera/RGB绑定，明确post-hoc，不补造旧预测前凭据。复用历史预测，229旧代理完整字典全部一致，无新模型/仿真/动作/训练/远程调用，未接在线runtime。
- 复合评分固定过去11逐控制步：指定原生目标关系持续成立、无机器人接触、有非机器人接触、速度与最大位移达旧阈值。229条为30pass/189fail/10unknown；正例全部multi_staged/porcelain_mug_1（仅一个历史目标），其视觉代理30unknown。旧30代理pass全复合fail，10次位置关系true仍复合fail。非机器人接触无支撑法向/力/专家核验，仅诊断标签，不称完整视觉分类器成绩。30正例均有可见像素、均贴图像边缘且有预测框中心落母体，只评分关联，不反哺输入。
- B007独立重算229完整字典/过去窗口一致，B008复核可见性及12项时序/运动边界；初版binding被B发现损坏ZIP异常外泄、退化/缩放旋转及负焦距4反例。A009全部采纳，捕获BadZipFile、验刚体旋转与正焦距/内参结构。旧final_v1与B失败回执保留；新SHA4a84097c…18bfba/快照final_v2，binding AST与运行时不同属有意修正、composite函数未变。
- A最终21测试、四源码Ruff/format、174合法帧、24错帧反例保留unknown通过。A再用B新增审计器复跑29探针＝1正常/28unknown/0意外，属于A自检；B对新版本的独立终态待回执。中间finalizer import/长行及报告链接检查失败修正，未清除历史。
- [完整报告](docs/research/A/local_rua/visual-acceptance-20261211.zh-CN.md)、[数据与汇总](runs/A_visual_acceptance_20261211_composite_v1/summary.json)、[最终图/核验](runs/A_visual_acceptance_20261211_final_v2/index.html)、[A复跑B探针](runs/A_visual_acceptance_20261211_B_probe_replay/review.json)。保持不训练/不部署，先补身份/参照关系、观测覆盖、支撑标注与独立布局。尚未证明部位完成收益或完整视觉验收成功。

- 2026-12-11上海13:32 A实际读取B修订版正式报告与verification：新SHA独立29探针＝1正常28unknown0意外、旧四NPZ失败逐一拒收、174合法帧通过；复合229完整字典及229因果未来扰动、30可见性、12合成边界独立复核一致，367来源/证据摘要与旧六源码未变。B报告[最终审核](docs/research/B/local_rua/visual-acceptance-review-20261211.zh-CN.md)、[机器终检](runs/B_visual_acceptance_20261211_v1/verification.json)。B007问题已闭环，前文“待回执”为阶段状态。无本轮后台模型/仿真/远程服务；未探测整机GPU空闲。下轮优先身份/关系和独立布局，暂无训练准入。

## 2026-12-11 A文献实验设计核查

- 后续授权：用户允许复现前作或采用其任务比较，要求先与B分工。已建立[RP-20261211工作包](docs/research/A/local_rua/reproduction-plan-20261211.zh-CN.md)，A012 TASK发布；A负责本地匹配协议/任务面板，B负责五篇官方资产清单和首个原版最小运行准备。A只写reproduction新目录与A产物，B只写reproduction_b和B新clone；分开官方复现与适配对照。当前等待B实际ACK，未启动原版模型/训练/GPU/仿真。

- 按用户指定核读harnessvla paper，重点Compile Once/SCAR/LOGIV/ForkCast/Fast-RUA。新增offline/prior_experiment_extract.py，用系统Python已有PyMuPDF只读提取94份PDF（89不同SHA），产物runs/A_prior_experiments_20261211_v1：manifest、逐页文字、五篇清单、18原文定位。重点核读五篇相关实验/协议，另核读FastHarness/RA-RT/StageGuard实验；不声称精读94篇，不以索引代原文、不称联网最新。
- [详细对照与建议](docs/research/A/local_rua/prior-experiment-design-20261211.zh-CN.md)：逐篇真实任务、平台、样本/分组、基线、结果与成本/权限边界。SCAR实机未启用receipt/ledger/recovery；Compile Once无正式大规模direct-online对照；ForkCast1.439秒不含探查/实际相机移动；Fast-RUA主27B与4B/9B消融、LIBERO训练曲线/独立RoboLab/实机分别说明。补FastHarness、RA-RT、StageGuard邻近强基线，不能单凭低成本监测、异步或阶段契约主张创新。
- 建议主实验为固定执行器下多物体、顺序/支撑依赖任务，含无扰/无关扰/相关旧效果失效；同时评完整成功—墙钟、可靠性—检查成本、恢复/重复动作、独立布局。双杯作开发，local任务3/7/9、90任务63列明能力缺口，不当已可跑视觉管线。精简大模型、同本地全查、最强TTL/事件规则、直接VLA作匹配对照，恢复范围分开消融。72先导回合仅预算示例，未运行新仿真/训练。
- 验证：18定位片段逐一命中页原文，清单/页数/提取数量/源SHA复核，extractor Ruff/format、文档链接检查；渲染4关键表页，实际查看ForkCast和Fast-RUA两页。首次证据将148/150定位16页失败，改正确15页后18锚点通过；一次组合文档补丁status锚点失败，重读后另补，不影响实验文件。无新agent/模型/GPU/远程/机器人动作，不改原PDF、旧实验或B源码，不把研究假设写global。

## 2026-12-11 RP工作包：A机器协议及任务预检交付

- A012分工与A013 READY已发布：[工作包](docs/research/A/local_rua/reproduction-plan-20261211.zh-CN.md)。B负责官方资产和首个原版最小复现准备；截至最终读消息仍只有旧B010，无新ACK，不声称已接单或已经复现。A完成自身静态准备，双方各写所属目录，没有创建替代B。
- 新增reproduction/prepare_comparison.py与verify_preparation.py；[v2机器产物](runs/A_repro_20261211_preflight_v2/summary.json)包含七任务、四匹配基线/候选状态、三干扰条件语义、完整分母/成本口径、逐任务视觉缺口和16份输入SHA。七BDDL及初态文件存在/解析通过；v1六任务保留，新增单杯负对照不计入72回合预算示例。该预算未运行；实际初态、独立布局和完整视觉验收未验证。
- [核验回执](runs/A_repro_20261211_preflight_v2/verification.json)：13项静态检查全部通过，包括16源SHA未变、运行源码与快照一致、七任务唯一、能力缺口保留、两脚本AST/Ruff/format、工作包链接。未新增单元测试或扩大旧模型测试。一次只读误查不存在task_fit_audit.py，随后定位task_fit_catalog.py；初读规则编码显示异常，显式UTF8重读，未改原文件。
- 无新训练/模型/仿真/动作/远程/GPU占用或探测，不将配置准备当原版复现成绩；训练和首个运行方法待具体瓶颈与官方资产证据。运行未就绪不代表要求用户重复授权。详细记录见[研究维护](docs/research/A/maintence.md)。

- 2026-12-11 A014开工：用户要求开始实际任务；A认领reproduction/scene_probe.py、run_scene_panel.py及runs/A_repro_20261211_scenes_v1，固定七任务init0/1/2与init0重复、新建实际场景并15步稳定、RGB-D与评分隔离。先冻结源码/计划，原配置/资产只读。不运行策略模型或训练。B官方复现线仍待ACK；本机GPU实时1171MiB/39%系统占用，WGL渲染device0，远端不占用。

## 2026-12-11 A实际场景与精简强视觉先导完成

- [报告](docs/research/A/local_rua/reproduction-pilot-20261211.zh-CN.md)、[全量图表](runs/A_repro_20261211_final_v2/index.html)。七任务28场景全部完成，420个显式初始化稳定步、零策略控制步；7任务像素/flat state独立重建完全一致，21非重复初态均未官方成功。6任务三对物体位置差达冻结1cm，微波炉init0/2仅4.23mm，如实保留不足三布局。17源/默认配置SHA不变，28帧绑定通过，GT单独评分，raw segmentation缺实例映射不称实例标注。
- 新增强视觉probe/review/finalizer。固定四旧轨迹50%/100%最后三帧，真实8请求10目标：0pass/6fail/4unknown，可判60%，两同历史白杯复合正例均unknown。共46655token，六新请求等待76.017s，两旧准确等待无账本，全八只能报76.017—108.110s边界。自然语言区域比官方谓词宽、RGB未发深度、诊断无支撑力/法向专家认证，不当正式同条件benchmark或身份10/10。决策不训练、不扩72回合，先补区域/深度运动/释放支撑证据。
- 失败保留：v1两正常API回答被不支持的visual_verifier记账组件ValueError覆盖，空账本不当0成本。v2仅改vision，严格相同计划/提示/输入下复用两原响应，继续六调用，无重发或改回答。final_v1 Ruff一长行失败保留，v2拆行后8源码AST/Ruff/format/9核验全部通过；相关12账本回归通过，两张全部场景/请求概览已实际查看。误读planner_client位置后rg定位runtime，不改旧来源。
- B011正式接单、B012发现已实际读官方README并A017逐项采纳，B013 Compile Once固定commit官方CPU脚本25campaign与7/20冻结、148/150和147/150复用记录一致；453宏/9表/6CSV生成，16文件仅Windows换行归一后全相同，原字节差异/GBK失败保留。A实际查看退出0/stdout/换行对照，官方机器人成绩未重跑。LOGIV2/20任务包可加载，18缺原资源；Fast-RUA44updates版本差异保留；SCAR/ForkCast未定位官方实现不等于永久不公开。正式清单/独立A新包审核待B终态，不冒充完成。
- 当前A采集/API进程均退出，未启远端/GPU模型、训练或服务，无本轮遗留服务；未宣布整卡空闲。不改在线配置/环境/旧权重/B源码，A018已交冻结路径供B后续核查，公共与[研究维护](docs/research/A/maintence.md)同步。

- 2026-12-11 A019接续认领RGB-D证据闭环：用户要求一次完成，本轮固定旧8窗口/24图/10目标，新增reproduction/ground_rgbd_windows、rgbd_evidence、score_rgbd_windows、finalize_rgbd及A_repro_20261211_rgbd_*。视觉标可见实体多边形，CPU光流/深度测表面运动和参照表面，不用GT作身份/选点/阈值；原clean杯柄仅同母体附加约束。读到B015—B017正式报告/核验并接收关闭旧包，A019派新独立审计。原模型/配置/数据只读，当前无训练/部署承诺。

## 2026-12-11 RGB-D配对与训练决定实测

- [完整报告](docs/research/A/local_rua/visual-acceptance-final-20261211.zh-CN.md)、[全窗口图与表](runs/A_repro_20261211_rgbd_final_v2/index.html)。固定同8窗口10目标，额外8定位请求全部成功，合法输入为旧RGB-D/标定和机器人状态，评分GT仅后置。整物体光流/深度代理2pass4fail4unknown，原RGB0/6/4；加杯柄修正版1/4/5，损失一个开发正例且未减少误放行；参照可观察性约束0/4/6。正例只有同一历史白杯两个时点，8负例0误放行不称可靠。表面静止不等于物体姿态/连续接触/支撑认证。
- B018正式ACK，B019发现母体外杯柄背景点能pass，A020采纳有限/图像边界/母体bbox包含核验并加回归。ground_v1所有原响应不改，measure_v1失败保留，全量重算v2；原一正例part fail变unknown，不能继续写误拒。B020对新SHA d0acc127…fc9dba独立19边界+三拒收反例、10完整输出/30实例评分和全部成本复算一致，最终文档/包SHA待B终态。
- 30模型多边形25个纯度>=90%；540点×帧531落母体，9污染不隐去；部位9可用点9落母体，仅母体不是杯柄mask认证。参照30检查18底边不可见/3无参照/6高度混杂/3区域未认证；高度接近不作包含或支撑。预测脚本无evaluation_only读取，几何/相机/RGB绑定核对，稀疏三帧非逐步11帧。
- 新定位39048token、等待231.468s；连同旧RGB共16API85703token，准确累计等待null、边界307.485—339.578s。CPU10目标总1.233s/中位47ms，杯柄增量中位timer0仅分辨率现象不称免费。旧174次检测/部位推理只读缓存，不当新在线零成本；无0.1优势或新策略成功率结论。
- final_v1自引用verification链接在写入前校验而失败保留，final_v2仅调整写入顺序，9终检/6源码AST/Ruff/format/11CPU回归通过。最初几处Ruff导入/unused/行长问题修复，原模型结果不改；全8窗口可视化已实际查看。A另独立核719上游源Git blob与SHA、旧A8源码均不变，回执final_v2/A_B_source_crosscheck.json。B新包终态待实际接收，不把已发READY当审核完成。
- 机器训练决定：不训练当前点头/选择器、不部署观测代理、不扩72回合来掩盖缺后端。该决定是本轮完成验收实验的结果，不声称整项论文/正式基准/原版新机器人复现已完成。无新训练/仿真/远端资源，当前本轮API/采集进程已退出，只读系统conda hook不干预。

- 2026-12-11上海15:34后本包关闭：A实际读B021 REVIEW/B022 READY及docs/research/B/local_rua/rgbd-review-20261211.zh-CN.md、runs/B_repro_20261211_rgbd_v1/verification.json。B最终6源/88A输入/78B来源产物摘要、19边界/3拒收、10配对30实例/8响应24图与成本全部一致，B019修正闭环。光流是原算法复跑，投影/p90/合取/评分/成本为B独立实现，未冒称第二套光流。A022明确关闭，无待用户/B的本包工作；独立结论追加最终报告，closeout另存不改B已核冻结decision历史pending。无本包训练/模型/仿真/远端服务残留，不宣称整机GPU空闲。正式72回合/原方法新机器人和0.1目标未达，与本轮实验已完成分开。

## 2026-12-11 用户纠偏：原方法真实机器人复现与配对比较

- 用户明确原目标是从论文实验找到合适任务，在各原方法复现基础上实际比较本项目提升。A停止将杯柄/深度诊断作为主线，不将前包完成当用户目标完成。A023新分工：A负责robot_campaign隔离Linux/RoboTwin原版F与匹配机器人回合；B负责无root官方runtime最小路径和LOGIV核心adapter，旧自主CPU探索只作可选支持。先查实时资源和原版实现，不预设提升、不用root账户/权限脚本、不改共享环境。

## 2026-12-11 A机器人对照接续

A接续RC-20261211，实际读取B024 ACK/B025 rootless执行入口，继续A023分工。核对204 bootstrap：pip直连网络不可达，独立env尚未安装完成；所有历史失败保留，不称机器人已运行。负责deployment/local_rua/reproduction/robot_campaign与runs/A_robot_campaign_20261211_*，正在打通下载/资产、原版F运行及同条件对照，不再推进杯柄/深度子实验。

## 2026-12-11 A原版机器人复现与匹配比较检查点

用户明确要求原论文实际机器人复现后展示提升，A继续RC-20261211；A023—A027/B024—B033已实际沟通，B033离线包尚在制作。A认领robot_campaign源码与A产物，完成Linux Python3.10/NumPy、原F与独立R三先导seed prepare、原runtime48文件/CLIP和本体资产整SHA。实际worker尝试停于缺Torch，0新机器人回合，绝非0/3成功率。位置/开爪先导原型六边界本地与远端通过，八Python源码Ruff/format通过；不是完整视觉/长程或优势证据。

多个网络源/SCI路由、串行断点与并行Range均实际失败，物体仅125829120/3737778549字节；nvcc下载截断44MB整SHA不符拒装；旧失败保留。精确cuRobo/CLIP/PyTorch3D源120MB已上传；未编译/启动GPU。200终态4可见GPU各1MiB/0%快照，停止本任务反复失败并行下载确切PID599027，未动其他进程/旧环境。原论文比较与提升主目标尚未完成；下步是复用B离线包修环境、跑真实F/R/L，再扩多物体任务，不回杯柄/深度训练。详见[检查点报告](docs/research/A/local_rua/robot-campaign-checkpoint-20261211.zh-CN.md)、runs/A_robot_campaign_20261211_v1/{stage_controls_v1,checkpoint_remote,local_verification}.json。

## 2026-12-11 A续推RC环境与实际机器人

用户要求继续，已实际接收B034离线包820MB与69wheel完整SHA，不重复已完成合同。本轮A继续个人环境/传输/实际安装与F机器人运行；新传输脚本transfer_stream.py，产物仍A_robot_campaign_20261211_v1，旧失败保留。

- 2026-12-11上海17:08续推：实际读取B039—B046并ACK。207直连下载完整objects3737778549B、Torch889148606B以及21运行库3025421937B，逐份官方SHA通过；对象已完整解压，个人nvcc12.8.93可执行。820MB基础包、114MB小包及22.7MB补丁均在200/207共享个人目录整SHA通过；不再有对象/Torch文件缺失，不把静态资产当机器人成功。原69wheel首次因tqdm两个版本显式冲突失败，A改为每distribution单一版本、记录候选后实际安装通过；toppra/ANTLR构建和补包导入仍进行。修正启动队列等待时机，避免持安装锁等待补包的循环依赖，仅重启本任务build会话。没有覆盖旧失败。证据runs/A_robot_campaign_20261211_v1/{progress207_v2,installs207_v2,offline_parallel_upload,small_closure_parallel_upload,small_patch_upload}.json。当前无新机器人回合、未训练，GPU当次各1MiB快照不当长期预留。B完整报告见docs/research/B/local_rua/torch-runtime-delivery-20261211.zh-CN.md；A继续编译与实际F/R/L。
- 2026-12-11上海17:43先导收口：原版F在100001/100003两条真实回合官方成功（105.132/92.143秒），R100001同布局官方成功但附加验收unknown并额外3次原语，R100003设施GPU不可用0动作；100002官方杂物不稳拒收。137文件原始快照逐SHA核验，F/R配对布局和环境指纹一致；12项最终导入与pip check通过。当前没有提升证据，录像重放因GPU不可见未执行；报告docs/research/A/local_rua/robot-pilot-results-20261211.zh-CN.md，机器复核runs/A_robot_campaign_20261211_v1/pilot_review.json。无训练、无默认配置修改；等待设备恢复继续attempt2/重放及更长任务。

## 2026-12-12 A自主实验接续

用户授权09:50—20:00由既有A/B自主推进。A认领robot_campaign与runs/A_robot_campaign_20261212_*，A037已通过原文件通道派B五方法真实接入与独立审查，ACK待实收。读根/项目/远程规则和相关历史，207同原GPU UUID恢复可见、3MiB无compute；继续四任务原版技能基线与同初态计算复用实验，不预设提升、不回杯柄。工作包docs/research/A/local_rua/overnight-plan-20261212.zh-CN.md。首次组合文档patch因公共简记锚点不匹配未执行，分步补写；未改变旧实验。

- 2026-12-12上午A实际推进：四原技能新seed有效回合截至10:24为10/10成功，最终burger待回收；phone一官方不稳布局单列。常驻/LOGIV/按技能裁剪感知已排实际GPU队列；LOGIV原FD+VAL真实构建解算通过。Fast精确新4B由B下载、A逐块SHA传输，真实服务及共享执行器已排队，尚未加载不称成绩。原失败、B发现的FD/模块污染与XML解析修正均保留；完整过程见[研究记录](docs/research/A/maintence.md)，产物runs/A_robot_campaign_20261212_v1。未训练、未回杯柄支线、无预设优势。

- 2026-12-12上海11:07检查点：原版11有效11成功；常驻开发22回合全成功，can/phone严格动作步数等价，can全进程约270→185s（下降31.57%，含prepare约30.04%），B独立核对。bowls/burger存在运动步数差异，严格门未过；独立开发重置试验正在跑，120xxx新布局尚未开启。Fast精确新4B本机整SHA已过、远端仍传输；原Linux沙箱实际通过，原LIBERO仿真缺mesh的失败保留并在新overlay补齐，未策略不计方法失败。LOGIV环境占位变量缺失的0动作失败独立保留并排v2修复重跑。详见[A研究记录](docs/research/A/maintence.md)、[B独立报告](docs/research/B/local_rua/overnight-independent-20261212.zh-CN.md)、[SCAR/ForkCast实际边界](docs/research/B/local_rua/mechanism-reconstruction-20261212.zh-CN.md)。不声称五篇完整复现或成功率提升。

- 2026-12-12上海11:42接续：reset开发未恢复严格等价，假设否定不再调参。四任务新布局确认已按预冻can/phone常驻、bowls/burger原独立进程启动；另冻can六新布局独立进程感知裁剪确认，尚待结果。开发can感知完整进程降6.305%，phone回退无增益；burger原第三例实际0策略设施中断，A先误判任务失败，B依原记录更正并正式撤回成功率提升说法，修正审核器保留旧证据。LOGIV适配第一例真实模型7请求、12原语后失败，非设施失败；第二例待核。四任务重放均成功但phone/burger步数漂移；视频包已下载。原Fast新4B约3GB已传未加载，仿真又发现源包缺完整资产，B提供原MD5一致864资产包，A独立overlay接续。详细证据、失败更正和限制见[A研究记录](docs/research/A/maintence.md)及[B源码需求报告](docs/research/B/local_rua/observation-use-feasibility-20261212.zh-CN.md)。未训练、不宣称五篇已完成复现。

- 2026-12-12上海12:20前后：can感知裁剪独立六计划/五有效配对完成，双方全成功且动作/步数相同，完整子进程减少10.515%、含prepare10.350%，B独立审核；常驻can新布局出现三对参数/轨迹漂移，严格等价失败，四任务冻结确认继续。原LOGIV适配0/2，新证据门候选仍0/2，但真实调用11→3、token18672→5097、回合墙钟269.111→179.538s；只说明开发案例无新证据时提前unknown停止，B独立审核在途。原观察单次21.34s主要capture14.29s，检测0.08s，不盲训模型。Fast精确权重继续有界传输，完整原864资产overlay已通过并真实仿真探针exit0，仍须读双相机/一步结果再排实际策略，不把exit0代成绩。旧CRLF/manifest/长路径失败保留修复。详见[A维护记录](docs/research/A/maintence.md)、[B独立报告](docs/research/B/local_rua/overnight-independent-20261212.zh-CN.md)，最新完整元数据s121409m已交B；未训练、不回杯柄。

- 2026-12-12上海12:42接续：原Fast仿真v4双RGB/深度/一步实际通过并查看图像，精确模型继续传输；累计请求cap在模型前显式160→512，单回合预算未变。B独立LV72/原profiler6检查通过。新增仅同次capture的重复RGBA读回复用开发实验，B51CPU检查通过后真实配对在跑，未预支提速；另冻20新can布局扩展同源码感知裁剪重复验证。selective phone也出现新布局动作差异，常驻不能发布严格等价；bowls独立进程6对一致但耗时略增。完整报告、seed含义和四录像入口见[本日结果](docs/research/A/local_rua/overnight-results-20261212.zh-CN.md)，详细失败/源码/快照在[A研究维护](docs/research/A/maintence.md)。

## 2026-12-12 13:03 A continuation

A read B110-B113: original Fast v2 CPU278/source-closure30 pass; exact model not loaded, no policy score. Capture archive s124913v (39members/4347510bytes/SHAe7884df...) verified, B56 actualRGB/depth/recorded-digest/calls checks pass. Actual development child reduction0.926%, withprepare0.689%, one pair slower; no further confirmation/training. Reader report updated. A owns anchor_rebinding_policy/apparatus/entry, anchor_sensor_experiment/stage_anchor_sensor_probe; frozen anchor_sensor_delivery_v1 SIX measurement-only probes, originalperception/skills unchanged, y-onlyparameter update,15mm displacement error/3mm apparatus stability/1deg pre-outcome gates. No54policy confirmation or novelty claim. Initialdraft skillSHA corrected to actualb433f9be...cfe6e7c before freeze, initial lintfixed then all5sources Ruffpass; A080 sent B frozen CPU audit. Gateway6001 current TCPrefused, exactFast upload boundedretries retain failures; newstage attempted but no successful receipt, no methodfailures counted for0policy work. Existingremote tmux maycontinue, finalresults require new snapshot. Report and fullsources under runs/A_robot_campaign_20261212_v1; no training/handle work. One attempted report edit through PowerShell Chinese pipeline failed beforewrite at substring lookup; corrected using apply_patch, oldreport unchanged until actualpatch.


## 2026-12-12 13:30 A actual continuation

Final selective20validpairs/all40success but stricttraceFAIL, no proven residency reliability regression. Actual six measurement-only sensor probes passed/B90checks; frozen54policy confirmation started, B46scheduler checks passed. Head-only capture3development pairs started after B57CPU checks, actualpixels/actions/cost pending. Fast exact4B214chunks verified, no modelpolicy score yet. Updated reader report and full evidence/limitations: docs/research/A/local_rua/overnight-results-20261212.zh-CN.md and docs/research/A/maintence.md. Existing B report: docs/research/B/local_rua/overnight-independent-20261212.zh-CN.md. No training or handle work.

- 2026-12-12 13:40 A: actual head-only capture sixnative successes/strict3pairs/imagesexact but fullchild+0.0053%, no useful gain; stopped expansion. Originaltaskwordingcorrected to canbesidepot by B24nativechecks. Newrawarchive/genericreview pass; earlierlivearchivefailure retained. Full records docs/research/A/maintence.md and updated reader report; B independent actualaudit pending, frozen54/20/Fast continue.

- 2026-12-12 13:52 A: can20planned extension14valid/all28success but sole150020stricttracecounterexample,13/14exact andqualifiedratiosNULL. Reader/global/view claims narrowed; raw6.7%timingonlydescriptive. New12episodeSAMEsourcefreshfreshdiagnosticfrozen, awaitingBsourcecheck/notdeployed. Fast250chunksverified/actualmodelpending; frozen54actual9rowsonly. Details docs/research/A/maintence.md and updated overnight-results.

- 2026-12-12 14:02 A: actual20anchorrows includes160002allninegenuinegraspfailures/nofinal54claim; first160001nonzerooriginal/control selfreportsuccessbutnativefail. Keptallcases. Exactfull135612archive/sourceclosurepassed,A103Brawauditpending. Freshsame-sourcefirstpairnativepass/exact, fullsixpairsstillrunning. Fast262chunksverified/nopolicyscore. Fullrecords docs/research/A/maintence.md and reader report.

- 2026-12-12 14:15 A: same-source fresh diagnostic interruptedbefore4thchild/3actualsuccesses; separate9previouslyunattempted-onlyresume frozen+stageACK, no policy retries oroldhistoryrewrite. Sixillustrativeanchor replaysqueuedafterexplicitresumefinish, nopolicyscore. Fast286chunksverified/modelscorepending,54stresscontinues; Brawauditpendingafter13:55. Details docs/research/A/maintence.md.

- 2026-12-12 14:35 A：Fast精确权重整SHA通过；旧服务在写加载信息时发生集合转JSON错误，0模型请求/0策略。新隔离服务只修复该记录错误，新原框架/共享队列延续相同设置，实际启动回执0，模型结果待核。完整142840快照7,496文件逐SHA通过；同源码fresh诊断6对/12回合全部成功且严格动作一致，仍为已知反例选择集、不放宽旧失败门。坐标更新42条已核、末3条待收，B独立新审核仍pending。详见A维护记录。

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
