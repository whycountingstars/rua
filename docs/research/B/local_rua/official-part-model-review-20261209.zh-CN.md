# 官方部位模型、历史标签路径与新增评测数据复核

日期：2026-12-09；按 A 新任务协作，A 负责模型部署和训练，B 负责独立资料与文件核验。本轮没有下载完整权重、访问远端、启动模型/GPU/仿真或改变正式评分。

## 对 A 当前方案有用的结论

PartGLEE 是同时识别物体与部位的预训练视觉模型；PACO 是包含物体、部位和属性的标注数据集，其官方检测模型也是另一条可运行候选。两者公开训练来源不同，不能把某个权重或指标混用。

| 候选 | 公开权重来源 | 已核查的训练/指标边界 |
| --- | --- | --- |
| PartGLEE RN50 / SwinL | 官方 model zoo 两个 Google Drive 链接 | 联合训练配置包含 PACO、COCO、LVIS 等九个来源；本次未运行 |
| GLEE Lite / Plus | PartGLEE 训练指南中的 Hugging Face 链接 | 是转换为 PartGLEE 初始化权重前的 GLEE 模型，不能直接称为已训练的 PartGLEE 部位权重 |
| PACO r50_fpn_lvis | 官方 `dl.fbaipublicfiles.com/paco/models/r50_fpn_lvis.pth` | zoo 声明 PACO-LVIS only，表中部位 box AP=15.8；配置默认联合数据，复现仅LVIS需按指南覆盖训练集 |

box AP 是综合检测框精度与召回的指标，query AR@1 是查询只看首结果时的平均召回；都不是当前落点是否位于正确部位的命中率。因此不能将 15.8 与本项目留出命中 32/108 直接比较，也不能据公开总分推断本轮三个类别的精度或速度。

2026-12-09 16:24（上海）本机 HEAD 请求确认：PACO r50 链接 HTTP 200，类型 `binary/octet-stream`，长度 501,954,989；PartGLEE Google Drive 页面 HTTP 200、类型 HTML。这只核实请求头，不验证二进制完整性、不证明远端网络可用。A 保存的 `ProvenceStar/PartGLEE_Model` Hugging Face 元数据只有 `.gitattributes`、usedStorage=0，不能当可下载权重镜像。[请求记录](../../../../runs/B_official_parts_20261209_v1/public_weight_head.json)

## 训练来源与新留出组的含义

固定 PartGLEE 源码归档前缀 commit 为 `8c6b83e0be076e8fe640943096059ee5c180de0e`。RN50 联合配置明确列出 SA1B、PACO train、ADE20K、两种 Pascal 数据、PartImageNet、COCO train、VisualGenome、LVIS train，且每 5000 步在 PACO val 上评估。配置不等于公开权重的完整运行账本，但足以要求披露这些来源与验证集接触边界。[固定训练配置](../../../../runs/B_official_parts_20261209_v1/partglee_training_RN50.yaml)

当前 manifest 的 342 张训练图和 88 张验证图，来源文件名均为 `train2017/`。这说明它们具有 COCO train 图片身份；尚未核对每个外部训练器具体过滤后是否消费这些图，不能单凭路径断言所有图片发生训练泄漏。即便另抽 PACO val 未在本项目使用的图片，也只能先称“本项目未使用的评测图”，不能称官方预训练模型从未接触的全新盲测。

B 对原六类 val 做了仅元数据计数：267 张图扣除本项目已用 88 张，剩余179张中有115张含本轮三类，计屏幕58、杯柄16、瓶盖181个标注，类别明显不均衡。这些115张的来源文件名也都为 `train2017/`。未解码新增区域、不筛选易例、不发布或冻结候选ID；详见 [remaining_val_metadata.json](../../../../runs/B_official_parts_20261209_v1/remaining_val_metadata.json)。该盘点没有建立新训练/测试划分，也没有图片文件、像素摘要或近重复核验。新清单由 A 统筹冻结后，B 再核对实际身份、完整失败分母和类别覆盖。

## 上轮分割标签路径

已检查实际归档的 `dataset.yaml`、`train.txt`、`calibration.txt`、训练参数和版本日志。分割训练任务为 segment，路径根为 `cached/data_seg`；342 张训练图和 44 张校准图列表中的图片字符串均仍位于 `data_seg/images/...`。

Ultralytics 是上轮使用的视觉训练库。B 从官方固定标签 `v8.3.221` 获取源码，其版本与日志一致；仅抽取 `img2label_paths` 函数执行，确认图片路径映射为 `data_seg/labels/...`。其读取 txt 图片列表的代码保留绝对路径字符串，不主动调用 realpath 解析图片链接；不能因为 images 目录是符号链接就直接断言读取了 bbox 标签。

本地分割标签包有 430 个文件，完整 SHA256 与原 package 记录一致。342 训练图和 44 校准图对应的 764 条标签均为多边形，每个文件与包内字节逐一相等、条数与 manifest 一致；归档缓存准备脚本也分别创建 data_bbox 与 data_seg，后者 images 共享、labels 独立解包。[路径与标签回执](../../../../runs/B_official_parts_20261209_v1/training_path_review.json)

这组证据支持归档路径指向分割标签，尚未独立验证远端实际消费的标签或标签缓存字节。当前本地没有那批远端缓存、解析后 segments 统计及逐文件读取摘要；上游固定版本源码也不等同远端安装文件已全SHA核验。A 如需关闭这个证据缺口，可由运行侧导出实际图片路径、派生标签路径、标签摘要、解析后每图 segments 数和缓存来源；保留历史，不为取证重写旧结果。

分割监督仍来自最大外轮廓多边形，未完整保留孔洞和分离组件；原像素区域只用于评分。因此原报告不能称“原始区域无损监督”。已有独立逐预测复算一致，这次没有改变分数、阈值或从留出组选择权重。

## 类别映射和后续接口

类别编号是标注文件的ID，模型输出常用从0开始的连续编号；不能把两者直接混用。固定 PACO 元数据按原ID排序的 531 类中，瓶盖原ID2113→连续188、杯柄2182→257、屏幕2344→419。完整 [class_mapping.json](../../../../runs/B_official_parts_20261209_v1/class_mapping.json) 同时列母体，映射只适用于这一 metadata 顺序；新模型输出如有子集重排，需按实际名称再次核对。

后续真实预测建议保存原图像身份、原坐标系点、置信度、实际类别映射及预测区域；若验证指定母体，还需预测的母体关联，不能在在线请求中使用人工母体框。模型失败和无预测保留全部标注分母，标注不足的误报仍单列 unknown。预测区域未保存时，只能复核坐标命中，不能独立重算区域内选点。

## 验证与限制

[审计脚本](../../../../deployment/local_rua/evaluation/audit_official_part_sources.py) 只在 B 输出目录新增文件并拒绝覆盖。检查归档路径、764条标签和本地包SHA、官方版本路径函数、类别映射、公开来源与计数；证据来源副本及摘要见 [archive_sources.json](../../../../runs/B_official_parts_20261209_v1/archive_sources.json)，最终检查见 [verification.json](../../../../runs/B_official_parts_20261209_v1/verification.json)。Ruff/format 通过。

执行中若干一次性 PowerShell/Python 读取命令因错误插入字面 `\n` 报语法错误，均在执行前失败、未改输入，改为正常换行后继续；第一次长行检查修正后通过。一次提取中文交接标题遭终端编码导致匹配失败，未写入任何记录，随后直接读 UTF-8 整份回执追加成功。上述失败保留于会话，正式证据不改写为当时成功。A 原目录和历史运行均未修改。

交付终检确认 B 同名证据目录还被其他执行者同期使用，本会话未覆盖其 `data_and_masks`、`failure_decomposition`、`unused_val_candidates` 等分析。verification 的 artifact_sha256 仅为目录文件快照，不能理解为本会话生成或核实了所有文件的分析结论；本会话实际验证范围以上文明确列出的来源、路径和元数据计数为准。最初的独占认领未获回执，后续停止重复范围，供 A 合并交付。
