# 本地 LIBERO-PRO＋远程模型

本任务使用 Windows 本地仿真、Codex CLI 0.155.1＋GPT-5.6-sol 远程规划，以及 204 节点的 Pi0.5 LIBERO-130 动作模型。用户已选择暂不调用 SAM3；它是根据文字／点击分割目标的视觉模型。

本目录是独立部署配置；旧 `D:/Sim_VLA` 和旧 openpi 服务入口继续属于原任务。新的 VLA 使用端口 18105。

```mermaid
flowchart LR
  A[远程 GPT-5.6-sol] <-->|Responses API| B[本地 Codex]
  B <-->|MCP Python cells| C[PyRUA-Lean 与 RPent toolkit]
  C <-->|本地 HTTP RPC| D[本地 LIBERO-PRO / MuJoCo]
  C <-->|SSH 隧道 18105 / HTTP RPC| E[204 Pi0.5 LIBERO-130]
```

## 已验证与边界

- 真实场景加载通过：`../runs/card_20261201_183200/card.json` 与该目录两路相机图像。
- 真实 Codex 控制通过：`../runs/planner_20261201_183418/result.json`；4 个 Python cells、39 次机器人接口调用，原生任务成功为 false。该回合未启用 VLA，不能作为 VLA 验证。
- 首次回合发现初始化的 15 个稳定步骤导致底层 horizon 提前耗尽；已修正，并在 `../runs/boundary_20261201_184035/report.json` 验证 30 个评测动作后正常截断。
- 离线检查：本项目基础 32 项、RPent 相关 45 项、本地 adapter 35 项分别通过；证据在 `records/`，详细历史见 [维护记录](../maintenance.md)。
- 远程 VLA 权重完整 SHA256 已通过；204 上原始模型完成真实 GPU 推理，输出有限值 `1×5×7` 动作，证据为远程 `logs/inference_smoke.json`。
- 真实本地观测的 VLA 动作闭环通过：`../runs/vla_smoke_20261201_191806/result.json`，两次模型调用、本地执行 10 个动作步。原生任务成功为 false，此短测只用于部署验证。
- Codex＋远程 VLA 组合入口通过：`../runs/episode_20261201_192117/result.json`。实际执行 `pi0_pick`，内部请求模型 7 次、执行 35 步；整个回合共 200 动作步，正常结束，原生成功为 false。VLA 抓取原语的启发式 success 为 true 不等于任务已完成。
- Flash＋4B Coder、SAM3、论文成功率、完整基准评测均不在当前已验证范围内。

本次验证后已停止本任务模型服务并关闭隧道，后续使用需要重新执行启动入口。远程证据已收集到 `records/remote_204/`，当前动态状态以 `Check_Remote_Status.cmd` 为准。

## 本机入口

原任务目录：`D:/量化数据/rua-main`。英文入口 `D:/RUA_Local` 是指向它的目录联接，供 MuJoCo 读取资产；两者指向同一份文件。请通过英文入口启动。

1. `Run_Simulator_Check.cmd`：加载场景，保存任务卡和图像后退出。
2. `Run_Codex_Simulator.cmd`：无需 VLA，使用远程 GPT 规划和本地脚本原语。
3. 依次使用 `Start_VLA_Server.cmd`、`Start_VLA_Tunnel.cmd`、`Run_Codex_VLA.cmd`。隧道窗口需要保留。模型冷启动约 1–2 分钟，客户端会等待服务就绪。
4. 用完 `Stop_VLA_Server.cmd` 释放远程 GPU，然后关闭隧道。

场景与模型参数见 [config.json](config.json)。默认 task=0、seed=0，max_turns=4、max_episode_steps=200、budget_s=180，是短回合部署配置，可能因预算不足失败。`gpt-5.6-sol` 可改为服务提供的 `gpt-5.6-terra` 或 `gpt-5.6-luna`。

命令行示例：

```powershell
$env:RUA_LOCAL_ROOT = 'D:\RUA_Local'
& 'D:\RUA_Local\.venv\Scripts\python.exe' 'D:\RUA_Local\deployment\run_local.py' --sim-only --max-turns 4 --budget-s 180
```

规划器凭据仅通过已有环境变量 `OPENAI_API_KEY` 读取；远程连接凭据复用 [远程算力配置](../../远程算力/当前配置说明.md)。不要把密钥放进 JSON、TOML、cmd 或聊天记录。

## 版本与重建

| 内容 | 固定版本 |
| --- | --- |
| 输入项目 | `rua-main.zip`，SHA256 见 `records/environment.json` |
| RPent | `886b3b274d3dd30bbc15615ea512d65ae90bc8b3` |
| LIBERO-PRO | `d1e11fb181b8544487d27742c0caa3a4d46452ad` |
| LIBERO | `a8323074d93a09e32bd898630a70531b1f51bc77` |
| rpent-openpi | `a560f4dd8205b8423ecd4c8a0fabb5f54140b8a0` |
| RPent-RLinf | 0.3.0，运行子集安装 |
| 本地 Python / 物理引擎 | 3.11.10 / MuJoCo 3.3.0 / robosuite 1.5.2 |
| Pi0.5 权重 | `RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT`，revision 见 `checkpoint_manifest.json` |

外部代码在 `external/`，不把 `.venv`、模型权重、源码镜像、Codex 缓存提交到团队代码库。本任务新增代码与外部补丁可以纳入团队版本管理；补丁见 `patches/`，依赖快照见 `requirements-local.windows.lock.txt`。

需要重建时先准备 Python 3.11 独立 venv 和上述固定源码；安装本地 torch CPU 2.7.1，安装 `requirements-local.windows.txt` 与本项目 `[dev]`；安装 LIBERO／LIBERO-PRO editable 包；RPent-RLinf 用 `pip install --no-deps rpent-rlinf==0.3.0`，避免引入整套训练依赖。最后执行 `prepare_windows.py`。具体安装结果和差异以 `capture_environment.py` 的快照为准。

`prepare_windows.py` 只对匹配的源码片段做幂等兼容修改，版本不符会拒绝替换。底层 horizon 加 15 是为 reset 留余量，RLinf 的评测动作预算不变；原生成功判定未改。

## 远程资源与状态

代码／权重：`/home/wangxiaoyu/rua`；环境／缓存：`/mnt/conda/wangxiaoyu/rua`。环境通过 site path 复用旧 VLA 环境中的 torch/JAX，任务自身覆盖依赖保存在新环境中。

后台会话采用 `rua-*` 名称。模型服务启动前检查显存并指定一个设备，监听节点 loopback，单次最多 1 小时；用完仍需主动停止。

`remote_status.sh` 可通过现有 `remote_vla.py --script` 查看下载、依赖和 GPU 快照。权重下载的最终标记是 `logs/download_complete.json`，大型文件需通过完整 SHA256，只有文件夹存在不代表下载完成。

本地也可双击 `Check_Remote_Status.cmd` 查看服务状态。场景运行默认保存回合视频与状态快照，不自动打开三维交互窗口；视频在本次 `runs/` 目录的 `episode.mp4`。

## 后续共同优化

先固定一套任务／种子／预算保留基线，再比较 prompt、图像分辨率、代码单元预算和动作原语；同时记录原生成功率、规划 token、远程时延、仿真步数和失败原因。下一阶段接入 Flash＋4B Coder 时单独建立实验配置，避免把这次短回合的条件混入对照组。
