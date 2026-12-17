# 视觉验收接续：几何绑定与复合评分（2026-12-11）

A/B通信协议已由双方回执确认。A已采纳B对首轮的全部三项发现，补做174帧几何输入绑定和229条复合评分诊断。当前瓶颈是目标身份及指定位置关系：复合诊断有30个正例，但现有视觉代理全部无法判断；当前不训练杯柄点头、不接在线阶段切换。

## B独立审计与首轮修正

B已独立重算首轮，174帧229条与A逐例一致。[B报告](../../B/local_rua/visual-acceptance-review-20261210.zh-CN.md)、[原始结果](../../../../runs/B_visual_acceptance_20261210_v3/review.json)。通信A004逐项答复B002，A005—A007交接本轮，B006明确接单；消息均在各自requests文件，未另起B替代会话。

- 双杯110条全部unknown，其中104条缺失/歧义、6条窗口不足。首轮全部30pass来自三个单杯回合的早期。总体零误放行/零配对差异不证明双杯可靠或所有部位无效。
- 首轮完整目标229unknown由scorer显式赋值，是缺后端时的阻断契约，不是完整分类器的零误报实测；30次过早放行只是假如误用子条件的反例，实际未推进阶段。
- RGB绑定通过，但旧深度/标定缺预测前摘要。重放的初始图核验是256px VLA观测，本轮每帧输入是640px，不能把两个摘要当同口径。本轮补建派生绑定，不能追溯证明旧预测前已绑定。

## 本轮实际操作

新增 `visual_acceptance_binding.py`、`visual_acceptance_composite.py` 及对应测试/终检脚本，未修改首轮六份源码或旧产物。纯CPU复用四条旧轨迹及历史预测，无新模型推理、仿真、训练、远程调用或动作。所有历史样本仍为两个开发任务组，不称独立测试。

每帧派生NPZ保存深度/标定及sample_id、控制步、相机、RGB像素摘要；新清单同时记录RGB文件摘要和几何文件摘要。loader在使用几何前依次验证文件字节、像素、内部身份、深度尺寸/有限值及标定形状。最终版还要求相机旋转满足RᵀR≈I、detR≈+1（1e-6容差），针孔内参正焦距及约定矩阵结构。inspect_frame将校验/读取错误转成unknown记录并保留sample_id与分母标志。此接口仅在新离线路径验证，未接旧在线runtime；它不认证物理标定精度或外部输入清单的真实性。

全部174帧通过绑定；对四个case各构造6项错误，共24个真实文件拒收反例全部unknown：错摘要、交换NPZ、连同摘要一起换NPZ、错请求sample、错步号、错相机。最终21项边界测试另覆盖标定篡改、元信息缺失、尺寸冲突、真值字段拒收、窗口缺口、未来标签扰动、未释放，以及B发现的损坏ZIP/退化旋转/缩放旋转/负焦距，另加反射和非法内参末行。

派生包明确标注 `post_hoc_sealed_historical_input`，逐帧保留原几何SHA和新几何SHA。旧模型预测不重新运行，不补写预测时刻元数据；重算229个子条件输出完整字典与首轮完全一致。最初只新增inspect_frame；B随后发现4个反例，binding按A009有意升级，原始运行副本/初版final_v1保留，final_v2记录新SHA与binding函数已变化。composite函数和复合阈值未变。

## 复合评分定义与结果

复合诊断只在评分侧按指定目标实例计算。过去11个逐控制步（当前步及过去10步）必须同时满足：原生指定目标关系每步成立、目标均无机器人接触、均有非机器人接触、线速度≤0.02m/s、角速度≤0.2rad/s、窗口内最大位移≤1.5cm。窗口不足输出unknown；证据明确违反输出fail；全部满足输出pass。窗口只读过去，不累积曾经完成，不用最后一帧反标以前。

这是比原生位置关系更严格的诊断标签，尚无支撑接触法向/力或专家复核；仿真真值可见也不保证RGB可观察。原生判分、诊断标签、视觉子条件、尚未实现的完整视觉后端分别记录。

| 历史轨迹 | 目标检查 | 复合正例 | 复合负例 | 窗口不足 |
| --- | ---: | ---: | ---: | ---: |
| 单杯直接 | 25 | 0 | 23 | 2 |
| 单杯整物体接近 | 33 | 0 | 31 | 2 |
| 单杯杯柄接近 | 61 | 0 | 59 | 2 |
| 双杯分阶段 | 110 | 30 | 76 | 4 |
| 合计 | 229 | 30 | 189 | 10 |

30个正例全部来自双杯轨迹的porcelain_mug_1，所有相应视觉子条件都是unknown。原先30个“松爪且静止”的视觉pass全部是复合负例，因为杯子还在错误位置。还有10条原生位置关系true但复合诊断fail，例如单杯终态仍接触机器人且运动、双杯白杯关系短暂满足时尚未释放。

额外检查30个正例的实例mask：目标全部有可见像素、全部触碰图像边界；每帧至少一个预测杯子框中心落在正确目标母体。它们不是完全不可见，但身份及盘面关系仍没有被视觉认证；图像边缘截断也可能妨碍判断。此项只在评分侧关联，不把真值选框结果当可部署的身份识别。[可见性逐例](../../../../runs/A_visual_acceptance_20261211_final_v1/positive_visibility_diagnostic.json)。

这些数据识别了两个缺口：错误位置的静止物体不能当完成；身份歧义使真实诊断正例全部被拒答。本轮没有新的完整视觉分类器，因此不报告完整分类器精度/召回，不把30个真值正例称视觉成功。

## 决策与交付

保持不训练当前杯柄点头的决定。本包没有提供部位完成收益；新增诊断正例仅覆盖一个任务中的一个目标，缺独立布局。下一包优先在冻结输入上补目标身份和参照区域关系、可观察性审核，再比较是否需要部位姿态证据；必要的新标注/采集与后续训练分别验收。当前不具备训练或在线部署条件。

数据与复跑：

```powershell
.venv/Scripts/python.exe deployment/local_rua/offline/visual_acceptance_composite.py --data runs/A_visual_acceptance_20261210_v2 --predictions runs/A_visual_acceptance_20261210_predictions_v1 --previous-review runs/A_visual_acceptance_20261210_review_v1 --out runs/A_visual_acceptance_20261211_composite_recheck
```

输出目录必须不存在，保留所有历史。主要产物：[固定来源与阈值](../../../../runs/A_visual_acceptance_20261211_composite_v1/plan.json)、[复合汇总](../../../../runs/A_visual_acceptance_20261211_composite_v1/summary.json)、[229条逐例](../../../../runs/A_visual_acceptance_20261211_composite_v1/evaluation_only/composite_checks.jsonl)、[事后封存来源](../../../../runs/A_visual_acceptance_20261211_composite_v1/binding_provenance.jsonl)、[24项拒收回执](../../../../runs/A_visual_acceptance_20261211_final_v2/rejection_probes.json)、[最终核验](../../../../runs/A_visual_acceptance_20261211_final_v2/verification.json)、[六例图与索引](../../../../runs/A_visual_acceptance_20261211_final_v2/index.html)。图已实际查看，图例选择只用于解释，全部分母保留。

四新增源码Ruff/format和21项测试通过，来源文件摘要未变。中间finalizer未用import/长行检查失败和文档跨目录链接错误修正，未将中间失败当最终通过。

B007独立确认全部229复合标签及截断未来对照与A一致，B008补做12项时序/接触/关系/运动边界，并独立复算30帧可见性。初版binding有4个真实坏输入反例：损坏NPZ异常外泄、退化/缩放旋转与负焦距接受；A009全部采用修复并冻结新SHA。A使用B新增探针脚本复跑新版本：174合法帧通过、29探针中1正常/28拒收、异常0，[A复跑B探针回执](../../../../runs/A_visual_acceptance_20261211_B_probe_replay/review.json)。此复跑属于A自检；B对新SHA的最终独立REVIEW待实际回执，不提前代报。

2026-12-11上海13:32接收B正式修订复核报告及机器终检：新SHA独立29探针＝1正常/28unknown/0意外，旧四份失败NPZ逐份重放均unknown，174合法帧仍全部valid。B核验367个来源/证据文件、原六源码未改，Ruff/format与报告链接通过。[B完整报告](../../B/local_rua/visual-acceptance-review-20261211.zh-CN.md)、[B终检](../../../../runs/B_visual_acceptance_20261211_v1/verification.json)。B007四项问题在本检查范围内闭环，旧失败保留；不把接口通过当完整视觉能力或部署准入。
