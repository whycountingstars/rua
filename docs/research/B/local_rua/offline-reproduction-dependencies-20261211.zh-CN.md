# Linux 离线依赖与冻结抓取接口补查

2026-12-11 后续交付：[Torch 运行依赖完整交付](torch-runtime-delivery-20261211.zh-CN.md)。21 件运行库已全部整 SHA 通过；合并小包后目标 Linux3.10 元数据闭包无缺口、无冲突。下文保留早先阶段记录，目标机安装、编译与实际机器人运行仍由 A 验证。

2026-12-11，B 接 A026—A027。用于推进原方法真实机器人仿真复现；本包没有启动仿真、模型或 GPU。Python 安装包在本机下载与核摘要，不代表目标 Linux 安装或运行已通过。

## 离线交付

最新归档是 `runs/B_robot_campaign_20261211_v1/B_offline_cp310_linux_v2.tar`，旁边的 `.sha256.json` 保存整包大小和摘要。旧 v1 保留；v2 补入构建入口与依赖来源清单，不改安装包内容。

[69份安装包清单](../../../../runs/B_robot_campaign_20261211_v1/offline_inventory_v2/inventory.json)逐项保存原 PyPI URL、版本、大小、实算 SHA256、发布者 SHA256、Requires-Dist，全部相符；没有下载 torch。归档含普通账户运行/桥接/构建/核验脚本、FD/VAL固定源码和 toppra/ANTLR 源码包，方便 A 一次传输。A 负责实际传输与在个人目录安装，本包未操作 A 环境或共享 `.venv`。

主要基础包为 numpy1.26.4、SAPIEN3.0.0b1、mplib0.2.1、Open3D0.18.0、scipy1.10.1、opencv-python-headless4.10.0.84、transforms3d0.4.2、trimesh4.4.3、scikit-learn1.3.2、imageio2.34.2、PyYAML6.0.2。另含 Cython0.29.37、gymnasium0.29.1、h5py3.11.0、numcodecs0.12.1、zarr2.18.3 等准备包。官方没有锁死的辅助版本是 B 为这次离线环境选择的版本，不冒称论文原环境的完整锁文件。

cuRobo 的精确 setup.cfg 已只读保存，直接依赖所需的 pybind11、networkx、numpy-quaternion、setuptools_scm、yourdfpy、warp-lang、scikit-image、importlib_resources、tqdm、wheel、numpy/scipy/PyYAML/trimesh 都有对应安装包；torch 由 A 已有独立路径提供。warp-lang1.5.1、numba0.60.0、llvmlite0.43.0 等选定版本需要 A 的实际导入验证，不能仅凭满足元数据就称 CUDA 扩展已兼容。SDK 包采用 OpenAI1.109.1、Pillow11.3.0，并附其下载时解析的依赖。

二进制目标是 CPython3.10 / Linux x86_64；Open3D 这份 wheel 要求 glibc>=2.27。并非所有传递依赖都已封闭：本轮按 A 请求优先提供基础及 cuRobo 直接依赖。**不能把归档称为从零离线一键安装环境**；目标环境安装后要保留 `pip check` 与真实 import 的失败。可依据 inventory 中 Requires-Dist 继续补包，不能让在线解析静默升级 numpy 到2.x。toppra0.6.3只有发布者源码包，本包也保留 ANTLR4.9.3 源码，二者尚未构建。

## 固定符号工具入口

[固定来源及摘要](../../../../runs/B_robot_campaign_20261211_v1/logiv_dependencies/dependencies.json)：Fast Downward 为 00e36209479b0159b3880ac9d73a19fcd57883e5，归档 SHA256 `2508024df6e349792f603b28e466b64b7a6e1825aadc70ca671180d23763f28b`；VAL 为 3c7a1f330bdab0ba28a4762bb45c3f06c27fb6d4，归档 SHA256 `8bff4df65753b6f1e97788cd7a5c1e168acef6d2ae71aa64e2abb45f21b8df57`。这些是 B 实际取得并冻结的官方版本，不声称与未公开的论文工具版本完全相同。

[构建入口](../../../../deployment/reproduction_b/robot_campaign/build_symbolic_tools.py)先逐份核归档 SHA、安全解包到新目录，默认只准备。B 已实际准备到 `symbolic_tools_prepare/entrypoints.json`，`built=false/smoke_tested=false`；没有发布未构建的 Linux 二进制。

Linux 普通账户在解包后的包目录运行：

```bash
PY=/personal/env/bin/python
"$PY" B_bridge/build_symbolic_tools.py --dependencies logiv_dependencies --work /personal/new_symbolic_tools --execute --logiv-source /personal/B_LOGIV
```

需已有 C++20 编译器和 CMake（离线包有3.31.6安装包），不作系统安装。脚本只用2个CPU线程：FD 使用 CMake Release / USE_LP=NO；VAL 使用 Release / SUPPORT_EXTERNALS=OFF、只构建 Validate。生成入口为 `new_symbolic_tools/FastDownward/fast-downward.py` 与 `new_symbolic_tools/VAL_build/bin/Validate`。若提供 LOGIV 源，则构建后实际解官方 move_can_pot 符号任务并经 VAL 复核，保存 plan、二进制 SHA 和退出码。LOGIV 的 Python>=3.11 元数据要求与 F 的3.10差异仍须按前报告保留；B没有实际验证3.10运行。

toppra构建的前置是 numpy1.26.4 / scipy1.10.1 / setuptools / wheel / Cython，避免构建隔离另取新版 numpy。A 可在个人环境从已封存源执行 `python -m pip wheel --no-deps --no-build-isolation toppra-0.6.3.tar.gz --wheel-dir <个人输出目录>`，再安装生成的当地 wheel；本包未执行该 Linux 编译，也未把 Windows wheel充数。

## 抓取签名与完成位置边界

[原源码实算](../../../../runs/B_robot_campaign_20261211_v1/frozen_grasp_review_v2/review.json)共17项通过。原 `validate.load_skills` 加载 d885e5：`grasp_can(api, {"arm": ...})` 合法，缺少 x/y 时内部定位，然后发运动和闭爪。左右初态 API fixture 均通过；score=0.05 正好边界会严格拒绝，拒绝时没有运动。

原 `validate.load_perception` 与真正的 sklearn DBSCAN 在合成世界点云运行：初态左右(±0.28,0.10)分数约0；典型完成位(±0.18,0)仍 found=true，但分数0.071545高于严格门槛0.05；接近验收区域边缘(0.198,0.034)分数0.032273可通过。因此不能说所有完成位置都不可见或必拒绝。

源码的分数包含初始区间偏置：`4*高度误差+2*半径误差+到x[.245,.315]的距离+到y[.035,.165]的距离`。理想估计中心(.18,0)仅位置项为.100，实际合成图被侧带裁切、中心估计偏移后得.071545。原 fallback 首轮可猜测 score<.15；桥接的 arm-only grasp 经过严格 locate，所以恢复时重新抓已搬动物体可能拒绝。本轮保持原技能不改，Verifier 不把 spawn score 当完成状态。该限制没有被包装为本项目优势。

初轮检查因本机缺 sklearn 停止，随后仅向 B 的 `runs/.../cpu_dependencies` 安装 CPU 依赖，未修改共享 `.venv`；复跑命令给 `check_frozen_grasp.py --cpu-deps <该目录>`。下载失败也保留：首轮平台筛选漏 manylinux_2_27，后补；zarr2.18.7无匹配轮子，改为独立支持版本2.18.3；asciitree0.3.3无wheel而终止的一次辅助批次，随后去掉该项完成其余辅助轮子，未冒称完整依赖闭包。读取 README 时一次 GBK控制台错误用显式UTF8修正。
