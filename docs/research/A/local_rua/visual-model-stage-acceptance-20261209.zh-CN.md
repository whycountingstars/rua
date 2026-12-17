# 专用视觉模型阶段验收试验（2026-12-09）

## 职责调整

4B 是用户预想中的语义整理模型，目前还没有接入这条运行链。当前在线阶段计划由 GPT-5.6 生成，JSON 中带目标类、外观线索、关系、参照物和完成条件。阶段视觉验收独立使用专用本地 YOLO11s-seg-r2 检测器在主相机和腕部相机中找出已知类别，关系由几何规则计算。当前在线验收不调用 GPT 或 4B 作视觉判断。

当前 YOLO11s-seg-r2 是闭集检测器，只认识固定类别表。此版本包含 alphabet_soup、cream_cheese、basket 等 LIBERO 类别，但没有 wallet 或一般 cardboard box。若目标类别或外观属性没有模型覆盖，检查返回 unknown，阶段不会被接受。对 `inside` 的第一版检查要求两视角类别唯一并同时满足二维区域包容；该几何仍需新布局审计。

## 离线双视角历史帧重放

在一条旧手工脚本轨迹的四个阶段边界上，每个边界分别处理 agentview 与 wrist，共 8 次本地 CPU 推理，实测共 1.469 秒、均值 0.184 秒每视角；对这四张图的阶段结果 4/4 与冻结判断相符：两个目标篮外判 fail，放入篮中判 pass。模型不产生 token。它不是新任务测试集，测试数据来自一条开发演示，不是独立样本，也不能估计总体成功率。

## 在线 staged 试跑

沿用 LIBERO-PRO `libero_10` task 7 seed 0，以人工之外 GPT 自动拆解的两阶段计划运行。GPT 输出汤罐与奶酪盒的 acceptance_goal；π0.5 继续负责物理操作；两个相机的本地 YOLO+几何规则单独验收。

首阶段在第200步通过视觉验收，随后第二阶段长期未通过：在预算耗尽时奶酪盒检测框位于篮筐检测框外，因此阶段被标记 unresolved。末端仿真原生成功为 false。这与模型没完成第二个物体的画面证据一致，说明 verifier 至少能挡住这次“不应接受”的阶段；不证明它能稳定验收其他布局。精确模型输出、图像SHA、bbox和事件见[goal_checks.jsonl](../../../../runs/A_online_staged_yolo_20261209_v1/visual_goal/goal_checks.jsonl)及[episode结果](../../../../runs/A_online_staged_yolo_20261209_v1/result.json)。

在线预算 600 秒，执行570步，π0.5共115次调用，合计模型等待581.470秒（π0.5 564.064秒、规划模型15.453秒、本地视觉模型1.953秒），仿真 step 调用总耗时6.823秒，语言模型 token 4520（视觉检测器不计 token）。最终状态 `stage_unresolved`、原生成功 false；此结果是失败回合，完整失败历史保留。

## 已识别风险

- 当前 `inside` 在 agentview 使用深度图将物体分割锚点和参照物 bbox 投影到世界坐标；wrist没有该相机标定，仍使用二维 bbox 几何。不同相机的投影、容器开口遮挡和参照物完整容腔几何需要专门校准。
- 静态历史帧重放中第二物体刚落入时一次 pass；随后的在线相机帧中它曾被判 fail。系统因此没有接受失效状态，但这暴露了边界处的相机/落稳问题。
- “settled/stable”不能由单次视觉验收证明。当前执行器对这类目标返回 unknown；需实现固定时间窗的持续稳定判据。`on_top_of` 关系尚未校准，当前关闭为 unknown。
- 奶酪在线回合长时间位置无进展且反复调用 VLA，出现预算耗尽。需要把视觉状态与卡住检测接上受限恢复，而不能仅靠多次重复同一句话。
- `approach` 入口和新的几何 verifier 需共用同一 ONNX 权重实例，避免重复加载和视觉延迟；本次试跑未开启 `--approach`。

## 下一步

先构造多个任务/布局和正负关系边界的离线盲测，分别统计每阶段误接受、误拒绝、unknown、检查延迟和双相机不一致。完善容器内部区域/三维几何及时间稳定证据，然后再扩大在线 staged episode。未知类别（如蓝色钱包/箱子）必须使用覆盖该类别的专用检测模型并独立验证，不能由4B语义回答替代视觉证据。当前只证明一个 LIBERO-PRO 开发任务中的阶段管线可以在线运行，没有和 RPent 做严格配对比较。

## 证据与代码

- 在线运行：[完整回合](../../../../runs/A_online_staged_yolo_20261209_v1/result.json)、[事件轨迹](../../../../runs/A_online_staged_yolo_20261209_v1/events.jsonl)、[视觉检查与图像](../../../../runs/A_online_staged_yolo_20261209_v1/visual_goal/goal_checks.jsonl)
- 离线几何重放：[四帧结果](../../../../runs/A_visual_geometry_20261209_v5/summary.json)
- 实现：[goal JSON 验证](../../../../deployment/local_rua/runtime/planner_client.py)、[目标关系/本地模型检查](../../../../deployment/local_rua/runtime/visual_goal_verifier.py)、[双相机采集与 ledger](../../../../deployment/local_rua/runtime/visual_goal_verifier.py)、[在线循环](../../../../deployment/local_rua/runtime/online_pipeline.py)
