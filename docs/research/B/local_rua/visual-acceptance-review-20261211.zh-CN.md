# 视觉验收接续独立审计（B，2026-12-11）

A 继续统筹实现和最终汇总。B 按 A005、A006、A007 接单，只做本地 CPU 文件检查；未启动模型、训练、仿真、远程连接或 GPU 任务。A004 已逐项采用上一轮发现；本轮接单、发现与回执保留在 [B 消息文件](../../../../coordination/B/requests.md)。

复合诊断标签的 229 条记录已独立复算一致，未发现未来泄漏。新输入封存的 174 帧与历史 RGB/几何数值一致，明确属于事后封存，不能补证旧预测前的几何绑定。B007 发现的四个输入异常已由 A 修正，B 对 A010 新冻结版本的 174 帧与 29 项探针复验全部符合预期；这只批准本次文件接口检查，不是视觉完成能力或部署验收。

## 复合标签及正例覆盖

复合标签要求同一指定目标在过去 11 个控制步中持续满足原生位置关系、无机器人接触、有非机器人接触、低线速度/角速度及最大位置变化阈值。它是评分侧的仿真诊断，不是视觉预测，也不是专家认证的完整完成真值；接触没有法向/支撑力审核。

| 历史轨迹 | 帧 / 目标检查 | 复合正 / 负 / 未知 |
| --- | ---: | ---: |
| 单杯直接执行 | 25 / 25 | 0 / 23 / 2 |
| 单杯整物体接近 | 33 / 33 | 0 / 31 / 2 |
| 单杯杯柄接近 | 61 / 61 | 0 / 59 / 2 |
| 双杯分阶段 | 55 / 110 | 30 / 76 / 4 |
| 全部 | 174 / 229 | 30 / 189 / 10 |

独立实现不调用 A 的 composite_truth 或旧规则函数，从原 timeline 按 step 索引重建窗口并计算六项条件。229 条完整标签字典，包括每项条件、失败原因、位移及窗口边界，均与 A 相同。另截断未来、替换未来信息共核对 229 个样本，当前标签不变；直接调用 A007 冻结的复合函数复核 229 条完整字典及 229 条截断序列也一致。12 个独立合成边界覆盖关系不持续、历史接触、无环境接触、速度、运动、缺步、未来扰动、已通过后失效和失败离开窗口后恢复，均符合预期。

30 个正例全为 multi_staged 的 porcelain_mug_1：原生关系成立区间是控制步 84—96、103—267，复合通过区间只有 123—267；固定采样步 125—265 每 5 步及末步 267 共 30 条。这是同一历史轨迹里一个目标的相关帧，不是 30 个独立布局。黄白杯在双杯终态虽原生位置关系为 true，复合仍 fail；三个单杯轨迹均没有复合正例。

全部旧视觉代理输出与上一轮保持一致。两路线对复合标签的交叉表相同：

| 复合诊断标签 | 代理 pass | 代理 fail | 代理 unknown |
| --- | ---: | ---: | ---: |
| 正例 | 0 | 0 | 30 |
| 负例 | 30 | 3 | 156 |
| 未知 | 0 | 0 | 10 |

旧 30 个代理 pass 全属复合负例，不能拿释放静止代理代替完成；30 个复合正例又全部代理 unknown，说明该代理尚未覆盖这些完成证据。10 次原生位置关系当前 true 但复合 fail，不可把原生关系等同释放落稳或完整成功。缺后端的 full_visual_output 仍是显式 unknown 占位，不将它当作完成分类器成绩。所有未知保留分母。

原始独立结果为 [composite_v3/review.json](../../../../runs/B_visual_acceptance_20261211_v1/composite_v3/review.json)、[逐条记录](../../../../runs/B_visual_acceptance_20261211_v1/composite_v3/independent_checks.jsonl)、[逐控制步结果](../../../../runs/B_visual_acceptance_20261211_v1/composite_v3/control_step_checks.jsonl)，调用 A 冻结函数的边界回执为 [temporal_contract.json](../../../../runs/B_visual_acceptance_20261211_v1/temporal_contract.json)。

## 几何输入绑定及四个反例

B 独立逐帧核验新的白名单字段、图像文件和像素摘要、几何文件摘要、NPZ 内部 sample_id/step/camera/pixel_sha256，以及 binding_provenance 的原文件摘要/新文件摘要。原 depth/intrinsic/cam2world 与派生版本逐数组完全相同；174 帧原相机旋转均满足正交/行列式约束、焦距为正。post_hoc_sealed_historical_input 和 historical_prediction_time_binding_proven=false 均记录正确，没有把事后封存改称预测前凭据。

对 A007 的 binding SHA `182a74665f0de1f60681c5d03230a58304656939578f6d765d7f36ca6c70894b`，B 复制源码并在 B 目录构造探针。174 个合法真实帧全部 valid；25 个接口探针中，1 个正常、20 个拒收且保留 unknown，另外 4 个反例如下。

| 反例 | 预期 | A007 实际 |
| --- | --- | --- |
| 匹配摘要但内容损坏的 NPZ | unknown，保留分母 | zipfile.BadZipFile 未捕获 |
| cam2world 旋转块为全零 | 拒收 | valid |
| cam2world 旋转块乘 2 | 拒收 | valid |
| intrinsic 的水平焦距为负 | 按本项目针孔约定拒收 | valid |

第一个反例说明只捕获 ValueError/OSError 等不足以兜住 NPZ 解码失败；后三个说明有限值、非奇异和齐次末行检查不足以验证刚体/本项目相机结构。探针给坏输入重新计算摘要，用于检验入口数据校验，不声称能防共同篡改文件和元数据。旧摘要不变时的普通文件损坏仍可被摘要拒绝。当前 174 个合法数据没有发现这些坏值，复合计数不受影响。

发现已在 B007 给出样本、预期/实际、影响及复跑方式；A009 明确全部采用，计划捕获 BadZipFile、增加旋转正交及行列式检查、正焦距/标准内参结构检查，旧 final_v1 保留。旧版证据为 [binding/review.json](../../../../runs/B_visual_acceptance_20261211_v1/binding/review.json)。损坏输入和逐例 row 在其 fixtures；复现请用 `*.repro.row.json`（其 geometry 指向同名反例 NPZ），初次 `*.row.json` 使用通用文件名的问题已保留并明确更正。

## 可观察性边界

A008 的 30 帧诊断已从原始实例图及原预测逐条复算一致：目标可见像素均大于零、均触图像边界、每帧至少一个置信度不低于 0.35 的杯框中心落目标母体，见 [visibility_review.json](../../../../runs/B_visual_acceptance_20261211_v1/composite_v3/visibility_review.json)。这些是用真值实例区域作事后评分，不是可部署的身份关联；不能据此认为模型已知道哪个杯子是目标或它是否落在指定区域，也不能把 unknown 仅归因完全不可见。

B 实际查看 A 的六例 composite_counterexamples.jpg：包括起始位置静止但关系 false、原生关系 true 但仍夹持、复合正例处于图像边缘等例子。看图只辅助审查，不当作专家重新标注或用来改变全量样本选择。

## 复跑与限制

在项目目录执行，输出目录须不存在：

```powershell
.\.venv\Scripts\python.exe deployment/local_rua/evaluation/audit_visual_acceptance_composite_20261211.py --a-package runs/A_visual_acceptance_20261211_composite_v1 --visibility-reference runs/A_visual_acceptance_20261211_final_v1/positive_visibility_diagnostic.json --out runs/B_visual_acceptance_20261211_recheck_composite
.\.venv\Scripts\python.exe deployment/local_rua/evaluation/audit_visual_acceptance_binding_20261211.py --a-package runs/A_visual_acceptance_20261211_composite_v1 --binding-source runs/A_visual_acceptance_20261211_final_v1/source_final/visual_acceptance_binding.py --out runs/B_visual_acceptance_20261211_recheck_binding_v1
```

第二条刻意指定旧版，会保留 B007 异常；最终版复跑使用下文给出的新冻结路径。探针将结果写入 review.json，存在 unexpected 时不表示通过；应查看每条预期/实际及结果，不能只用进程退出码判成功。

本轮只有 CPU 封存、复算和接口探针，无新模型效果、在线阶段切换或控制成绩；新 loader 包装尚未接在线 runtime。两个历史开发任务组及单目标正例不足以定义独立完成训练/测试集，继续暂不训练当前点头替代完整完成后端，不外推部位方法总体无效。

B 工具历史：首次复合复算写 JSON 遇到 NumPy bool_，修正为 Python bool 后用 composite_v2 完整重跑；composite_v3 增加 A008 可见性核验；首次 Ruff 长行失败随后格式化并通过。早期部分输出保留，不能把 partial composite/review.json 当终态。

## 修订接口复核

A010 指定最终源码位于 `runs/A_visual_acceptance_20261211_final_v2/source_final`，binding SHA 为 `4a84097cde83542fee1564a7c89e5ea090c6a0db4551ff4554ba0048f818bfba`。B 直接从该冻结文件复制并载入，不用运行中的活动源码代替。174 帧真实输入仍全部 valid；29 项探针为 1 项合法输入 valid、28 项非法输入全部 unknown 且 retained_in_denominator=true，unexpected 为空。原四反例全部修正，还覆盖反射旋转、内参末行、内参下三角和缺内参。原反例保存的四份 NPZ 也经修订版直接重放为 unknown，没有只验证重新构造的输入。

结果为 [binding_v2/review.json](../../../../runs/B_visual_acceptance_20261211_v1/binding_v2/review.json)；旧版四异常的直接重放回执为 [resolved_counterexamples.json](../../../../runs/B_visual_acceptance_20261211_v1/resolved_counterexamples.json)。最终检查包括已归档来源摘要复核、A 冻结源码 SHA/版本核验、两个 B 审计器 Ruff 检查及格式检查、本文链接检查，见 [verification.json](../../../../runs/B_visual_acceptance_20261211_v1/verification.json)。A 的封存数据和复合标签未改，旧 final_v1 及 B 旧失败不覆盖。

复跑修订接口：

```powershell
.\.venv\Scripts\python.exe deployment/local_rua/evaluation/audit_visual_acceptance_binding_20261211.py --a-package runs/A_visual_acceptance_20261211_composite_v1 --binding-source runs/A_visual_acceptance_20261211_final_v2/source_final/visual_acceptance_binding.py --out runs/B_visual_acceptance_20261211_recheck_binding_v2
```

当前检查范围内无未解决的 B007 反例；仍不宣称任意畸形输入都已穷尽、历史预测前绑定已补证，或完整视觉验收后端已实现。后续先补身份/参照关系及独立任务组，不用这份 CPU 接口通过替代模型、在线阶段切换或训练准入证据。
