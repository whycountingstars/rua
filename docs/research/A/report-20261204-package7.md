# 第七包：快速感知通知agent，由VLA接管

2026-12-04，A实验完整交付。**本机快速定位→agent事件→远程VLA接管已真实跑通，两个开发任务均原生成功；未证明整任务0.1倍延时或总体成功率提升。** 用户明确调整阶段范围：可见目标定位已足以开始集成，遮挡后不再要求逐帧像素定位；如果判断机械臂遮挡，发送事件给agent调用VLA。历史完整定位结果不修改，新的分阶段分母、交接质量和原生任务成功单列。

## 已实现

新增`deployment/hybrid/`路由、几何遮挡代理、agent工具分派、迟到chunk门控、远程检测服务/隧道、本地ONNX定位器与本机仿真运行器。[接口说明](../../../deployment/hybrid/README.md)、[分工](plan-20261204-package7.md)。

路由需要连续唯一类别的可靠定位（confidence≥.35），同帧RGB-D表面点与EEF几何；每次接近建议最长8cm。到达预抓取区时优先主动交接，不等待目标完全遮挡。只有接近阶段、最近位置仍有效、EEF接近该点且有arm mask或标定夹爪投影重叠，漏检才会输出疑似机械臂遮挡事件；普通丢失/过期/歧义回到重定位。

当前没有训练好的机械臂遮挡视觉分类器。`kinematic_projection_overlap`只是已知夹爪位姿的投影体积代理，明确`visual_occlusion_confirmed=false`，不冒充图像确认、不宣称抓住。事件owner=agent、agent_action=call_vla，含episode/target/frame/request_id/截止时间。agent工具执行器显式确认后才运行VLA，重复事件不再次请求，失败/预算耗尽返回REACQUIRE，成功以原生predicate为准。此原型是规则agent工具执行器，目标/任务由实验配置提供，无GPT/4B请求，不当作完整语言规划器。

RPC返回后和每个动作前检查当前request/墙钟/剩余步数/原生成功，超时不能自动重发旧请求、迟到动作丢弃。B独立复核发现预算检查原先只在RPC前，A已修复并加入整块迟到/中途预算回归。10项新路由测试通过，涵盖过期、远处漏检、无证据近处漏检、状态跳变、事件篡改与幂等调用。

## 离线真实预测回放

三条已知新布局轨迹的冻结r2预测与同帧深度/标定/EEF作为输入；真值只在路由完成后评分。269个agentview观测，三条均在目标仍可见的预抓取区产生一次交接；交接前目标27/27命中，分别真值横向距离4.42/1.57/3.03cm、高度15.0/8.3/16.6cm。242后续帧由VLA拥有，不计前段定位分母。[结果](../../../runs/A_hybrid_20261204_replay/summary.json)。

这是源仿真时间回放，0实际VLA调用/0控制动作，未重演网络和推理墙钟；只能证明本次路由时序，不能称新策略100%或任务成功。交接前分母与旧全部对象指标不同，不能直接称识别能力提升。

## 网络瓶颈与部署选择

A独立204/3D服务18847、固定r2 SHA `4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13`。真实RPC smoke模型50.05ms、往返2453ms；本机仿真首帧观测年龄2.64s超过.75s TTL，正确REACQUIRE、0动作，证据`runs/A_hybrid_20261204_remote_approach/result.json`。没有通过扩大TTL掩盖失效。

因此导出同权重ONNX到本机CPU，远程仍承担Pi0.5。ONNX静态640、opset17、无simplify，40542524字节，SHA `753de00d50f3b4475ac91e66b76d6aea8df9ad3236ffa7d6c12b471829394dbb`；导出40MB模型从现有r2另存，原权重不变。ONNXRuntime1.23.2与依赖仅隔离安装到runs，不升级共享`.venv`。最终分块与整文件SHA均通过，16个固定旧validation帧/94查询，原PyTorch与ONNX严格命中判定77/94、0改变，warm CPU p50 .172s/p95 .194s。[导出校验](../../../runs/A_hybrid_20261204_onnx_check_r2/summary.json)。原check因完整文件未到而失败保留，不用损坏模型推理。

实际同二次JPEG decodedRGB逐帧对照：[16帧配对](../../../runs/A_hybrid_20261204_locator_paired/summary.json)，remote/local命中76/94，0改变；这与原77差1来自不同图像再编码，不能混为同条件。warm remote HTTP p50 .922s/p95 2.6718s，本机CPU .172/.194s，比例.18655/.07261。证明此16帧条件下感知长尾明显改善，中位数还不是.1，更不是整任务十倍。GPU计算与CPU计算不同硬件，收益主要是部署位置/后端/网络的组合，不单归因ONNX。

最初SFTP逐块取回慢，精确停止自己的fetch并保留部分；改SSH原始流，首次200s期限只下载约15MB，保留并按字节续传600s。第二次流提前终止，整SHA检查拦下末尾缺41276字节（前38块SHA均正确）；改按预期字节数读取、续取末尾后整SHA通过。所有不完整文件/失败保留，没有重下载完整权重。开发baseline与该传输并行存在链路竞争，不能用这次baseline作无条件正式速度基准。

## 已完成真实VLA开发回合

B恢复固定PyTorch Pi0.5 LIBERO-130、主权重7.47GB完整SHA通过。首次读取JuiceFS EIO失败保留，r2重开分段读取整SHA成功，模型load102.81秒；204/B2、端口18927，A不操作其服务进程。真实4次保存双RGB/state只读推理见B记录，动作返回5×7；模型热推理约.95–.98s，但RPC6.99–16.52s。协议见[B7交接](../B/B7-vla-handoff.md)。

A `task0/seed0`开发VLA-only回合：170环境控制步、34次VLA RPC，**原生任务成功**，control225.281秒、RPC222.013秒、动作3.191秒。[原结果](../../../runs/A_hybrid_20261204_dev_baseline_t0/result.json)。原RLinf双RGB180度旋转和8维state与r2定位用的竖直翻转RGB/标定分开；动作交同一原生LIBERO OSC控制，接近建议有base坐标转换，不读取对象GT位置。

此回合有ONNX下载链路竞争，仅开发连通/控制证据。目标为配置提供，没有GPT/4B推理，不能声称token比例或4B收益，不与后续75秒直接构造路由/压缩因果收益。

B另建无损zlib透明relay18929，本地与远端HTTP原字节SHA核对一致，524935B→215376B；不改变输入像素/模型或动作。两次保存图探针RPC4.616/3.479s，仅不同时段开发诊断。固定pair双方都用18929，消除端点选择差异。B实际源码核查底层action_horizon=10，当前RPent执行前5步；可研究返回10步，20/25需要改变生成horizon，不能称无损去截断。此次实验保持5步不变，未重启当前服务。[B报告](../B/report-20261204-package7.md)、[10步提案](../B/B7-chunk-proposal.md)。

## 无大文件传输竞争的冻结成对实验

事前冻结task0seed0与task3seed0、顺序baseline0→hybrid0→hybrid3→baseline3，独立进程、同初态、同压缩端点18929，600控制步/120chunk/300秒预算；计算范围包括感知、接近、VLA往返与动作，排除reset/加载/health，另记完整wall。[原计划](../../../runs/A_hybrid_20261204_paired_v1/plan.json)、[所有回合](../../../runs/A_hybrid_20261204_paired_v1/episodes.json)、[独立审核](../../../runs/A_hybrid_20261204_review/summary.json)。

| 任务 | VLA-only | 分阶段感知＋agent＋VLA | 成功任务时延比 |
| --- | --- | --- | --- |
| alphabet soup（0） | 原生成功；99.985秒；27 RPC；131步 | 原生成功；75.312秒；22 RPC；127步 | .75323 |
| bbq sauce（3） | 300秒预算结束失败；实际302.125秒；81 RPC；400步 | 原生成功；94.125秒；25 RPC；188步 | 不计算：基线未成功 |

两个hybrid分别调用4/11次本机定位、执行16/64步接近控制和1/2步确认动作，各一次agent事件/一次分派。最终27/22/25/81次VLA请求形状均5×7，所有实际动作与账本一致。task3基线最后一次RPC跨deadline，返回5动作全部丢弃、没有越预算继续控制，服务器请求不被假定取消，保留耗时。

两任务初始RGB SHA与8维机器人state分别完全相同，控制关键7个文件SHA与输出前计划一致。两非控制helper `benchmark_locator.py`/`run_paired.py`在父driver运行期间仅lint换行/局部命名，不覆盖原master计划或任一回合源码；B独立审核区分字节/AST差异，不声称所有helper字节不变。

这两个开发样例hybrid原生成功2/2、baseline1/2，只是具体样例结果，不能以此估计总体成功率。task0成功耗时减少24.68%；task3超时是失败，不能称“比302秒成功快3倍”。汇总耗时比.42137包含一个失败截尾值，不是成功任务加速因子；整任务0.1验收不通过，完整episode wall比也单列。

![同端点成对任务耗时](../../../runs/A_hybrid_20261204_review/task_latency.png)

两次真实交接均为`pregrasp_region_reached`，目标仍可见；实际没有走`possible_arm_occlusion_near_target`分支，后者只有合成回归支持，不能声称已验证视觉遮挡触发闭环。接管后不逐帧调用定位器阻塞VLA，agent工具执行器保持request_id/预算/原生完成门控。

![初态、交接时刻与终态](../../../runs/A_hybrid_20261204_figures/handoff_scenes.png)

图中原始policy图为显示一致做水平镜像，标定/模型输入未改。成功来自原生predicate而非看图判断。来源和frame/request_id均在同目录JSON保存。

## 验证、边界与收尾

51相关测试（10hybrid、26perception、15efficiency）、源码AST/Ruff、文档链接及ONNX整SHA在最终清单复核。全部四回合动作/RPC/native、两初态和7个控制源码SHA通过A独立复核，B还提供单独审查。无实际GPT/4B调用，不能给本包token减少比例；研发与模型服务成本不为零、与运行期语言token分开。

A远程r2服务204/3D及本机18847隧道已按精确argv停止，本机仿真全部结束。B已于15:00:58核验服务、无损relay、两个本机通道全部释放：B2回1MiB/0%，无compute/tmux/任务脚本，18927/18929连接拒绝。[B最终核验](../../../runs/B7_final_probe_20261204/final_validation.json)。示例端点当前不在线，下一实验须重新检查/启动，不能因报告列有端口而当作可调用。所有原/新模型与数据保留，原通用candidate不全局改为可动作。限定配置见[hybrid profile](../../../deployment/hybrid/profile.json)。

B的[全部四回合独立审核](../../../runs/B7_all_pairs_review_20261204_final/summary.json)无验收错误；严格初审曾把非控制helper变量重命名报告为AST差异，原失败审查保留，最终只在特定变量归一化后确认语义一致，不宣称原始AST完全相同。[最终请求账本](../../../runs/B7_accounting_final_20261204.json)共195次模型请求＝B独立6次＋A开发34次＋固定4回合155次，索引连续、返回全有限；162条relay HTTP的双端原字节SHA与长度一致。完整运行期VLA、失败探针与开发成本保留，不只计成功回合。

A最终[机器核验清单](../../../runs/A_hybrid_20261204_review/final_validation.json)：51测试、23源码AST/Ruff、文档链接、ONNX整SHA通过；图表和交接场景图实际查看。

后续优先验证原horizon内10步动作返回、继续压缩RPC开销、扩大不同任务族与遮挡交接反例；保持成功后才追.1，不再以遮挡后每帧像素命中阻塞当前阶段。当前只在暂停物理等待RPC的仿真跑通，无现实机器人延时/鲁棒性认证。
