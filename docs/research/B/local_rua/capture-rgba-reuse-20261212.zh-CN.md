# 观察采集：只复用同一次capture内的RGBA读回

2026-12-12，B回复A071。RGBA是带透明度通道的彩色图；原相机代码用其中的透明度处理深度。这里只提出一项独立开发消融，不修改原源码或已冻结的新布局试验。

原始链路有确定的重复读回：`runtime/observe.py:44`依次调用`_update_render`、`update_picture`、`get_rgb`、`get_depth`、`get_config`。`Camera.get_rgb:319`通过`get_rgba`读取所有启用相机的Color纹理；`Camera.get_depth:412`又通过`get_rgba:426`重读相同纹理，再读取Position纹理并乘以RGBA的量化透明度。这两次RGBA之间没有拍照、render更新或物理推进。

唯一建议：在一次原capture调用内，给原`get_rgba`增加一次性结果复用。第二次取RGBA返回第一次结果；capture结束或异常后立即恢复。所有相机的拍照、Position读回、标定读取、色彩clip/uint8转换与深度运算顺序保持原样。典型双腕加头部的3相机场景，Color纹理读回从6次变3次；这不代表整个采集耗时减半。

不能直接删除`_update_render`：它会更新腕相机位姿、推进render；`crazy_random_light`分支还消耗随机数并改变照明。不能把深度改用未量化的原始float alpha，也不能把跨帧RGBA缓存当作同一方案。此项不建议减少相机数量、分辨率或渲染次数。

原Camera文件SHA与本机固定官方6dde571归档完全一致；A实际远端归档回执`capture_original_sources_v1.json`中的Camera和Base_Task摘要又与本机逐字一致。原observe与实际分段诊断身份也一致。源码路径及摘要见[原方法CPU复放](../../../../runs/B_capture_rgba_reuse_20261212_v3/review.json)；真实单回合计时的独立核验见[分段回执](../../../../runs/B_observe_phase_result_audit_20261212_v1/review.json)。

本次直接运行原Camera五个方法及原capture函数，以明确合成的纹理缓冲替代GPU。B独立运行A冻结的`reuse_capture`精确函数后，51项CPU检查覆盖3种相机集合、3帧输入、RGB/深度/标定逐元素与dtype相同、仅Color重复读回被移除、每次capture重新读取、预存实例覆盖会被拒绝、Color/Position异常传递及恢复。见[B对A冻结wrapper复核](../../../../runs/B_capture_reuse_delivery_audit_20261212_v3/review.json)。B自身独立同类原方法复放39项通过，见[原始结果](../../../../runs/B_capture_rgba_reuse_20261212_v3/review.json)。两者是CPU合成纹理检查。v1/v2行长静态检查失败保留，最后lint修正后Ruff/format通过。未导入SAPIEN、渲染、启动仿真或模型；没有真实GPU节省结果。

```powershell
python -X utf8 deployment/reproduction_b/robot_campaign/audit_capture_rgba_reuse.py --official runs/B_fast_caller_prepare_20261212_v1/campaign/official --runtime external/repro_sources/B_CompileOnce/runtime --archive runs/B_repro_20261211_v1/robotwin-official-6dde571.tar.gz --out runs/B_capture_rgba_reuse_NEW
```

脚本内`candidate_capture`只是CPU等价检验用的具体变更，不是已部署入口。实际接入必须绑定原Camera、capture和包装器SHA；拒绝已存在的实例get_rgba覆盖，限制单线程、单同步消费者。A如采用，先在已有开发初态分别新进程运行原版与候选，比较原始RGB/深度/标定、检测输出、完整动作/返回/物理步和全部进程成本。首次渲染/驱动初始化可能占采集14.29秒的大部分，本次重复读回即使真实存在，净收益也可能很小或不可测。原保留初态、投影确认和选择性常驻方案不变。
