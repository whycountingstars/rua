# LOGIV 最短真实运行入口

2026-12-12，B 接 A037。LOGIV 通过检查动作前提与已完成动作之间的依赖，决定继续还是局部修复。本包使用作者公开的重建核心、示例任务及 GPT4o 视觉接口，动作沿用 Compile Once 冻结原语；标记为 `matched_adaptation_LOGIV_reconstructed_core`，不是原论文20任务复现。

## 必需项与已交付项

原公开核心实际调用 Fast Downward（产生符号计划）和 VAL（验证该计划）。二者是本入口的必需项，没有以 B 的小型搜索器替换。此前的 `verify_logiv_bridge.py` 仅用假感知/小型搜索器做 CPU 合同，不是机器人执行。

固定源为 FD `00e36209479b0159b3880ac9d73a19fcd57883e5`、VAL `3c7a1f330bdab0ba28a4762bb45c3f06c27fb6d4`，归档共约2.8MB，均已本机核 SHA。原有 `build_symbolic_tools.py` 在 Linux 普通账户以2线程构建，并实际解原 LOGIV 搬罐符号任务、用 VAL 验证；只有 `built=true` 且 `smoke_tested=true` 才允许本新入口执行机器人。B 尚未在 Linux 构建，必须保留这个边界。

新增 [prepare_logiv_execution.py](../../../../deployment/reproduction_b/robot_campaign/prepare_logiv_execution.py) 将准备、固定源、同布局复制、工具构建与实际回合命令接为一个入口。默认仅准备，不调用模型/GPU；`--build-tools` 做 CPU 构建；`--execute` 才执行已明确分配的 GPU 回合。不会自行选卡，不修改 A 已有环境/源码/产物。

## A 在 Linux 的执行方式

先解包 B 的交付归档到独立目录。以下参数使用 A 的实际路径；工作目录和工具目录须是新目录，保留失败。已经构建好的工具可复用其路径，去掉 `--build-tools`。

```bash
"$PY" B_bridge/prepare_logiv_execution.py \
  --source /personal/CompileOnce_source \
  --tarball /personal/robotwin-official-6dde571.tar.gz \
  --logiv-source LOGIV \
  --dependencies logiv_dependencies \
  --assets /personal/verified_robotwin_assets \
  --reference-campaign /personal/F_move_can/campaign \
  --work /personal/new_LOGIV_run \
  --tools /personal/new_LOGIV_tools \
  --seeds 110001 110002 110003 \
  --clip-path /personal/ViT-B-32.pt \
  --device-uuid GPU-assigned-by-A \
  --model gpt-4o \
  --key-env OPENAI_API_KEY \
  --base-url-env OPENAI_BASE_URL \
  --build-tools --execute
```

`--reference-campaign` 仅复制评测侧已冻结布局，不将布局/物体真值传给策略。先保证所列种子已在原版 F 物化成功；失败或无布局的种子不能静默换成别的种子。执行器逐原语独立记录，当前限90原语、90仿真秒、240执行墙钟；LOGIV视觉请求等待也受原墙钟约束，完整API请求/响应/usage/耗时另外写入 `logiv_adapter/model_calls`。改模型需显式 `--model` 并按实际名称报告，不冒称 GPT-4o 原条件。

默认路径生成 `worker/campaign/candidates/L`，不改或追加 A 的 F 账本。`execution.json` 保存全部命令、返回码、布局字节及逻辑摘要、实际 Python 和模型。准备代码使用源路径导入官方 LOGIV；其元数据要求 Python>=3.11，A 的机器人 Python3.10属于待实测兼容偏差，不能改作者元数据来声称完全一致。

## 已完成验证和限制

B 本机已对 A 昨日 100001/100003 布局实际执行完整准备：`runs/B_logiv_execution_20261212_v1/execution.json`，`prepared=true/executed=false`。完整继承48文件原 runtime 的逐摘要检查和原技能清单检查，布局复制字节保持相同。新增 staging 只冻结实际运行的3个桥接文件，避免无关 B 审计脚本改动使已准备实验失效；旧准备包和历史清单保留。

扶锅动作不在共用执行器中，若计划需要该动作会明确失败，不使用虚假成功。示例中的显式 lift 加上原 place 内部 lift 是已披露动作差异。额外观察计入同原语预算；视觉判断未知会停止，不当成功。没有完整支撑/稳定认证，不把单次图像判定当事实真值。

本包还需要 A 的目标 Linux 工具构建、模型服务和实际仿真，不能以本机准备或旧合同检查写已复现。原版四任务、LOGIV匹配适配、其它无公开实现的方法必须分别报告。
