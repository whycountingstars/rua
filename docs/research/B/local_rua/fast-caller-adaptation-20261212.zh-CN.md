# Fast-RUA 4B 与冻结技能共享执行器适配

2026-12-12，B 接 A046。本入口只更换负责决策的模型，复用 Compile Once 原 runtime、原冻结技能、原感知和原任务判分。它是 `FastRUA4B_shared_executor_adaptation`，不是 Fast-RUA 官方 python-cell/harness 的端到端复现。

候选名 S，独立准备目录和账本。精确新权重见 B050/B055，不能复用旧 PyRUA 参数。模型服务可在 A 分配的另一张卡运行，仿真与原 CLIP 仍在原指定设备。适配器检查完整新权重 SHA和原CLIP SHA，检查实际返回模型名，任何不匹配在动作前失败。

## 原预算与账本

使用原 `episode.py` 的 **orchestrated** 循环及原 `validate_decision`。B 只把 FileBroker 的文件传输替换成同步本地 OpenAI-compatible 服务，并将合法的 `execute_plan` 工具参数作为原决策JSON传回；没有改原 runtime 源码，没有在 fallback 内隐藏模型调用。

原90原语/90仿真秒和240执行墙钟仍生效，原 orchestrated 会在等决策时暂停执行墙钟，但真实 `remote_wall_seconds` 包含模型等待。原账本记录每次决策的输入输出token、延迟/等待、拒绝及错误；额外保留完整API请求、原始回答、usage、图像SHA。模型定价未知为null。外层实验还须计进程启动、验证10GB权重、模型服务启动与关闭成本，不能只比较暂停等待后的240秒字段。

模型输入只有原公开 task_spec、SKILL.md、当前几何观察和实际执行历史，加本回合最近一次已捕获RGB。原物体位姿/布局/判分不传模型；引用的相机图必须属于本候选/本episode。原技能已包含其原有恢复，S仍可调用相同原子技能、observe/state；没有削弱F作为对照。

工具格式与 Fast-RUA 原 python-cell 不同，提示也显式变更，故单独报告适配。截断、不完整/未知工具、未知技能和不合法JSON由原决策校验拒收，不做自动参数修复或静默动作。服务故障保留为设施失败，不算原方法策略失败。

## 准备和执行

在已具备原环境的 Linux，使用新目录准备，明确同原F任务与种子：

```bash
"$SIM_PY" B_bridge/compile_once_entry.py prepare \
  --source /personal/CompileOnce_source \
  --tarball /personal/robotwin-official-6dde571.tar.gz \
  --assets /personal/verified_original_assets \
  --skill move_can_pot_d885e5 --seeds 110001 110002 110003 \
  --work-root /personal/new_Fast_shared_worker

"$SIM_PY" B_bridge/stage_fast_caller.py --work-root /personal/new_Fast_shared_worker
```

然后仅复制相应原F的 `campaign/splits/<seed>.json` 至新候选 splits，保留其完整字节和SHA；未物化成功种子单列，不静默换种子。其它三家族可换对应已冻结原技能，同样各用新目录。

精确新4B权重加载为本地服务、A确认设备后运行：

```bash
"$SIM_PY" B_bridge/fast_caller_entry.py \
  --work-root /personal/new_Fast_shared_worker \
  --checkpoint /personal/Fast-RUA-4B-SFT \
  --clip-path /personal/ViT-B-32.pt \
  --device-uuid GPU-assigned-to-simulation \
  --base-url http://127.0.0.1:PORT/v1 --seed 110001
```

服务必须接收OpenAI工具schema并返回实际模型名 `Haodong082399/Fast-RUA-4B-SFT`；B未交付或启动模型服务，本层依赖A已验证的精确权重服务。仅做单次生成的 `fast4b_probe.py` 不能直接当HTTP服务使用。

## 已做与未做检查

`runs/B_fast_caller_check_20261212_v1/review.json` 通过原决策校验与实际B broker的6个CPU条件：合法参数；未知atom、未知tool、截断、非法JSON被拒；旧模型名被设施拒收。所有正常返回保留原context SHA、usage、未知定价和恰好1次API请求，没有隐藏重试。B使用假模型回答完成接口检查，未启动真实模型或机器人。

原 `compile_once_entry.worker` 仍在每回合前验证48份runtime及冻结技能摘要；独立原episode模块来源必须等于本工作目录，防止常驻路径污染。适配器的临时 provider/runpy 钩子在finally恢复，官方上游源码保持原样。

尚需A实际服务/工具输出、真实同布局机器人和完整成本验证。不得从CPU合同、加载成功或格式探针推导任务成功，也不得把本共享执行器结果填进 Fast-RUA 原论文成绩列。
