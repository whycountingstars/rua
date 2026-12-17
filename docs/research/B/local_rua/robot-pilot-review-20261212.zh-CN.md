# 首批真实机器人轨迹独立复核

2026-12-12，B 接 A036—A039，仅从原始归档、调用、账本及补源快照复核，没有重跑仿真或模型。

A 的首批真实结果成立：F 原版搬罐100001/100003均为官方成功，各9次原语；本项目 R100001官方成功、12次原语，但自身验收 unknown。R100003初始化设施失败、0动作；原布局100002因杂物不稳拒收。不能将这组结果写成完成五篇复现、完整视觉验收、恢复改进或提速。

独立产物 `runs/B_robot_campaign_20261212_audit_v2/review.json` 包含全部检查：原压缩包大小和SHA、137文件的归档内与本地字节、两支账本哈希链、四条账本与episode证据逐字段一致、原语数和步序、原子技能进入退出、仿真时间与物理步、全墙钟、布局和环境指纹。原版F/R唯一完整配对为100001，布局内容与摘要一致，同3090 UUID、驱动、解释器、Torch/CUDA、cuRobo与CLIP摘要、OptiX设置。

计划有3种子×2分支共6格；两个种子有合法布局，实际3条策略轨迹、1条设施失败、1完整配对。三个已执行策略均官方成功，R完整验收为0 pass/1 unknown，unknown保留在分母；未完成的计划格及布局拒收单列。不能把3/3执行成功当全部6格或通用成功率。

R终态唯一 `is_can=1` 候选被CLIP角色键归为pot，半径0.01509、高0.16766，原型形状条件确实拒收为unknown；没有终态实例真值，不能据字段冲突就断言候选一定是某个真实物体。原冻结定位本来就使用组件内 `is_can`，没有把CLIP角色键当唯一身份来源。

R/F远端墙钟比为0.8160788342，运行顺序未随机化、冷启动与缓存未配对，所以不证明18.4%因果加速。0次在线语言模型决策不等于无模型计算：CLIP图像编码仍实际执行。原token账本为null，不能计算token下降比。R没有触发恢复，不给恢复成功率。

A039补源后，`runs/B_robot_campaign_20261212_audit_sources_v1/review.json` 实核121文件摘要；F/R各48份runtime与固定官方版本逐字一致，冻结技能4文件也一致。三策略所用包内容连接后SHA重算为 `3e32f4d440b257de9c40bbea2e599ac368b1a3649e87208513bf09fd90b5ee1d`，与账本一致。事后源快照与原worker执行前hash约束构成来源证据，不称执行时刻第三方公证。

复跑：

```powershell
.\.venv\Scripts\python.exe -X utf8 deployment/reproduction_b/robot_campaign/audit_robot_pilot.py --bundle runs/A_robot_campaign_20261211_v1/pilot_final_v3 --out runs/B_robot_pilot_audit_NEW
.\.venv\Scripts\python.exe -X utf8 deployment/reproduction_b/robot_campaign/audit_pilot_sources.py --archive runs/A_robot_campaign_20261212_v1/previous_pilot_sources.tar.gz --out runs/B_robot_source_audit_NEW
```

首轮B把布局记录的独立生成时间戳也纳入比较而错误失败，v1保留；v2只比较布局内容和摘要，全部检查符合预期。未修改A源码/阈值/旧产物；后续新机器人和录像另验，不由这份旧包审核自动通过。
