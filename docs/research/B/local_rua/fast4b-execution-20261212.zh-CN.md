# Fast-RUA 4B：固定权重与最短执行路径

2026-12-12，B 接 A037/A041。Fast-RUA 使用专门训练的模型调用机器人工具；官方 4B 权重可公开取得。本报告区分真实模型生成、官方执行框架的新机器人回合与论文整表复现。

## 已完成的固定与核验

模型 `Haodong082399/Fast-RUA-4B-SFT` 固定 revision `80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101`，`model.safetensors` 为10,350,019,328字节，发布者 LFS SHA256 为 `9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2`。A 正在 207 直接下载；B 应 A041 已停自己的冗余下载，完整模型尚未在 B 下载验收。

现有 PyRUA 4B 的主文件9,078,627,624字节、另有241,200,736字节附加文件，其摘要均不同；不能精确复用其中任何整权重文件。比较原始数据见 `runs/B_official_refresh_20261212_v1/weight_reuse.json`。两者语言层数、hidden_size、词表和视觉层维度相同，只支持尝试复用加载解释器，不证明参数/输出相同。官方新配置标 Transformers5.17.0，旧配置4.57.0.dev0，vision model_type 也不同，须实际导入加载。

7个模型小文件已本机核 Git blob 或 LFS SHA 后取得，保存在 `runs/B_fast_assets_20261212_v3/checkpoint/files/`；tokenizer.json 为 LFS 文件，必须核内容 SHA256，不能拿其 Git 指针 blob SHA1 比较展开后的 JSON。初版错误拒收的回执保留在 v1，v2已修；另一次非运行符号链接解包中止保留在 v2。

官方代码固定 `293c7e176f8a47f36b50f72e4087414dc01a9fe3`，完整 codeload 归档5,977,596字节保存在 `runs/B_fast_assets_20261212_v3/`。2090个常规文件已展开至 `external/repro_sources/B_FastRUA_20261212_293c7e17_v3`，源码未改；第三方 `.claude` 等符号链接只记清单而不跟随，完整原归档仍保留。`source_snapshot.json` 记录每文件 SHA及未物化项；不把独立摘要称作者签名。

## 第一步：真实模型工具格式探针

B 新增 `fast4b_probe.py`，A 用已有支持 Qwen3.5 的解释器、精确新权重和已分配设备运行：

```bash
"$QWEN_PY" B_bridge/fast4b_probe.py \
  --checkpoint /personal/Fast-RUA-4B-SFT \
  --device-uuid GPU-assigned-by-A \
  --image /personal/real_robot_observation/rgb.png \
  --out /personal/new_fast4b_probe
```

默认只要求一次观察工具格式输出，不执行工具。可用 `--request <含messages和tools的JSON>` 注入官方框架实际请求，以替代默认格式探针。启动先核完整10.35GB权重 SHA；记录精确模型名/revision、Transformers/Torch版本、加载、输入输出token、原始token IDs、原始回答、峰值显存及全部探针时间，失败也保存。采用 Transformers eager，不把这个后端的时延叫论文 DFlash2 性能。B 只做过源码检查，尚未运行 GPU 探针。

## 第二步：官方框架机器人执行

原命令为 `examples/eval/eval_robotwin.sh`，Mode B 可连接已有 OpenAI-compatible 后端。保持官方提示、工具及执行器时可接 A 的精确新权重服务；应明确服务后端偏差，不能把旧 PyRUA 模型别名改成新权重。

```bash
API_BASE=http://127.0.0.1:PORT/v1 \
MODEL=Haodong082399/Fast-RUA-4B-SFT \
RUA_HARNESS_PYTHON=/personal/policy_env/bin/python \
RUA_HARNESS_ROBOTWIN_PYTHON=/personal/fast_robotwin_env/bin/python \
SAM3_URL=http://127.0.0.1:SAMPORT \
TASK_CONFIG=demo_randomized TASK=move_can_pot SEED=110001 \
SIM_GPUS=assigned-index EGL=assigned-index \
OUT_DIR=/personal/new_fast_robot_episode \
bash examples/eval/eval_robotwin.sh
```

A 必须先检查当前设备，明确分配模型、分割和仿真设备。不得直接执行自动选多卡的默认 Mode A。默认 `DEPTH=false` 是官方 RGB-only 输入模式，仍可使用 SAM3；它不等于无需分割服务。

官方 `session.py:_scene` 允许 `sam3_url` 为空而不创建感知服务；这只提供明确的无SAM3消融路径，依赖 find/measure 的调用会失去功能，不能冒称论文完整配置。需这种诊断时直接运行模块，明确 `--set sam3_url=`，避免 shell 的空值默认规则又填回服务地址：

```bash
PYTHONPATH=harness/src "$POLICY_PY" -m rua_harness.benches.run \
  --bench robotwin --task move_can_pot --seed 110001 \
  --python "$FAST_SIM_PY" --egl assigned-index --out /personal/new_no_sam_ablation \
  --set api=openai --set api_base=http://127.0.0.1:PORT/v1 \
  --set model=Haodong082399/Fast-RUA-4B-SFT \
  --set sam3_url= --set responses=false --set stream=false --set reasoning_effort= \
  --set skills=false --set depth=false --set max_turns=6
```

## 不能静默复用的仿真环境

新官方安装入口指定 `rlinf-robotwin-runtime==0.1.1`。B 实际下载其471,379字节 pure wheel并核 PyPI SHA256 `62a013b30fac7c0421e758ba069d9eecb19cb7f6cecc733e06e46f6eb4c3c6c1`，包内元数据要求 Python>=3.10,<3.12、Torch2.7.1、SciPy>=1.15.3、Warp1.11.1。现 Compile Once 环境为 Torch2.8/SciPy1.10.1/Warp1.5.1，不能把新包直接安装进去而宣称相同环境。

Fast 资产固定 revision `c15cc97be71e35244b6605d2d84c187f8565cc4d`，旧 Compile Once 为 `3dc3b798668feb99ac61cc9086d84cbcc3d79186`。可逐 archive SHA 核实内容是否相同后复用文件，不能仅凭目录名复用快照身份。cuRobo v0.7.8 与现 d64c4b005459db10c5dd867d8b30a87d5bda9bdb 指向同 commit，但分发版本/依赖及实际导入仍要记录。

SAM3 官方仓库 API 仍为 manual gate。B 没有读取或传出凭据，没有下载门控权重，也不绕过授权。A 可核已授权本地 `sam3.pt` 与原配置；没有权重时，记录完整配置未满足或明确无SAM3消融。

SCAR/ForkCast 当前原论文 HTML仍未提供可认证的作者实现链接；ForkCast原文仍写 Code will be released。GitHub定向检索403限流保留，不把有限检索说成全网无代码。机制匹配重建必须单列，不填作原版复现结果。
