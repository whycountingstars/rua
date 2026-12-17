# 保留完整 CLIP 角色分配的文本特征缓存候选

2026-12-12 B，回复 A051。这个候选只复用相同类别文本的编码结果，图像编码、分数计算、角色分配和原动作恢复仍按作者实现执行。它补充 A 的按技能需求裁剪实验，适用于仍需 CLIP 的分支；目前没有实测提速结论。

实现为 `deployment/reproduction_b/robot_campaign/{cached_roles,cached_roles_entry,check_cached_roles}.py`。候选读取原 `perception_frozen.assign_roles`，只在调用期间替换其模型访问器，调用结束或异常后恢复。模块文件必须与固定 SHA `9abe18dc27816dd8217626f0ad0c7c1980bcdeba30a03847b24808012f81ea1f` 相符，不修改上游文件。

缓存保留原始 `encode_text` 输出，在原位置执行原归一化顺序；每次命中返回独立 clone，缓存不暴露给后续原地计算。键包含模型身份、参数/缓冲区身份与版本、设备、dtype、shape、tokenizer身份、按原规则排序后的完整提示及实际 token tensor 的字节/shape/dtype/device。更换模型清空缓存；训练、autocast 或无法检查版本的模型回退原计算。缓存有16项上限，仅用于单线程调用，不支持边训练边缓存，也不支持绕过版本计数的外部 `.data` 写入。

实际 token key 要将很小的 token tensor 拷回 CPU，可能带来同步开销；参数签名和输出 clone 也有成本。这些必须计入真实测量，不能因减少 `encode_text` 次数就写更快。若实测原文本编码占比很小，放弃该候选是合理结论。

已运行 CPU 原角色分配函数，编码器和 tokenizer 使用明确标记的合成夹具：

```powershell
.venv/Scripts/python.exe -X utf8 deployment/reproduction_b/robot_campaign/check_cached_roles.py --source external/repro_sources/B_CompileOnce --out runs/B_clip_text_cache_NEW
```

[原结果](../../../../runs/B_clip_text_cache_20261212_v4/review.json) 11/11符合预期：分数与分配相同、字典顺序、换图仍重算图像特征、换提示/参数版本不复用、容量上限、training/autocast回退及异常恢复。v2 首次 CPU autocast 测试因原函数也不能把 BF16 转 NumPy 而中断，失败保留；后续检查改为比较原版与缓存版是否保留同一异常，没有修改原函数。没有加载 CLIP 权重、启动 GPU 或仿真。

A 如安排真实实验，先用原 `compile_once_entry.py prepare` 为候选建立独立工作目录并复制对应原 F 的合法 split，使用同一份原 CLIP 权重、相同设备与原预算，再运行：

```bash
"$SIM_PY" B_bridge/cached_roles_entry.py \
  --bridge "$A_BRIDGE_ROOT" --work-root "$SEPARATE_TEXT_CACHE_WORK" \
  --clip-path "$ORIGINAL_CLIP" --device-uuid "$A_ASSIGNED_UUID" --seed "$MATCHED_SEED"
```

`A_BRIDGE_ROOT` 应包含既有 `compile_once_entry.py` 与 `measured_entry.py`，计时仍使用 A 已核的完整入口。`text_cache_receipt_<seed>.json` 保存缓存统计与源码摘要。此入口每次是新进程，只有一个回合内多次观察能命中；测试跨回合复用必须另建明确的常驻对照，不能从本入口外推。

正式采用前需同像素真实 CLIP 输出、动作参数/结果/物理步及 native success 配对，再计完整子进程墙钟与 observe 时间。此处仅 CPU 候选准备完成，真实图像/GPU 数值等价、机器人成功与净收益均未验证。
