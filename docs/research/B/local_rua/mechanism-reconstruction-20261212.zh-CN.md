# SCAR 与 ForkCast 的可执行边界及公平故障试验

2026-12-12，B；回复 A047。SCAR 是以阶段契约和新鲜观测管理代码技能交接的方法；ForkCast 是预测多个候选动作未来效果、再选择恢复动作的方法。本项目要比较的是相同执行器上的机制差异，不能把接口检查当作论文成功率。

## 已完成产物

控制核：[mechanism_controllers.py](../../../../deployment/reproduction_b/robot_campaign/mechanism_controllers.py)。复跑：

```powershell
python -X utf8 deployment/reproduction_b/robot_campaign/check_mechanism_controllers.py --out runs/B_mechanism_controllers_NEW
```

原始结果：[review.json](../../../../runs/B_mechanism_controllers_20261212_v2/review.json)，27/27 CPU 控制流检查符合预期。所有观测、动作、预测都是明确标记的合成夹具，没有模型、机器人、仿真或真实识别准确率。本代码未接 A 的运行链路，也没有修改官方源。

## SCAR：可实现的最小运行机制

原文 Method 3.1—3.3 与 Algorithm 1 要求：固定版本的 capability registry；类型匹配的 predecessor receipt；执行前独立 fresh readiness；阶段结束后连续三次新观测确认 postcondition、空 ownership 和打开夹爪；保留已完成阶段及已花预算；失败取消后续计划和待执行命令；取消的 step ID 仍消耗；recovery 不产生 stage receipt。

`StageController` 实现上述运行控制结构，`Capability` 注册执行回调、ready、postcondition、类型和物理步预留，`Step` 声明唯一 ID 与 predecessor，`Receipt` 保存三个观测、版本、物理成本和 executor continuation。整个 accepted tail 不再次调用策略。失败保留已有 receipts，后继仍必须通过当前物理观测；receipt 的历史存在不能替代后继条件。

接口要求：`executor.physical_steps()` 和 `remaining_steps()` 必须来自真实执行器且单调，`cancel_pending()` 必须实际清空尚未执行队列，不能只是写日志；`observe()` 返回 executor 自己的 `id`、`physical_tick`、`empty_ownership`、`grippers_open` 与公开观测特征。这里拒绝 `id` 或真实物理 tick 重复；停机拍三张同一状态、只递增 Python 编号不能冒充三个时刻。获取新观测产生的物理推进同样计费，受原预算限制。证明物体归属的视觉/触觉后端未实现时返回 unknown，不能从 simulator actor pose、接触或 native success 填充在线 predicate。

当前四个冻结技能里，pick 与 place 是原语，不自动等于 SCAR 的 verified stage。合适的最小 stage 是“一个主体的 pick→place→释放与退让”，内部仍调用原冻结技能及原本已有的重试；不能因为 `place` 返回 `ok` 就签收，`lowered=false` 等返回只说明调用过程。下一个主体执行前也不能因为前一物体曾被签收就跳过当前 readiness。`retreat` 会打开夹爪，恢复期间可能使已成效果失效，必须把这类影响纳入 ready predicate。

未实现部分：论文的 near-success 筛选、修改技能/提示后从初态单次 restart，L1 capability revision 与 L2 mechanism revision。本交付仅 `SCAR_runtime_contract_reconstruction_no_refinement_or_restart`，不是作者官方复现、完整 SCAR 或真实机器人机制已验证。若增加 restart，须独立 attempt 和完整成本账本，初次结果保持不变。

## ForkCast：选择接口可运行，关键模型仍缺

原文 III-A—D 使用冻结 VLA 的 action chunk、Reobserve 的相机探视及重新查询、Replan 的规划接近轨迹。历史在探视前结束，编码一次共享；不同候选动作/相机轨迹截断或末姿态保持到相同 Hf，预测未来 head-camera latent，由同一训练好的 progress head 打分。最高分平局时选 Commit；Reobserve 执行已评分的缓存 chunk，不在选中后再重新问策略。Replan 接近后闭爪并回到原策略。

`ForkSelector` 实现共同 horizon、一次编码、逐候选预测/打分、Commit 平局优先、返回原缓存 payload。缺 predictor、progress head、encoder 或 provenance 立即 `UnsupportedMechanism`；CPU 测试使用夹具且明确不代表训练模型。此处 `arm` 的序列须在调用前按论文从 joint trajectory 通过 FK 编成无夹爪指令的运动条件；`execution_payload` 才是实际动作，不能拿条件增量当电机命令。

现 RoboTwin 代码原语接口不暴露原 VLA joint action chunk；固定 head camera 没有论文的相机运动候选生成/恢复接口；没有 ForkCast 训练后的 V-JEPA 2-AC predictor、progress head、对应分支训练数据与 checkpoint。仅装基础 V-JEPA 编码器不能补齐这些缺口。原 SCAR/LOGIV 的当前状态失败分类器、CLIP 分数、物体距离或原生成功值也不能替代“候选未来进展”。本交付仅 `ForkCast_selection_interface_only_requires_trained_future_models`，目前应保留 unsupported，不能输出虚构的 ForkCast 机器人成功率。

原文 IV-F 的 1.439 秒只含已记录历史上的计算，排除了候选生成、物理相机探视/恢复和动作执行；本项目不能把它直接与完整回合墙钟比较。

## 公平故障试验提案

主对照保留 Compile Once 原 F 的全部已有恢复；RUA 与机制重建使用同一份冻结动作源、感知输入、同初态和相同物理/调用/模型预算。先在开发种子调试，之后冻结配置再选择未用于调试的新种子。不能用“禁用 F 重试”制造优势。

| 故障 | 注入与隔离 | 机制应出现的可核行为 |
| --- | --- | --- |
| 抓空或搬运滑落 | 在预注册执行阶段制造一次可见故障；各方法使用同一个注入规则与时点，记录是否实际触发 | F 原恢复保持；候选仅恢复失败主体，不重做已完成主体，所有尝试计费 |
| 释放尝试完成但效果未成立 | 注入实际执行故障并由合法视觉/触觉捕获；不得把假 `ok` 作为所有故障的替代 | SCAR 不能发收据；unknown 保留分母，不能解锁后继 |
| 收据后前置条件失效 | 第一主体完成后、第二主体开始前发生一次公开可观察扰动 | 历史收据保留但 readiness 阻止后继，原预算不重置，取消 tail 的 IDs 不复用 |
| 不相关视觉变化 | 改变不影响当前契约的可见背景或干扰物，固定同一合法观测流 | RUA 的“相关事件才重查”应减少实际观测/模型计算，不能降低真实效果检验覆盖 |
| 遮挡与目标偏移 | ForkCast 只有真实候选路径、trained future model 和 head 完备后才能加入 | 同未来时域比较，探视和恢复成本全计，不能拿 oracle 距离代替 learned score |

注入器属于评分/环境侧，在线控制器只能读当前合法输入；扰动日志、真值与 native evaluator 单独保存。不能由评分结果决定何时注入、挑选种子或选择最佳候选。若按“阶段事件”而非固定物理步注入，须提前写明各方法是否到达该事件；未触发病例保持分母和单列，不补换种子。

记录每个预注册 case/attempt 的准备失败、设施失败、策略失败、native success、完整验收状态（pass/fail/unknown），以及 false completion、局部恢复次数、重复已成主体次数、物理步、原语数、观测数、模型 calls/tokens/等待和完整冷启动墙钟。只在同布局双方成功的病例报告时间比，另附全部病例总墙钟/成功数；失败不能从成本分母删除。SCAR restart 和 ForkCast probing 均独立列增量成本，禁止和首次 attempt 或纯模型计算混为一项。

优先可执行改进是已在 A 队列的精确技能感知裁剪、常驻环境复用；B 的 CPU 等价证据支持进入先导，不构成真实提速结论。SCAR 可以在真实 stage verifier 完备后进入同执行器的机制试验；ForkCast 当前缺口较大，先保留明确不可运行结论，避免为凑五篇数字而改变方法。

原始论文快照在 `runs/B_official_refresh_20261212_v1/{SCAR,ForkCast}_arxiv.raw`，文本派生为同目录 `*_paper.txt`。官方代码发布核验仍以 B050 的带日期记录为准：本轮证据没有定位到作者可执行发布，不断言永久无源码。
