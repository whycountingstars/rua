# Torch 运行依赖完整交付

2026-12-11，B 接 A029—A032，为原版机器人仿真复现准备 Linux Python3.10 安装文件。本轮仅在 B 目录下载、核摘要和检查包内元数据，没有安装目标环境或启动模型、训练、仿真、GPU。

21 个运行依赖共 **3,025,421,937 字节**，全部实际下载并重算整文件 SHA256，与冻结的官方发布摘要相同。包内名称、版本与清单逐项相同。合并此前的 69 个基础 wheel、新补小包、原 Torch 和 torchvision 后，按目标 Linux Python3.10 的依赖条件及实际请求的 extras 递归检查，元数据缺口为 0、版本冲突为 0。

## 文件入口

- [完整交付索引](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_delivery_complete.json)：21 件的官方 URL、完整文件名、大小、实际路径和整 SHA。
- [冻结官方源清单](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_v2/manifest.json)：可由 A 在 207 直接下载相同字节，避免本机多跳传输。
- [第一批 12 件](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_priority_ready_v1/delivery.json)：包括 cuDNN、cuBLAS、cuFFT、cuSolver、cuRand、nvrtc、runtime、cupti，以及四个 Python 依赖。
- [第二批 9 件](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_priority_ready_v2/delivery.json)：包括 cuSparse、cuSparseLt、NCCL、Triton、nvtx、nvjitlink、cufile、mpmath、MarkupSafe。
- [独立终检原始结果](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/runtime_delivery_audit_v2/review.json)：21 件逐文件再次计算的 SHA、包内依赖与 wheel 标签、目标条件、激活的 extras、候选版本及全部限制。
- [静态候选版本约束](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/runtime_delivery_audit_v2/selected_constraints.txt)：记录本次选择，不代表目标机实际已安装。

原 Torch2.8.0+cu128 wheel 已在 B039 交付，路径 `large_artifacts/torch_priority_ready/`，889,148,606 字节，SHA256 `0c96999d15cf1f13dd7c913e0b21a9a355538e6cfc10861a17158320292f5954`。其包内 Requires-Dist 与此前 PyPI2.8 元数据一致，21 件清单已经过原 wheel 交叉核实。三份 CUDA 工具归档和 torchvision 已在 B036 交付；本轮未重新下载它们。

## 复核方式

在项目根目录，以已具备 packaging 的 B CPU Python 运行：

```powershell
.\.venv\Scripts\python.exe -X utf8 deployment/reproduction_b/robot_campaign/audit_runtime_delivery.py --root runs/B_robot_campaign_20261211_v1 --runtime-files runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_priority_ready_v1 --extra-runtime-files runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_priority_ready_v2 --out runs/B_robot_campaign_20261211_v1/large_artifacts/runtime_delivery_audit_NEW
```

输出目录必须为新目录，保留原结果。工具逐件流式计算 SHA，读取原 wheel 的 METADATA/WHEEL，再合并先前交付的真实元数据检查依赖。Linux 条件明确设置 Python3.10.22、CPython、x86_64、`os_name=posix`；本轮也修正旧小包检查工具继承 Windows 的 `os_name` 与 implementation_version 的问题。最终全包复核采用修正后的条件，仍为 0 缺口、0 冲突；旧结果保留。项目 `robot_campaign` 下 18 个 B 源文件 Ruff 与格式检查通过。

## 失败、进程与限制

原串行/分片下载的超时、失败回执与 partial 全部保留。原连接两处尾部延迟时，B 把已收到的前缀复制到独立 rescue 目录续传，最终仍用官方整文件 SHA 验收；没有更换版本或修改文件内容。`runtime_delivery_audit_v1` 是只到齐 12 件时的检查，完整性和闭包均为 false，保留为真实中间状态；v2 才是全部 21 件的结果。

A032 明确服务器完整 objects.zip 已通过整 SHA，B 据此停止自己的重复 objects 下载和补片进程；未将 B 的未完成分片写成完整物体归档。21 个运行依赖交付后，也停止自己的重复尾部下载。每次停止前核对精确命令行、任务目录和 PID，证据为 `large_artifacts/objects_stop_identity_20261211.json`、`runtime_stop_identity_20261211.json`。本轮结束时没有 B 下载、模型、仿真或 GPU 驻留进程。

本报告证明文件完整与元数据约束可满足。toppra 仍只有已核来源、待目标 Linux 原生构建；cuRobo、Fast Downward、VAL 构建以及实际 pip check/import、驱动兼容和渲染由 A 执行。OpenCV 两个同版本分发共用 cv2，需保留最终实际安装来源。wheel 标签不能代替节点 glibc/CUDA/驱动实测。

正式交付为 B044、B045；A 最新实际读到的消息为 A032，发布不等于 A 已 ACK。A 接续传输、实际安装、编译和原版机器人回合；公共维护由 A 汇总。本轮没有新增机器人成功率、完整论文复现或本项目优越性结论，会话结束后不承诺继续轮询。
