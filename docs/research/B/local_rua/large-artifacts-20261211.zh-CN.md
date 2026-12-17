# 复现所需大文件、运行库与目标平台依赖

2026-12-11，B 接 A029—A031。目标是解决原版机器人回合的部署阻塞；所有文件准备、静态闭包、编译器输出与机器人成功率分开记录。本包不修改旧环境，不启动模型、训练或 GPU 仿真。A 负责传输、个人 Linux 安装、编译和实际机器人回合。

## 已核交付

| 产物 | 大小/摘要证据 | 状态 |
| --- | --- | --- |
| Torch2.8.0+cu128，Linux CP310 | 889148606B；`0c96999d15cf1f13dd7c913e0b21a9a355538e6cfc10861a17158320292f5954` | 整文件SHA与官方原索引一致；B039 |
| CUDA nvcc12.8.93 | 79015464B；`9961b3484b6b71314063709a4f9529654f96782ad39e72bf1e00f070db8210d3` | 整文件SHA通过；A030已实收 |
| CUDA cudart12.8.90 / cccl12.8.90 | 1354240B / 928524B | 两份整SHA通过；A030已实收 |
| torchvision0.23.0+cu128，Linux CP310 | 8627549B | 整SHA与官方原索引一致；A030已实收 |
| 小型依赖完整 v2 | 137543680B；`381405fe014bb254b77e966e35cbfae4a180f0f3bfdfb8030392fb84e6f387c9` | 82新增artifact；B042 |
| 已传v1的小型依赖增量 | 22712320B；`ce5a65b337c7cbdf3d0b72613f459b8e545b5fd4f7022dffec09ac7b7c0a9b32` | 15份增量，避免重传114MB；B042 |

所有文件位于 `runs/B_robot_campaign_20261211_v1/`。Torch 优先交付副本在 `large_artifacts/torch_priority_ready/`，以 `torch.verified.json` 为准；不要把 `large_artifacts/files/` 中尚未核验的串行前缀当成该交付。

[六份主文件原URL/大小/SHA](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/manifest.json)包含固定 HF revision 的完整 objects.zip。Torch/vision 的官方原 HTML 索引已保留，CUDA 另直接从 NVIDIA 官方 `redistrib_12.8.1.json` 获取；[比对结果](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/NVIDIA_metadata_comparison.json)确认三份大小与摘要和 A 元数据相同。

完整 objects.zip 与 Torch 所需额外运行库在本报告初建时仍下载中，未标通过。最终接收以每个 `*.verified.json` 和后续正式 READY 为准。物体包保持固定 revision、完整杂物候选集合；没有通过删物体改变抽样分布。

## 原 wheel 与旧环境的版本差异

[本地原 wheel 元数据](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/torch_priority_ready/metadata_crosscheck.json)确认版本为2.8.0+cu128，全部 Requires-Dist 与先前冻结的 PyPI2.8清单相同。因此先前运行库冻结清单已由真正的完整原 wheel 交叉核实，不再只是按同版本 PyPI 猜测。

依 A030 指令，B 通过既有 `remote_vla.py` 在204只读运行个人 Python 的 `importlib.metadata`，没有 import torch，也没有写远端环境；该探针显式禁用 GPU 可见性。08:41:25UTC 快照显示旧 rua/env 实际通过共享路径读 openpi-env 的 Torch2.7.1 / Python3.11，新的 campaign 环境为Python3.10。[原始差异](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/reuse_comparison.json)共15项，精确匹配0；这不是二进制兼容性实测，也不能作为绕过版本约束的依据。

| 运行库 | 旧环境 | 目标2.8原wheel要求 |
| --- | --- | --- |
| nvrtc | 12.6.77 | 12.8.93 |
| runtime | 12.6.77 | 12.8.90 |
| cupti | 12.6.80 | 12.8.90 |
| cudnn | 9.5.1.17 | 9.10.2.21 |
| cublas | 12.6.4.1 | 12.8.4.1 |
| cufft | 11.3.0.4 | 11.3.3.83 |
| curand | 10.3.7.77 | 10.3.9.90 |
| cusolver | 11.7.1.2 | 11.7.3.90 |
| cusparse | 12.5.4.2 | 12.5.8.93 |
| cusparselt | 0.6.3 | 0.7.1 |
| nccl | 2.26.2 | 2.27.3 |
| nvtx | 12.6.77 | 12.8.90 |
| nvjitlink | 12.6.85 | 12.8.93 |
| cufile | 1.11.1.6 | 1.13.1.3 |
| Triton | 3.3.1 | 3.4.0 |

这15份 wheel合计3018341363B。另补未在原69wheel中的纯Python依赖，共21文件3025421937B；[精确源清单](../../../../runs/B_robot_campaign_20261211_v1/large_artifacts/torch_runtime_v2/manifest.json)保留每个官方 PyPI URL、发布摘要、大小、平台标签。没有把CP311旧环境的整个 site-packages混入新CP310环境。

## 小型依赖静态闭包

A 用目标Linux3.10元数据发现25项缺口。B补齐这些项及其传递依赖后，另发现 `yourdfpy → trimesh[easy]` 要递归激活 easy 可选组件，还发现 Windows 上的 pip 解析没有自动补目标 Linux 的 `ipython → pexpect`。旧67项小包结果保留为 `audit_v1`，当时确有12项缺口，不改写成已通过。

[最终小包检查](../../../../runs/B_robot_campaign_20261211_v1/small_closure/audit_v2/review.json)递归处理 extras、按目标Python3.10/Linux评估 marker，原69wheel与新82artifact的元数据缺口0、版本冲突0。toppra0.6.3只按已核源码的真实声明参与元数据计算，**其原生扩展仍未在B构建**；本检查不能代替Linux安装、pip check、实际导入、图形驱动或仿真通过。Torch/CUDA运行库是另外一条清单，不包含在这次小包闭包通过的范围里。

小包所有上游发布 wheel 实际SHA与PyPI逐项相同。pyperclip1.9.0/asciitree0.3.3/ANTLR4.9.3从已核官方源码实际构建，确认 `Root-Is-Purelib=true`、`py3-none-any`、没有 `.so/.pyd/.dll`；它们标为本地构建，保留源SHA与构建命令，不称发布者原wheel。只有B自己的 `small_closure/build_dependencies` 使用setuptools69.5.1/wheel0.44，未改共享Python。

OpenCV同版4.10.0.84的官方GUI wheel与headless都提供cv2，不能称两者是独立、不互相影响的后端；最终安装来源、实际import应由A记录。小包包含 python-dateutil/six的备选版本，实际安装版本必须独立核对，不能按目录里有多个wheel就声明多个版本都已安装。numpy保持1.26.4，scipy保持1.10.1。

## 复跑与失败记录

主来源冻结：`prepare_large_artifacts.py --out <新目录> --cuda-metadata <已保存NVIDIA元数据>`。单文件下载：`fetch_large_artifacts.py --manifest <manifest.json> --out <个人输出>`。分片复跑：`fetch_sharded_artifacts.py --manifest <manifest.json> --out <个人输出> --names torch objects --threads 8`；运行库使用单独manifest/output、最多4路。均在 `deployment/reproduction_b/robot_campaign/`。请求验证完整Content-Range，每个文件最终验证整文件SHA；分片完成数不是完整性通过。

旧串行下载已确认本任务确切PID21324后停止，进程身份回执为 `serial_handoff_process.json`，前缀保留并作为分片来源；未停止A或其他任务的进程。Torch末段在R2端迟滞，B从同一官方 download.pytorch.org 读取缺失尾部、与前缀拼接，最终整SHA通过；未换版本或修改内容。初次远程ZIP尾部超时被zipfile包装为BadZipFile，此失败不当作文件已损坏证据。

初次元数据读取所用项目.venv没有paramiko，未连上服务器；改用已有系统Python中的paramiko执行同一受控只读脚本后成功。PowerShell日志UTF16按BOM解析，首次UTF8解码失败保留。pure源码首次在系统旧setuptools上遇到pkgutil.ImpImporter错误，转B目录隔离构建后完成。Wheel平台选择最初漏manylinux2010，后补全目标兼容平台后按官方元数据冻结；初次Ruff长行等修正均不改原安装包。

本轮无训练、模型推理、机器人动作或GPU加载。实际Torch导入、CUDA/cuRobo编译、完整资产加载与F/R/L机器人回合仍由A执行，未知和失败保留；不能从来源、安装包或静态闭包得出论文复现成功或本项目优势。
