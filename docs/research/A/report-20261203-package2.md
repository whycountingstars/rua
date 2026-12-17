# A第二包：真实LoRA试验、标注复核与跟踪反例

本轮已把定位监督链路实际跑到GPU训练与固定前后对照。执行流程通过，定位验收失败，适配器不接机器人。最重要的结果是：格式合规、loss下降、回答变短，都不能代替“选中正确目标”。

## 真实训练与配对结果

从42张原始仿真RGB生成对齐仿射、亮度和合成遮挡变体，共252文件/250独特像素图、1992查询；同一BDDL族所有后代保持同组。图像遮挡同时扣除所有物体mask，并将遮挡深度置NaN。它们高度相关，不能称1992个独立场景。最终固定128训练、16验证、16测试，按mask内点给四字段短JSON监督。

固定原版PyRUA GRPO 4B、BF16、单张207 RTX3090，只训练最后8语言层的低秩分支，rank8/alpha16，3,809,280可训练参数，64 optimizer steps、每步累计2样本。视觉和base冻结；适配器独立保存，base两份大权重训练后整文件SHA仍匹配原清单。总流程777.35秒，峰值allocated约9564.30MiB，adapter保存/重载核验通过。

| 指标 | 训练前 | 训练后 |
| --- | ---: | ---: |
| 严格四字段格式 | 0/32 | 32/32 |
| 验证可见目标选点命中 | 0/7 | 0/7 |
| 测试可见目标选点命中 | 0/8 | 1/8 |
| 训练后输出分布 | — | unknown 31、visible 1 |
| 输出token | 2475 | 919 |
| 32请求推理墙钟总和 | 229.13s | 100.65s |

缩短输出来自大量拒答，不能称推理/成本优化成功。输入token前后均6536；没有大模型端到端回合，更没有证明节省主规划器token或提高任务成功率。

训练前0格式与B的21/24不矛盾：本轮是256图、图先文本后、新任务与变体，B是原1024图、文本先图后。原响应常为围栏包裹的list、bbox_2d或额外字段；不能用这次条件同时变化的数据断言单一原因，也不能归因为GRPO损伤。唯一有效配对是本轮相同输入在适配前后比较，正式成绩不剥围栏、不改坐标。

另一个统计陷阱已经显式纠正：所谓validation_loss 0.8124→0.0243只测了预固定验证前4条，分别是1 absent与3 unknown，完全没有visible。reviewed报告列出了它们；这个loss不能代表全验证集，更不能代表定位。这次实际失败是后续采样和全类评测必须防止的反例。

证据：

- [预固定计划](../../../runs/A_locator_pilot_plan_20261203_v1/plan.json)
- [完整训练与适配器元数据](../../../runs/A_locator_20261203_r1_results/result.json)
- [复核后的前后评分与全部限制](../../../runs/A_locator_evaluation_20261203_r1_reviewed/summary.json)
- [训练与定位图](../../../runs/A_locator_evaluation_20261203_r1_reviewed/pilot_review.png)
- [全部16个测试查询图](../../../runs/A_locator_evaluation_20261203_r1_reviewed/all_test_queries.png)
- [资源退出与base完整性检查](../../../runs/A_locator_20261203_r1_results/final_check.txt)
- [本地适配器与完整性清单](../../../runs/A_locator_20261203_r1_results/artifact_manifest.json)

适配器已完整取回本机，共15,271,475字节，SHA256与远程训练结果一致。CPU以`weights_only=True`载入，100个张量、3,809,280个参数全部有限，键名与配置一致。此核验只证明产物完整，不改变定位验收失败结论。

## 标注与新数据

V1时序标注器在已确认held、短暂失接触、恢复一帧接触时会过早再次输出held。V2要求持续证据恢复，长时间缺证据时确认过期为unknown，不凭空补一次lifted。合成回归重现旧错例，真实5轨迹重标只把slip第267帧改unknown，事件保留；旧文件与窗口不覆写。对几何/速度阈值±25%做15组检查，最多约1.24%帧改变，仅是敏感性，不是专家认证准确率。

已追加两条放篮子正例，训练族alphabet_soup和测试族bbq_sauce均由仿真原生predicate判为true。控制器使用真值，仅用于采集标注数据；它们不是4B控制或新LoRA策略成绩。原生success与held/released/settled分别记录，前者可能先于物体释放和稳定。

- [V2重标变化](../../../runs/A_relabel_20261203_slip_v2/relabel_comparison.json)
- [355窗口V3审计](../../../runs/A_temporal_windows_20261203_v3/audit.json)
- [阈值敏感性](../../../runs/A_temporal_sensitivity_20261203.json)
- [训练族原生成功正例](../../../runs/A_trajectory_20261203_success01/audit.json)
- [测试族原生成功正例](../../../runs/A_trajectory_20261203_success_test01/audit.json)

## 固定频率的跟踪探索

同帧位置不应每帧都由自回归模型重新生成。已用稀疏光流做离线探索，首帧使用oracle mask/内点初始化，之后只读RGB，真值只评分。正常agentview抓放92/92已跟踪帧命中、滑落68/68，但抓空遮挡对照只有6/21命中，稳定跟错15帧；独立测试成功轨迹135/136命中。丢失后返回unknown，拒绝旧时间/分辨率变更。

这说明局部跟踪可很快，也会稳定跟错。其约0.5–0.8ms更新不是4B感知帧率；unknown空返回会进一步拉低整序列中位数。没有真正的4B初始化/重识别循环，也没有token收益结论。只有在目标身份核验、拒答、重检测和轨迹覆盖都评测后，才可能接到在线位置缓存。

- [抓空跟错反例](../../../runs/A_tracking_replay_20261203_miss01/result.json)
- [正常抓放](../../../runs/A_tracking_replay_20261203_success01/result.json)
- [独立测试](../../../runs/A_tracking_replay_20261203_success_test01/result.json)

## 下一版已准备，未训练

r2训练准备改为96 visible/16 unknown/16 absent，另采goal/task5验证和spatial/task5测试的22个新查询；旧r1保留集已进入开发历史，不再当未见测试集。fresh评估尚缺unknown遮挡类，须补齐后再执行。

下一次应先固定相同图像尺寸、消息顺序和提示，做原始输出校准；验证loss覆盖全部类别；同时报可见覆盖率/点位正确率、错误拒答和缺失误报。坐标token加权、分类头或离散网格都应作为独立对照，不能在看过测试后悄悄换方案。B第二包继续原版长提示/基座对照，A保持其文件与GPU作业不受干扰。

[r2准备状态](../../../runs/A_locator_r2_prepared_20261203/plan.json)明确training_started=false、gpu_scheduled=false。本轮适配器仅作研究失败/工程可行性产物，deployment_ready=false。
