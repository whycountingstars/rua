# PyRUA-Lean 维护与实验记录

当前 4B 状态以文末「2026-12-02：4B 真实推理、失败归因与断线后收尾」及 [实验方案](docs/4b-perception-plan.zh-CN.md) 为准。下方早期“进行中”段落保留当时状态。

2026-12-03 起，按用户指定使用 [maintence.md](maintence.md) 作为新协作简记与操作记录入口；本文件保留既有详细历史。规则调整、感知采样/评测与 SFT 导出等后续进展请沿该入口阅读。

## 2026-12-02：4B 基线接入与感知后训练调查（进行中）

- 目标：尝试原版 4B，分析不稳定、不能节省 token 的原因，探索稳定识别、定位、相对位姿与阶段状态的感知辅助模型；不预设后训练必然解决系统问题。
- 调查：原模型为 Qwen3.5-4B 在 45 个 LIBERO-PRO 实例上 GRPO 的代码控制器。源码中 temperature=1、max_tokens=8192、子任务重新携带上下文和图像；部分 scoped 观察依赖目前关闭的 SAM3。顶层 generation 不包含全部工作器和 appearance 费用。详见 `docs/4b-perception-plan.zh-CN.md`。
- 本地改动：`deployment/run_local.py` 接入原有 `--coder-*` 参数；新增 `deployment/coder4b/` 独立部署、严格工具协议、流水线审计、固定图像重放、真实只读委派和感知几何合约。新增方案文档。未启动训练或替换原有 VLA 环境和策略。
- 验证：4 项本地合约测试、仓库 coder/handoff 110 项通过；Linux HTTP fixture 的 8 路分片和断点测试通过；Ruff 通过（后续修改需重查）。人工像素＋真实历史深度帧的几何短测在 `deployment/coder4b/geometry_smoke.json`，不属于 4B 识别结果。
- 历史统计：3 个同任务/seed 回合无 4B，原生成功均 false，初始 agentview 图片 hash 一致。组合回合 input=245618、cached=196352、uncached=49266、output=4138；8 次反投影约 0.157s、8 次 state 读取约 0.050s。见 `deployment/coder4b/pipeline_audit.json`。不能据此判断 4B 成功率和节省比例。
- 远程检查：204 当次初见 7 张 2080 Ti，后续一次 8 张，基本空闲，UUID 为占位值；启动时需重新核对 index/PCI。200、207 做网络只读检查；200 的 us 线路可下载，共享目录可复用，未修改旧节点配置。
- 新环境：`/mnt/conda/wangxiaoyu/rua/coder-env`，只读复用旧 torch；独立安装 transformers 5.3.0、HF hub 1.33.0、accelerate 1.12.0，导入 Qwen3.5/AutoProcessor 通过。初次缺 httpx、PyPI 超时，补依赖并用清华源后通过。未升级 Pi0 环境。
- 权重固定为公共 repo `DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B` revision `0f8014190d645392e9da2859f087e7b200849935`。主文件 SHA256 `400f08536d9a24b959713c7e2f680e5619033965845f0b41fa08ee4a7cc84124`，额外分片 SHA256 `e5fc485d419f2c554169c1fc441f57a1a45a50673bdb4e41d3dd0261b21abe7c`。额外分片含 15 个 mtp 参数，兼容推理不启用投机解码。
- 下载失败与纠正：HF/镜像多次 SSL 超时或重置；改本机暂存小文件、200 下载大文件。初版分片临时路径后缀碰撞导致额外分片 hash 失败，未加载 GPU；已隔离旧缓存、逐片独立临时路径、全局单 owner 锁、严格 Content-Range、整文件 hash，并添加 Linux 8 路回归测试。v2 额外分片已完整 SHA256 通过，主文件传输中。旧 owner 与 curl 全部停下后才恢复已有 transfer，且校验所属范围。所有权重最终以完整 SHA256 为准。
- 其他操作失败已修正：仿真 venv 缺 paramiko，远程工具改用系统 Python；调用尚未创建的 status 文件失败；一次维护补丁上下文错误，检查后重写，未计作验证成功。
- 目前 GPU 4B 推理、固定图像重复性、真实只读工具往返及节省效果尚未验证；后续追加最终结果、证据和收尾状态。

## 2026-12-01：首次检查与部署准备（进行中）

- 用户目标：本地 LIBERO-PRO 仿真＋远程模型，规划器使用 Codex＋GPT-5.6；下一阶段 Flash＋4B Coder。
- 已完成：展开根目录 `rua-main.zip`；阅读项目、RPent 固定版本与现有远程部署记录；建立独立 `.venv`（Python 3.11.10）。
- 外部版本：RPent `886b3b274d3dd30bbc15615ea512d65ae90bc8b3`；LIBERO-PRO `d1e11fb181b8544487d27742c0caa3a4d46452ad`；LIBERO `a8323074d93a09e32bd898630a70531b1f51bc77`。
- 远程只读检查：204 可连接；当次账号可见 GPU 为 RTX 2080 Ti 11264 MiB，已用 1 MiB、利用率 0%；未发现本账号 tmux 服务。动态资源使用前仍需重查。
- 发现：旧环境是标准 LIBERO／MuJoCo 2.3.7，项目要求 LIBERO-PRO／MuJoCo 3.3.0；旧 WebSocket openpi 服务与 RPent HTTP RPC 不兼容，且权重来源不同。
- 已观察到的失败：RPent 在 Windows 导入 `fcntl` 失败；初次 RLinf 全量依赖解析引入无关训练栈，已中止，改为安装推理所需子集。数次只读探测受 PowerShell 引号或路径通配符影响，未据此推断服务器故障。
- 待验证：Windows 仿真、真实远程模型、Codex 规划器、SAM3，以及单回合原生判分。后续在本文件追加结果。

## 2026-12-01：Windows 仿真与 Codex 真实闭环

- 用户补充：先不调用 SAM3。已解释其为目标分割模型；官方权重 HEAD 返回 401，本机与远程未发现对应 HF 登录，未下载或伪造分割服务。
- 模型目录接口查询确认 GPT-5.6 提供 `gpt-5.6-sol`、`gpt-5.6-terra`、`gpt-5.6-luna`；配置选 `gpt-5.6-sol`，使用原有 API 网关与 `OPENAI_API_KEY`，未保存密钥。
- 本地：`.venv` 安装 MuJoCo 3.3.0、robosuite 1.5.2、torch 2.7.1+cpu、numpy 1.26.4、RPent-RLinf 0.3.0 运行子集、Codex CLI 0.155.1。依赖隔离于旧 `D:/Sim_VLA`。
- 兼容处理：RPent 文件锁换 portalocker；Windows WGL；先初始化仿真 worker 再启动 HTTP/stdin-watch 线程；使用 `D:/RUA_Local` 目录联接，避免 MuJoCo 资产中文路径读取失败；LIBERO-PRO 路径保留该入口；Codex 子进程保留 Windows 必需环境。补丁重放入口 `deployment/prepare_windows.py`。
- 真实场景：`runs/card_20261201_183200` 成功生成 task card、agentview/wrist 图像，suite `libero_object_swap`、task 0、seed 0，任务文字为 “Pick the alphabet soup and place it in the basket”。
- Codex 真实运行：`runs/planner_20261201_183418`。无 SAM3／无 VLA，GPT-5.6-sol 生成执行 4 个 Python cells，39 次机器人接口调用，记录 185 个仿真动作步。`status=call_budget`，`environment_success=false`；抓取／搬运叙述仅来自模型报告，不替代原生判分。保存 `result.json`、`calls.jsonl`、`tool_turns.json`、workspace、模型事件和视频。
- 发现并修复：原先 `init_params.horizon=max_episode_steps` 包含了 reset 的 15 个稳定步骤，底层在 185/200 时提前拒绝动作。现在底层 horizon 加 15，RLinf 评测动作上限保持不变。真实边界验证 `runs/boundary_20261201_184035/report.json`：30 个动作步后正常 `truncated=true`，无原生任务成功。
- 自动检查：基础接口 32 通过；RPent memory/RPC/toolkit 45 通过；本项目 play/env/libero/primitives 35 通过。早期失败包括 Windows 路径分隔符和环境变量大小写假设，已按实际平台契约修正，保留失败历史说明。JUnit 位于 `deployment/records/`。
- 维护工具范围修正：一次格式化误包含本任务 Codex 自动生成的插件缓存；已确认均为任务内普通目录，未触及全局 skill 源。随后排除 `deployment/codex`、`codex-cli`、`external` 等运行目录，仅检查任务源码。

## 2026-12-01：远程 LIBERO-130 模型准备（进行中）

- 独立路径：代码和权重 `/home/wangxiaoyu/rua`；环境／缓存 `/mnt/conda/wangxiaoyu/rua`。原有 openpi 环境通过只读 site path 复用 torch/JAX，不修改旧环境。
- 下载清单：`deployment/checkpoint_manifest.json`，模型版本 `6222623f635769bfc73c9472e29fab9b7fd8e027`；权重 7,473,091,464 字节，SHA256 `4d9089c941793f170b625c2ed0ac7a3aa09b6f103e52dbbc82e67301529d6683`；不下载 optimizer.pt。
- 失败与修正：uv 可执行路径首次指向包目录，已修正到 `tools/uv/bin/uv`；HF snapshot API 连接重置，改为已验证可连通的固定版本文件直链；Python requests 并发连接超时，改用 curl Range 和可恢复分片；一次依赖解析试图重新下载较新 torch/CUDA，已停止并改为固定版本、no-deps 安装所需子集。
- 当前尚未通过：官方 VLA 权重完整校验、GPU 推理、真实本地观测的远程 VLA 动作闭环。不能把已通过的 Codex＋脚本原语回合称为 VLA 验证。

## 2026-12-01：权重校验恢复与规划复测

- 首次拼接文件 SHA256 为 `6b154bcf317a2ec6c4bb7a199992d766f6f9814381f917fcb31daf3a2b40a404`，与清单不符，未加载至 GPU。发现被 Ctrl+C 中断的线程下载器仍在退出等待中写分片，已终止确认属于本任务的下载进程，按 Content-Range 修复缓存并加入独占文件锁。
- 8 个分片首部和另外 40 处抽样均与源站相符，但不替代整文件校验。重新下载旧前缀后，完整 7,473,091,464 字节文件 SHA256 已恢复为清单值 `4d9089c941793f170b625c2ed0ac7a3aa09b6f103e52dbbc82e67301529d6683`，另通过 metadata.pt SHA256 和所有文件大小验证，远程已生成 `logs/download_complete.json`。证据：远程 `logs/repair.log`。
- 204 小型 PyTorch BF16／FP16 矩阵检查均通过；工具报告 `bf16_supported=true` 只用于当前环境兼容判断，不据此宣称硬件具备某种原生 Tensor Core 能力。证据：远程 `logs/precision_probe.json`。
- 另查 207：当次账号无可见 GPU；200 当次可见 7 张 2080 Ti，未使用。继续使用 204，未修改共享 VLA 节点配置。
- 修复后规划复测：`runs/planner_20261201_190046`，无 SAM3／无 VLA，8 次代码调用预算、500 动作步上限、300 秒墙钟上限。实际 7 个 Python cells、64 次机器人接口调用，恰在 500 动作步正常停止，`status=completed`、`environment_success=false`；模型报告搬运时滑落。与首次回合相比底层提前终止异常已消失，仍不代表基准任务成功。
- 校验脚本修复期间的数次本地／远程 Python 语法失败已纠正；最终部署 Python 文件均通过编译和 Ruff 检查。未把失败步骤记作成功。

## 2026-12-01：远程 VLA 与真实本地动作验证通过

- 模型：`RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT` 固定 revision，RPent 原生 openpi_pytorch 加载，保持模型默认精度；204 上 `CUDA_VISIBLE_DEVICES=0`，未修改权重文件。
- 远程：加载约 92.6 秒，包含合成观测首次推理的启动约 104.1 秒；输出 `[1,5,7]` 且全部有限值，随后监听 loopback `18105`。观测显存约 7602 MiB。记录 `logs/inference_smoke.json` 明确标注它不代表任务成功。
- 真实闭环：`runs/vla_smoke_20261201_191806`，本地 RPent/LIBERO-PRO 的真实两路相机和 8 维状态，经已有 SSH 路由隧道请求模型，2 个动作块在本地执行 10 步，EEF 位置从约 `[-0.1485,0,0.2613]` 变为 `[-0.1269,-0.0625,0.2388]`，`status=passed`、`environment_success=false`。保存视频、调用日志、任务卡和状态。
- 第一次 VLA smoke 已执行动作但收尾错误调用 `stop_all` 的参数，导致未写最终 result；已改用既有 `stop_all(toolkit, daemons)` 后重跑通过。首次产物保留，不把首次收尾失败记为通过。
- 进程验证：成功 smoke 结束后本地没有残留 env_server／spawn worker；模型服务暂保留供组合入口验证，验证后需单独停止并查询显存。

## 2026-12-01：组合入口验证与收尾

- `runs/episode_20261201_192117`：Codex CLI 0.155.1＋GPT-5.6-sol，启用远程官方 VLA，SAM3 关闭；4 次代码调用预算、200 动作步上限、180 秒墙钟上限。
- 实际结果：3 个 Python cells、28 次机器人接口调用、200 动作步，`status=completed`、无运行错误、`environment_success=false`。该回合是部署闭环验证，未完成将罐头放进篮子的原生任务。
- 真实 VLA 使用证据：`calls.jsonl` 的 `pi0_pick` 调用 `ok=true`，请求 “pick up the blue soup can”，7 个模型动作块、35 个仿真步、约 29.90 秒；抓取启发式 success=true。整回合仍由基准判为 false，不能把原语 success 当成任务成功。
- 收尾：首次 Ctrl+C 等待后模型仍占显存，已强化停止脚本，只匹配本账号且 argv 含精确任务 `serve_remote.py` 的进程，先 SIGTERM、必要时 SIGKILL，不操作其他项目。复查本任务模型进程已停止，原占用卡从约 7.6 GB 降至约 4 MiB，其他可见卡约 1 MiB。隧道已关闭，本地 18105 不再监听；本地无残留仿真 env_server。
- 证据收集入口 `deployment/collect_remote.py`，最终远程状态与版本保存在 `deployment/records/remote_204/environment.json`；权重校验、精度小矩阵、真实模型推理报告和日志也在该目录。
- 限制与下一阶段：本阶段完成本地 LIBERO-PRO＋远程 VLA＋Codex/GPT-5.6 的最小部署，未启用 SAM3／Flash＋4B Coder，未做完整基准和成功率评测。保留失败回合作为后续动作与预算优化基线。

## 2026-12-02：4B 真实推理、失败归因与断线后收尾

- 目的：继续用户要求的 4B 接入与不稳定/节省 token 调查，整理可供合作讨论的结构导读与后训练方案。本段补齐上方同日早期记录，不把当时未通过的步骤改写为成功。
- 权重与环境：主权重 9,078,627,624 字节、额外分片 241,200,736 字节，完整 SHA256 分别为 `400f08536d9a24b959713c7e2f680e5619033965845f0b41fa08ee4a7cc84124`、`e5fc485d419f2c554169c1fc441f57a1a45a50673bdb4e41d3dd0261b21abe7c`；其余文件也逐一验证，见 `deployment/records/coder4b_204/coder_download_complete.json`。下载期间出现 JuiceFS EIO，随后 200/204 全文件读取校验一致。独立 Transformers 5.3.0 环境成功加载，missing/unexpected/mismatched keys 均为空；旧 Pi0 环境未改。
- 已通过的真实模型验证：`runs/coder_http_20261202_145858/result.json` 两次文本工具调用及结果回放通过，墙钟约 5.57/4.41 秒。只证明协议往返，不证明视觉、机器人成功或节省。
- 已证实的视觉错误：`deployment/records/coder4b_204/coder_replay_20261202_153306/result.json` 为节点本地 HTTP、同一真实场景图。temperature=0 两次均输出相同背景框/点，25.91/25.89 秒，每次 699 输入、92 输出 token；temperature=1 一次选到另一错误区域并包 Markdown 围栏，26.83 秒、699/98 token。人工复核 `runs/coder_replay_20261202_142803/repeat_00_selection.png`，目标蓝黄罐头在画面更上方。三次均 HTTP 200，未截断。这是单场景短 JSON 诊断，不是原版完整训练提示的基准复现，不外推总体准确率。
- 完整提示失败：`runs/coder_delegate_20261202_154034`（2 卡）、`runs/coder_delegate_20261202_160428`（3 卡）均 150 秒超时、0 Python cells/0 动作。服务日志证明 SDPA CUDA OOM，单张量试分配 5.15 GiB；把权重分到三张卡并未解决中间激活峰值。这属于当前兼容推理后端失败，不能记为模型推理能力失败。
- 精简角色部分验证：`runs/coder_compact_20261202_162204/calls.jsonl` 中真实 4B 生成代码调用 state/back_project，人工给定像素 (row=450,col=430)，获得表面点 `[-.1672,-.0806,.0591]` 世界米，0 动作；之后 generic runtime 访问旧 LiberoRobot 缺少的 `_reported_success` 出错，未完成最终报告。smoke 加兼容 accessor 后，`runs/coder_compact_20261202_165155` 又在工具前 HTTP 502，不能称为闭环通过。
- 本次收尾修改：精简 smoke 单独传入 `httpx.Client(trust_env=False)` transport，避免本地 SSH 入口继承系统代理；未改通用 runtime 默认行为。服务本地代码加输入 4096 token 保护，尚未上传/GPU 验证，不能当作测得安全上限。更新后的启动配方为 GPU 1/2/3、各 3 GiB 权重预算；仍不宣称完整长提示可用。保护与代理修复后的端到端报告仍待复测。
- 其他失败留档：从中文 resolved 根路径启动 MuJoCo 曾失败，smoke 改为导入前设 `RUA_LOCAL_ROOT=D:/RUA_Local` 与 absolute 入口；本地隧道经历 WinError10053。断线后一次从英文联接使用 `../远程算力` 读取失败，改用真实绝对路径。Ruff 首次复查发现 smoke 导入顺序及两行过长，已修正后通过。
- 文档：新增 `docs/project-map.zh-CN.md`，解释目录、核心文件与任务数据流；更新 `docs/4b-perception-plan.zh-CN.md` 的实测结果、限制、重启步骤及训练对照。尚未启动训练，尚无端到端成功率、固定帧率或省 token 结论。建议先感知 SFT/LoRA，再评估时序状态，奖励与误差清晰后才考虑 RL/偏好优化。
- 验证：断线后 Ruff 检查 `deployment/coder4b` 与 `deployment/run_local.py` 通过，compileall 通过，4 项合约测试通过。此前 110 项 coder/handoff 测试已通过，本次未改核心运行代码，未重复跑。几何合约通过不代表目标识别正确。
- 收尾：此前已停止精确本任务模型 PID 838528；本次重新收集远程日志和 GPU 快照，所有可见卡约 1 MiB，证据 `deployment/records/coder4b_204/gpu_final.csv`。核验 argv 后关闭本任务隧道 PID 19492、5588；本机复查无任务 tunnel/env_server/spawn worker。未为补报告重启模型。远程交叉记录见 [远程维护记录](../远程算力/maintenance.md)。

## 2026-12-05：ICML 2027 投稿审查（完成）

- 目的：结合 rua-main 现有工程、实验及用户指定 harnessvla paper 文献，分析独立研究贡献和 ICML 2027 投稿路线。用户确认原 arXiv 论文非本实验室，三人实际参与、算力充足且有实机。
- 负责范围与交付：[简记](maintence.md)、[分析报告](docs/research/icml2027/submission-strategy.zh-CN.md)、[核验脚本](docs/research/icml2027/audit_evidence.py)、[核验结果](docs/research/icml2027/evidence-audit-20261205.json)、公开来源/PyRUA 全文/六篇本地 PDF 文本 JSON 存档；未修改原实验数据或控制源码。
- 检查与结果：独立重新解析 B11 三组严格目标集合并复核相同 SHA 的历史 hybrid 源码；hybrid/token 数值仅核算既有汇总。Ruff/格式、JSON、文档本地链接与九项输入哈希检查通过，详见简记。未做别名组独立计分、完整 benchmark 复现、新模型或仿真实验，也未验证候选研究的有效性/新颖性。
- 结论边界：宽泛事件触发/介入恢复与 AoG、X-Harness 等已有直接重合；建议先检验推理延迟条件下的介入收益学习，或有独立科学发现的评测路线。官方 2027 日期与贡献分类按 2026-12-05 读取内容记录，12 月中旬需重查流程更新。
- 限制与后续：报告为待验证方案；没有录用概率或保证，不自动启动训练/远程/GPU/其他 agent。原模型、失败历史和 global.md 保持；异常与修正留在简记，不将失败脚本记成通过。

## 2026-12-05：新增 harness/VLA 文献调研（完成）

- 目的与范围：回应用户新添论文，更新 rua-main / ICML 选题判断。只读用户参考目录原 PDF，并查询公开论文及代码说明；产物集中在 docs/research/icml2027/，不改已有控制源码、模型和实验数据。
- 交付：[八篇调研报告](docs/research/icml2027/literature-update-20261205.zh-CN.md)、原报告追加修订说明、14 篇清单、8 篇逐页文本、22 项公开来源、26 点证据定位及核验脚本 new_paper_evidence.py。来源版本与整文件 SHA 留档，详细范围及过程修正在 maintence.md。
- 验证：14 原 PDF SHA、26 个文本定位点、5 新 JSON 解析、两报告 39 个链接本地目标、22 HTTP 成功、新脚本完整执行/AST/Ruff/格式检查通过。原文数字为作者报告，不是本轮独立成绩复现。HexaShell 未确认 arXiv/公开代码完整发布。
- 判断更新：RA-RT 等直接占据宽泛学习调度、小模型后训练、经验监督及保留已有成功主题；原来的宽泛主张收窄为待验证的动作条件介入净收益，不保证原创或录用。提出先做匹配状态、物理时间、同恢复库的最小对照，尚未执行。
- 未做事项：无外部代码执行、模型/训练/仿真/远程/GPU/实机操作，无新 agent，无全领域穷尽检索；global.md 保持经验证经验边界。

## 2026-12-05：本地执行 RUA 与 A/B 首轮计划（完成文档，未执行实验）

- 用户最新确认无可用实机且 GPU 有限，覆盖此前资源假设；原投稿报告追加更正链接与提示，旧历史保留。
- 交付：docs/research/icml2027/local-rua-ab-plan.zh-CN.md、A/B 启动任务、local-rua-contract-example.v0.json，及 local-rua-plan-validation-20261205.json；具体职责/范围/阶段验收在总计划，简记详见 maintence.md。
- 核心：离线技能候选与在线本地闭环分线，主会话冻结接口/独立评测；先冻结模型比较普通技能复用与条件监测/恢复，区分远程规划、严格零云和 VLA 部署位置，按实测申请资源。
- 验证：四文档 30 链接本地目标、JSON 结构、显式未准入、五工件 SHA 留档；资源段人工重读。脚本初次中文字符串断言失败已修正检查方法，未影响文档内容。
- 未做：无新代理、对 A/B 消息、训练、仿真、模型服务、远程或实机操作；新实现路径仅规划，旧源码/权重/状态/global.md 不变。

## 2026-12-05：新增80文件批次、重点20篇调研（完成）

- 目的：阅读用户新增论文并更新本地RUA研究判断。根目录“论文”不存在，实际材料在harnessvla paper/_new_2026-12-05/。80 PDF有5份与前轮内容重复；重点20篇核读方法/实验，未声称全部逐页精读。
- 交付与证据：docs/research/icml2027/batch3-research-revision.zh-CN.md、batch3-inventory、focused20-extracts/public/evidence、batch3-validation；投稿报告、A/B总计划及任务文件追加相关更新，保留历史正文。
- 结论修订：离线冻结技能、阶段契约、局部修复及反事实恢复均出现直接前作；下一候选收窄为冻结技能下的适用性证据与验证成本研究，尚未证明新颖或有效。具体比较范围、口径和三天待执行判别设计见报告。
- 验证：80源SHA、20公共版本页面、40原文定位、五文档46链接本地目标通过；初次路径失败与探针匹配修正见maintence。无实验成绩复现，无外部代码/模型/仿真/远程/实机或新agent，没有派发A/B。global保持。

- 2026-12-09 4B 视觉验收子任务：在 204/PCI 89:00.0 单卡建立隔离后端与 Windows 18831 隧道，旧远程后端不支持 --run-dir 的报错已保留。历史单回合的四张主相机图裁去字幕后查询，冻结两负两正，4B 全部返回 FAIL，命中 2/4，两个真完成误拒。总 468 token，客户端等待 38.107 秒，服务推理 17.182 秒，均无机器人操作。产物 [summary](runs/A_stagevision_20261209/summary.json)、原始请求结果 [cases](runs/A_stagevision_20261209/cases.jsonl)，复跑脚本 deployment/coder4b/stagevision_smoke.py。结果仅覆盖这一回合的单视角取样。独立 tmux 和隧道已交主会话用于双视角在线实验，服务有 20 分钟限时。

- 2026-12-09 双视角4B/GPT验收零动作配对：固定同一历史真值回合4张状态，每例主/腕双视角、相同prompt、先4B后GPT。4B正确4/4、916 total token、模型等待34.445s；gpt-5.6-sol正确3/4、15268 total token（其中13312缓存输入；API口径非缓存1940）、等待21.973s。GPT错例为已放入的soup仍判fail。仅单回合四状态的冒烟，不是独立benchmark。报告 [配对分析](docs/research/A/local_rua/stagevision-paired-20261209.zh-CN.md)，逐例审计 [paired_cases.jsonl](runs/A_stagevision_paired_20261209_v1/paired_cases.jsonl)，汇总 [summary.json](runs/A_stagevision_paired_20261209_v1/summary.json)，4B运行报告 [health_4b.json](runs/A_stagevision_paired_20261209_v1/health_4b.json)，入口 deployment/coder4b/stagevision_paired.py。

- 2026-12-09 在本机训练部位定位模型，16轮耗时57.09秒。使用PartGLEE的预测物体框裁剪，固定83图命中77/105，关联所属物体76/105，明确负例误报1/30。两个模型的输出直接合并命中89/105，有116次重复，未达到90%。[训练数据及配置](runs/B_part_crop_refiner_20261209_v1/experiment.json)
