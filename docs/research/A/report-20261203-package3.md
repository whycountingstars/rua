# A第三包：token联合验收、真实闭环与定位训练准备

固定两任务smoke中，reported总token从502088降到44401，比例0.08843；双方原生成功都是1/2，没有已成功任务退化。成功task3单独比例0.09054。这是小样本工程进展，不是整体成功率上升或研究目标完成。此次没有调用4B，收益来自runtime、提示、反馈和历史管理共同变化。

## 固定任务对照

在task0开发试验之后，输出前固定object_swap/task1、task3，seed0，600控制步上限、6次python决策、同GPT-5.6/medium、双相机原生1024初图。SAM3与VLA均关闭。baseline为原版Codex/完整no-vla提示，candidate为直接Chat Completions/精简API/紧凑结果/最新图像与最近一轮完整工具对。候选源码摘要与每回合source快照已核对一致；初始图片摘要、决策与动作预算匹配。

| 任务 | 原版reported token | 精简reported token | 比例 | 原版/精简原生成功 | 控制步原版/精简 |
| --- | ---: | ---: | ---: | --- | ---: |
| task1，cream cheese | 279666 | 24264 | 0.08676 | false / false | 440 / 342 |
| task3，BBQ sauce | 222422 | 20137 | 0.09054 | true / true | 308 / 200 |
| 合计 | 502088 | 44401 | 0.08843 | 1/2 / 1/2 | 748 / 542 |

task1候选达到请求间token预算后停止，仍计失败，原版也因决策预算失败；不能把少执行的失败回合当任务成功。task3候选在第4请求、200控制步触发原生terminated，原版308步成功，说明总量减少并非只靠放弃任务。两种runtime都有普通RGB/深度工具，没有读取仿真物体真值或人工注入位置。终图已经人工视觉复核。

严格验收`accepted=false`：没有成功率提升证据，且Codex仅报告聚合usage，内部网络重试成本不能完整审计。因此0.08843只能表述为reported token比例，不能当完整计费账单证明。两任务、每任务一次，都是已有视觉数据族，不是独立新benchmark。改变多个pipeline因素，未做单因素因果归因，也没有4B收益证据。

- [输出前固定计划](../../../runs/A_efficiency_paired_20261203_v1/plan.json)
- [全部成对结果与限制](../../../runs/A_efficiency_paired_20261203_v1/summary.json)
- [token比较图](../../../runs/A_efficiency_paired_20261203_v1/comparison.png)
- [四回合终图](../../../runs/A_efficiency_paired_20261203_v1/paired_final_frames.png)

## 开发失败与成本

task0最初完整Codex成功，247控制步、196797 reported token；短API版本v2失败，31019，比例0.15762。v2旧result用input+output少计439个provider额外token，review按raw ledger追加更正，原结果不覆盖。v3第二请求遭403 insufficient_quota，无usage，保留unknown；后续单次短探测确认恢复。v4成功21137，比例0.10741；更激进的recent_turns=1版本v5却失败27027，不能只报v4。

研发所有已知reported token累计826138，包括上述开发/探测/固定两对；另有1次unknown-usage的403和Codex内部不透明重试。研发总量与未来每回合执行量分开，不能把研发试错删去包装成真实累计省钱。固定两对未缓存输入72819→39138，仍无价目/账单，不能宣称费用按8.84%下降。

最初v1因不存在的`robo._timeout`属性在调用模型前失败，已改为现有_stop_episode并保留0请求历史。meter预算在模型请求之间检查，不能保证单请求不越过19000：task3实际20137、task1实际24264均如实记账。所有模型原始usage、请求结构、图片摘要和失败保留。

[开发复核](../../../runs/A_efficiency_review_20261203_v1/summary.json)保存v2/v3/v4/v5，精简器代码与重跑命令见[README](../../../deployment/efficiency/README.md)。

## 重复调用与上下文

同帧cache只在episode/camera/frame/RGB/标定/机器人状态/model revision/target/prompt/layout全匹配且temperature=0时复用，不缓存错误，不把identity_verified=false改真。用B冻结24真实预测各重复10次，216hit/24miss，构造比例恰为0.1；actual_model_requests=0，因此不是线上缓存命中率或实际省token成绩，正确率仍8/18。

历史压缩保留最新图像组、最近完整工具调用与返回，旧代码/状态/关键stdout/异常确定性压缩进上下文；不花另一次模型调用写摘要。离线回放把最后一个请求前图像5降到1、文本14710字符降11309，字符不等于token。在线固定任务结果才用于reported token对照。

- [cache回放](../../../runs/A_cache_replay_20261203_v1/summary.json)
- [上下文回放](../../../runs/A_context_replay_20261203_v1/summary.json)
- [账本与关键边界测试](../../../deployment/efficiency/test_accounting.py)

## 下一轮定位训练的数据与修复

B的小样本2×2和CPU processor对照支持输入顺序敏感性：同图同token数/视觉张量，仅排列不同也能改变严格格式。A因此准备1024原始RGB、text_image、processor65536..589824的新方案，保留r1旧结果与默认消息顺序，不重写历史。此选择不是宣称已经修好定位。

新增goal/spatial/task5真实1024源图，两族合计4RGB；6种相关变体得到24RGB/132查询。训练只增强冻结源train组，28原图→168文件/167独特RGB、1344查询。全部RGB/mask/depth审计通过。筛选128train/60validation/71test，117独特RGB；train96visible/16unknown/16absent，validation45/3/12，test51/8/12，预先排除1个tiny test目标。

修复训练验证：不再只取validation前4条，整集覆盖三类、每条/每类loss报告；专门回归证明后面的visible样本不能被静默漏掉。message_order与processor像素从计划读取，旧数据默认保留image_text以重放。数据preflight核验图像尺寸、像素摘要、任务分组、mask与监督答案。

[r2数据preflight](../../../runs/A_locator_r2_prepared_20261203_highres_v3/preflight.json)通过，但execution_ready=false：未进行真实processor上下文/显存/梯度检查，没有上传或启动新训练。B仍管理远程资源，GPU动态可见性有变化，A本包无任何GPU操作。增强高度相关，只有两个评估族，不能把数量当泛化能力。

## 验证与下一步

13项efficiency测试、4项训练/验证测试、3项增强测试通过；相关Ruff和compileall通过。数据全量审计与r2选定259条preflight通过，4回合固定源码摘要和初始图片核对通过。A仿真及模型调用均退出，B作业由B独立收尾。

下一阶段优先针对task1低矮盒子抓取失败设计状态确认与恢复，再固定更多任务/重复次数比较成功率；将4B按职责逐项接入：先同帧候选/短报告，再定位与持有检测，各自保留正确率/覆盖率/回退开销。已有8.84%由不含4B的精简大模型链路获得，加入4B时必须与这条基线比较，不能只对旧高开销链路宣布收益。
