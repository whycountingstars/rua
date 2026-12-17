# B 本地 RUA 第一包：预抓取候选与可观察性

**冻结说明（2026-12-08主会话/A更新后）：**本文候选草案在新反馈前按早期 C 规划制作，未准入。A 后续请求将当前阶段收敛为旧账本可观测性审计；候选及CPU synthetic结果保留历史、不继续扩展、不接入runtime，也不作为当前研究候选。新审计发现run plan称不读native success，但runtime实际把它用于episode终止和动作门控，详见[当前审计](audit-20261208.md)。

2026-12-08。按早期用户指示和 C 计划开始 B 离线技能线。只读历史开发轨迹并准备一个草案；A 拥有 runtime，主会话拥有共享 contract/evaluation 与公共索引。13:28上海本机只读检查显示 GPU PCI01 已用1420 MiB、38%；compute PID 1812因权限不足不能识别，故按他人/未知任务处理。没有模型调用、仿真、实机或动作，也未分配GPU。

## 候选边界与来源

候选为[observed visual pregrasp](../../../../deployment/local_rua/skills_candidates/visual_pregrasp/skill.json)：使用调用方绑定到当前图像的目标引用，从当前 RGB-D/标定/EEF 观测提出有限距离顶向接近点，进入预抓取区后交接给显式声明的冻结执行器。它不抓取、不放置、不确认任务成功，也不做自然语言实体消歧。目标坐标每次由当前观测产生，不保留历史场景坐标。纯函数只校验输入字段/几何，不能自己从像素证实传入的可见性、身份或位姿；这些值必须由A的可信观测模块生成并绑定同一frame，否则本proposal应返回unknown。

来源是 `runs/A_hybrid_20261204_paired_v1` 的 task0/task3 两个历史开发 hybrid 回合。两者最终原生成功，分别有4/11次感知与22/25次VLA调用；`run_episode.py` 使用 locator 检测、RGB-D、内参和相机到世界变换产生surface坐标，routing.py按有限waypoint接近并在EEF进入区域时交接。随后遥测复核又发现：虽然run plan声明`truth_for_control=false`，wrapper仍读取`simulation.success`和`env.check_success()`来终止episode、门控动作。加上CLI显式目标和`objects_dict`唯一性检查，这两个结果不构成无特权成功证据，只留下程序结构参考。

[来源审计](../../../../runs/B_local_rua_package1/source_audit.json)记录源run plan、episode及快照源码SHA，并标记目标注入/对象字典门控。真值引导轨迹 `A_trajectory_*success*` 不用于生成候选；未读主会话隐藏评测标签。候选由历史源码人工提炼，未调用大模型，模型/提示/usage记为未运行；没有失败生成请求可报告。

## 等动作能力对照与失败路径

候选给出三种纯函数策略，**都只返回proposal (`execute=false`)**，共享同一目标表面点、EEF位置、单步最大距离和handoff区域：

- ordinary：接受当前可用测量并输出下一个waypoint，不核查跨帧身份/位移一致性。
- full refresh：每个新帧重新检查身份、时间戳、坐标、相机和目标位移；移动时按新坐标规划。
- dependency triggered：检查当前帧必须新鲜有效；只在身份/相机/目标位姿/预抓取事实被标记失效时重新验证相应事实。target pose仍需当前RGB-D测量。若拿不到当前目标检测，策略不能安全判断其未变化，因此这版并没有承诺减少视觉服务调用。

参数0.75秒、confidence 0.35、两次确认、位移0.06米及接近区域取自旧routing配置；原作者同样没有证明它们是安全阈值。候选仅保留用于可比实现的阈值，不代表已标定或可部署。垂直接近只对这个顶向预抓取候选适用。

效果只以proposal是否进入预抓取区域为准；真实接近需要 A 的执行端重观测确认EEF进度。实际抓取、持有、放置、native success均不属于本技能效果。旧/重复帧拒绝；移动目标必须丢弃旧waypoint；歧义/目标换ID为unsupported；新鲜图像但几何/可达条件不明则停机报告unknown。超时/取消执行队列由A runtime处理，本候选不会声称工具调用超时即可停止动作。

## 可观察性盘点

| 事实 | 当前可能来源 | 限制/策略 |
| --- | --- | --- |
| episode/frame/camera/像素摘要 | A的仿真capture与现有日志字段 | 接口字段已有历史实现；需A确认新runtime契约 |
| 当前surface位置 | RGB目标检测＋当前depth＋intrinsic/cam2world | 深度无效、目标遮挡或instance不唯一时unknown；不读objects_dict |
| 目标引用/动作意图 | 调用方当前语义解析输出 | 历史B10/B11在新test/challenge退步，不能信任其单独授权；此候选不做语义解析 |
| 观测年龄 | 捕获单调时钟与消费时钟 | 系统/设备时钟域需显式统一，阈值待A配对校准 |
| EEF位置 | 仿真暴露的机器人状态 | 实机尚无；不同帧需要同世界坐标基准 |
| 目标移动 | 两个以上相机/时间绑定的表面估计 | 检查自身依赖视觉服务；若目标丢失不能假设静止 |
| EEF进入预抓取区 | 同一世界坐标中当前EEF及目标surface | 只代表handoff准备，不是接触或持有 |
| 空夹爪/已持有/已放置 | 本候选没有可靠观测证据 | `unknown`；禁止从闭夹/动作名推断 |
| native task success | 离线评测器/仿真原生判分 | 评分侧字段，不能进入技能控制输入 |

主要可证伪判断：因为每个bounded approach waypoint都依赖新的目标和EEF几何，dependency-triggered版本对位置仍须调用视觉；与每步full refresh的视觉成本很可能相同。它最多可能省掉能由检测事件可靠触发的上层语义/场景查询。要证明净收益，A需提供事件接口和实测分解；若事件产生本身需完整全景识别，则没有额外成本空间。

## CPU验证、服务与未测项

`runs/B_local_rua_package1/cpu_verification.json`是11个纯合成逻辑断言：新布局更改输入坐标后proposal随之改变；当前目标移动时重新规划；ambiguous/stale/repeated/changed target不返回可执行动作；错误frame摘要/类型/几何拒绝。没有仿真或模型推理，不能当资格考试或模型准确率。ordinary、full refresh和dependency触发对移动目标返回同一位置动作，支持动作预算相同；检查/重观测调用次数尚未通过runtime测量。

候选serving request是只读的观测＋参数，response只含proposal、事实来源引用、检查状态与建议状态；意图的action/target/reference/constraints/支持范围/不确定性原样随请求和响应保留，不在这里重新判定语义。不含动作队列写权限，也不能让候选文件被A直接动态载入。task0/task3历史拓扑为Windows MuJoCo＋RGB-D/calibration→进程内ONNX CPU（`source=local_onnx_cpu`，`rpc_s=0`）→VLA本地转发端口18929；同一run虽然配置了locator端口18847，但因为传入本地ONNX权重没有调用locator HTTP服务。权重SHA见来源审计。B11 4B语义模型不用于该候选。2026-12-08本机只读端口检查显示18847/18927/18929均无listener，精确服务进程查询为空；这是当前Windows的本地检查，不证明远端服务状态。13:28上海本机GPU PCI01为1420 MiB/38%，一个compute PID不能在权限内识别，因此未使用。远程GPU/服务状态未测；冷/热延迟、排队、单/并发显存也未测；不据模型规模估算24GB能并行驻留。

## 与近期方法的边界

这只是历史程序参数化及安全基线，不主张新颖：Compile Once, Run Cheap直接涵盖离线生成/冻结调用；SCAR/LOGIV涵盖typed predicate、条件验证和局部修复；ReflexMem涵盖感知证据验证，FastHarness有经验监测基线。我们的候选特意缩到A已有的 observed RGB-D pregrasp，以测事件触发能否降低完整执行成本；若只是同样做每帧视觉检查，应作为工程基线而不是论文贡献。

## 协作请求与下一步

已在 `coordination/B/requests.md` 向A请求核对候选边界、runtime observation/decision字段与只读服务接口；共享v0仅作草案。收到响应前，候选保持未admitted、不接入A runtime、不执行动作。下一步先完成静态/CPU审计和历史服务配置整理；任何远程性能探针须重新读A status、检测当下资源并明确PCI，且先配合A时段。
`runs/B_local_rua_package1/runtime_availability.json` records the dated read-only local endpoint/process check. Remote availability and GPU state were not inferred from the old B11 probe; no model probe or allocation was done.
`runs/B_local_rua_package1/cost_receipt.json` records zero model generation/probe cost in this preparation; no inference savings or performance result is claimed.
