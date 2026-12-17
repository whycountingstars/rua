# 屏幕、杯柄与瓶盖定位试验数据（2026-12-09）

已取得 342 张训练图和 88 张验证图。图片来自带有物体及部位像素标注的公开数据集 PACO。三个部位依次有 145/35、211/54、332/95 个训练/验证实例。所有图像及对应文件已通过逐项重算，训练与验证的图片 ID、文件 SHA256、解码颜色像素 SHA256 均无重叠。对经过剪裁或不同编码的近似图片没有做判重。[选择与隔离结果](../../../../runs/B_paco_parts_20261209_v2/summary.json)

每类在各自划分中按固定哈希顺序选取 120/30 张图片。同一张图如果被多个类别选中，只下载一次。选中图片保留三类的全部已标注实例、各实例的母体关联和原始掩码。YOLO 训练文件保存紧贴标注区域的矩形框。已知这批训练图有 6 个部位的像素掩码与母体掩码没有交集，验证图中的 184 个部位均存在交集。6 条记录依旧保留，验证命中判据使用两个区域的重叠像素。训练框中没有省略实例。官方标注还含不完整类别，常规训练器把余下区域当背景时可能受到漏标影响。[图像、矩形框与掩码核验](../../../../runs/B_paco_parts_20261209_v2/verification.json)

第一批请求因原 COCO 域名的 HTTPS 证书不匹配失败。切换至同一 COCO 存储桶的 AWS HTTPS 地址后，原固定名单 430 张全部取得。失败和成功分别保存。[首次下载记录](../../../../runs/B_paco_parts_20261209_v1/summary.json)

本试验用定位命中率度量模型所给像素点的可靠性。一条预测需在对应类别的部位和其母体掩码交集内落点，并唯一匹配一条标注。重复点、越界点和已知完备的标注集合中的未匹配点计入已确认误报。两个部位都可能匹配时记为歧义。未匹配预测没有足够标注可核对时记为未知。验证集 264 个图片与类别组合中，171 个既无正标注也无明确负标注，9 个瓶盖阳性组合另被标为覆盖不完整。误报和精度应带上这个适用范围。模型若同时提交母体框，还会要求其与标注母体框的重叠比至少为 0.5。

评分器要求为每张验证图提交像素 SHA256 和推理尝试状态。推理失败或没有检测会保留部位总数作为命中率分母。六项测试通过。用标注掩码构造落点可命中 184/184，空检测对照为 0/184。这两个数字验证评分行为。用人工标注构造的落点没有提供给推理或训练入口。[评分代码](../../../../deployment/local_rua/evaluation/part_metrics.py)

预测 JSONL 每行可含图片 ID、部位类别、置信度、原图像素坐标、矩形框和母体框：

```json
{"image_id":25994,"category":"mug:handle","confidence":0.8,"point_xy":[15,20],"bbox_xyxy":[10,10,20,30]}
```

每张图片一条独立的尝试记录：

```json
{"image_id":25994,"pixel_sha256":"<与验证输入一致>","status":"ok","latency_s":0.1}
```

```powershell
.\.venv\Scripts\python.exe deployment/worker_b/part_data.py --source data/parts/paco_pilot_v1 --out runs/B_paco_repro --workers 20
.\.venv\Scripts\python.exe deployment/local_rua/evaluation/part_metrics.py --manifest runs/B_paco_parts_20261209_v2/manifest.json --predictions RUN/predictions.jsonl --attempts RUN/attempts.jsonl --out RUN/part_scores.json --threshold 0.25 --mask-dependencies runs/A_part_preview_deps_20261209
```

视觉推理可读取 `val_inputs.jsonl` 和图像。该文件只有标识、相对路径、图片尺寸及摘要。训练配置为 `dataset.yaml`，传给 Ultralytics 时使用其绝对路径。官方测试划分没有进入本小试。[验证输入](../../../../runs/B_paco_parts_20261209_v2/val_inputs.jsonl)
