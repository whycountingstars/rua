# 部位视觉识别：数据与接口第一包（2026-12-09）

本包落实用户同意的方向：4B 小语言模型负责整理任务含义，专用视觉模型负责物体和部位的位置，阶段验收根据实际视觉证据判断结果。当前在线计划仍由 GPT 生成，4B 尚未成为在线语义入口；本包没有改写这一现状。

完成了真实数据整理、六类标注预览和部位请求接口；**没有启动新模型训练，没有部位识别准确率、控制成功率或加速结果**。

## 已落地的结果

从 PACO 官方下载 134,514,081 字节的标注压缩包，通过其 README 公布的完整 SHA256：`02ac4edb22c251e07853e6231d69aec3fad0a180f03de2f8c880650322debc80`。原包保存在 [paco_lvis_v1.zip](../../../../data/parts/paco_lvis_v1.zip)，来源与下载结果见 [记录](../../../../runs/A_part_sources_20261209_v1/annotation_download.json)。

PACO 是包含真实图片中“物体—部位—属性”对应标注的数据集。保留官方训练/验证划分，筛出下表六类，并逐条检查每个部位指向的母体是否存在、是否在同一张图、是否属于正确的物体类别。总共通过10,139条对应关系检查。

| 部位标签 | 训练实例 | 验证实例 |
| --- | ---: | ---: |
| 笔记本屏幕 | 1,576 | 93 |
| 杯柄 | 1,148 | 70 |
| 瓶盖 | 4,486 | 276 |
| 盒盖 | 2,259 | 90 |
| 钱包翻盖 | 30 | 2 |
| 水壶提手 | 104 | 5 |
| 合计 | 9,603 | 536 |

训练对应4,290张图、验证对应267张图，图片ID/文件名交集均为空。此项检查不等同于跨集合近重复图片检查；尚未下载全部图片像素。没有打开或用于选择方案的官方test标注文件。完整计数与标注子集摘要见 [summary.json](../../../../data/parts/paco_pilot_v1/summary.json)。

从训练集中按标注面积最大值选择每类一个实例，下载六张原图、用官方工具 pycocotools 解码部位区域，生成 [六类预览](../../../../runs/A_part_examples_20261209_v2/overview.png) 和 [逐图来源记录](../../../../runs/A_part_examples_20261209_v2/manifest.json)。红色区域是数据集人工标注，黄色框是所属物体，**这些不是模型预测**。例图只能展示标注形式，不能当作性能验证；面积最大值选择也使它们不代表典型难度。

## 数据与模型选择

| 来源 | 适合本项目的用途 | 当前核实程度与限制 |
| --- | --- | --- |
| [PACO](https://github.com/facebookresearch/paco) | 训练真实图片中的物体部位与外观属性 | 官方类别文件75物体/456物体部位组合；本包已取得上述六类训练与验证标注。未取得全部对应图片 |
| [PartNet](https://github.com/daerduoCarey/partnet_dataset) | 笔记本屏幕/屏框、杯柄、瓶颈等三维结构 | 已核实官方三类层级文件。其瓶子没有精确名为cap的节点，不能未经检查就与PACO合并；完整资产需按官方流程取得 |
| [GAPartNet](https://github.com/PKU-EPIC/GAPartNet/tree/release) | 围绕可操作部位的三维感知与操控 | 已核实release分支README、数据申请方式和权重入口；未下载资产或运行。官方说明采用CC BY-NC 4.0 |
| [PartGLEE](https://github.com/ProvenceStar/PartGLEE/tree/master) | 作为能通过文字查询物体及其部位的预训练视觉候选 | 已核实master分支、RN50/SwinL权重入口与安装说明；未部署或运行 |

第一视觉候选选择 PartGLEE-RN50，先测试预训练模型，再决定是否微调；RN50表示其采用ResNet-50图像编码网络，不代表其已经达到低延时或90%定位目标。它的官方安装涉及CUDA编译组件，应部署到隔离服务，不能直接把依赖装进当前仿真环境。PACO也可支持训练小型专用部位检测器，但少样本类别需要补充数据，不能按训练总数推断各类可靠。

原始网页、类别文件与最初main分支404均保存在 [来源目录](../../../../runs/A_part_sources_20261209_v1)。PartSLIP最初猜测地址404后未完成官方身份核实，本包不把它当作已确认的实施依赖。没有接受数据注册协议、申请账号或向项目作者发消息。

## 接口现在如何处理部位

沿用现有阶段JSON中的 `target_kind`、`part` 和 `detector_class`：分别表示操作目标是物体还是部位、部位名称，以及母体类别提示。新增 [visual_requests.py](../../../../deployment/local_rua/runtime/visual_requests.py) 将这些字段转成视觉请求，保留外观、参照物、完成要求和目标断言。

例如“笔记本的屏幕上边缘”变成：

```json
{
  "object_phrase": "laptop",
  "parent_class_hint": "laptop",
  "target_kind": "part",
  "semantic_part": "screen",
  "geometric_region": "upper_edge",
  "region_coordinate_frame": "object"
}
```

这是有限的人工词组映射及请求格式，不是新训练的4B语义模型。屏幕的上边缘按物体方向定义，不能简单取图片中最上方的像素。此处只声明所需证据，尚未实现边缘定位。未列入映射的部位词保留原文，不自动编造细分结果。

当前YOLO只有整物体检测能力。现有验收器收到部位请求时，记录完整请求并返回unknown（无法判断），跳过没有帮助的整物体推理；不会把高置信度的笔记本框作为屏幕定位结果。没有为不支持的部位自动回退调用GPT。

“屏幕打开150°”还需要屏幕与底座夹角及误差范围；识别到屏幕本身不构成验收成功。请求会保留150°文字和状态测量要求，但目前没有结构化角度阈值/测角器；这类任务仍不能在线验收。

## 本包验证与下一步

11项新增测试覆盖部位和母体混淆、没有部位后端时不调用检测器、保留请求日志、源文件篡改拒绝，以及数据中部位对应错误母体/跨图片母体的拒绝；已有11项在线契约测试通过。代码检查见 [验证回执](../../../../runs/A_part_coverage_20261209_v1/verification.json)。

类别核对工具生成 [coverage.json](../../../../runs/A_part_coverage_20261209_v1/coverage.json)：11个请求中10个引用的语义部位标签可在PACO找到，含同一屏幕标签在边缘/角度请求中的复用；不存在的“杯子屏幕”被识别为没有标签。这是类别存在性检查，**不是10/11的视觉命中率**。

下一阶段按顺序进行：

1. 在隔离环境部署预训练部位视觉候选，补齐所需图片；先对屏幕、杯柄、瓶盖建立真实预测与原始标注逐例配对。
2. 固定开发/验证/最终测试边界，记录母体身份、部位定位命中、不可见误报、无法判断占比与推理等待；按物体实例、图片来源和近重复情况检查隔离。钱包2条、水壶5条验证样本不足，须另行补充。
3. 预训练效果不足时，用上述PACO训练标注及仿真补充数据微调；用验证集选权重与阈值，最后单独评估，不用测试集迭代模型。
4. 定位满足要求后再接入分阶段执行，加入关系/角度/时序验收；随后测长程任务的总token、模型阻塞等待和原生成功率。

复现标注子集：

```powershell
.\.venv\Scripts\python.exe deployment/local_rua/offline/prepare_paco_subset.py --archive data/parts/paco_lvis_v1.zip --out data/parts/paco_pilot_new
```

复现预览（pycocotools 2.0.11已隔离放在指定runs目录）：

```powershell
.\.venv\Scripts\python.exe deployment/local_rua/offline/preview_paco_parts.py --summary data/parts/paco_pilot_v1/summary.json --mask-dependencies runs/A_part_preview_deps_20261209 --out runs/part_examples_new
```

首次预览脚本只支持多边形，六例实际为压缩区域编码而未生成预览；该失败保留在 `runs/A_part_examples_20261209_v1`。随后改用pycocotools，v2六例全部成功。数据集完整标注保持原始格式，没有为省事转成框监督。
