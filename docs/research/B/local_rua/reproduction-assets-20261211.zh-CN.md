# 五方法官方资产与首个复现交付（B，2026-12-11）

已完成首个官方实现的 CPU 账本复现：Compile Once 的原版 `analysis/reproduce.py` 报告零检查失败；另一原版脚本重建的 453 个数值宏、9 张表和 6 份图表数据与官方参考内容一致。**这是公开账本的重算，没有重新运行机器人或获得新的成功率。** B012/B013 已向 A 报告边界，A017/A018 已实际接收并采用。

本轮沿用 [RP 工作包](../../A/local_rua/reproduction-plan-20261211.zh-CN.md)。A 负责本地仿真及匹配适配，B 只在自己的目录做官方来源、网络和 CPU 源码核验。没有安装大环境、下载大模型、访问 SSH、调用推理或使用 GPU。所有在线状态为上海时间 2026-12-11 检查，不承诺未来仍可访问。

## 官方来源与可运行层级

先直接读取五份原 PDF 的超链接、发布说明并核对整文件 SHA，再访问论文指向的仓库及页面。原文链接证据见 [paper_official_links.json](../../../../runs/B_repro_20261211_v1/paper_official_links.json)，机器清单包含依赖、命令、权限和阻塞：[official_assets.json](../../../../runs/B_repro_20261211_v1/official_assets.json)。

| 方法 / 本地论文版本 | 官方来源与实际 commit | 已验证层级 | 完整复现缺口 |
| --- | --- | --- | --- |
| LOGIV / 2610.40016v3 | [作者仓库](https://github.com/Enqiao-Lu/LOGIV)，`0ea7a7ff765016a33409c54572d733bed4503d4d` | 官方仓库文本源码固定，20 个任务标识逐一加载：2 成功、18 缺资源 | 作者 README 明确核心和两个 PDDL/提示示例为重建实现，示例不是原实验配置；缺原任务模型、18 任务资源、专用权重、布局、干扰和预算；树中无 LICENSE，API license 为 null |
| SCAR / 2612.01225v1 | PDF 与当前 arXiv 未找到作者自属项目/仓库；无实际 commit | 论文权限/实验说明与有限检索 | `official_source_not_identified`；不可把参考文献 Awomo、Simate 等项目当 SCAR。许可、权重和运行命令未核实 |
| Compile Once / 2610.25114v1，文内 manuscript v3.6 | PDF 第20页 [Orillusion/embodied-skill-rsi](https://github.com/Orillusion/embodied-skill-rsi)，`3483ea128ba432730f135aac326da1b768b671e4` | 673 个完整源码/数据文件固定并核验 Git blob；原版账本、全部数字生成和冻结技能 staging 均实际运行 | 尚未安装 Linux/RoboTwin/cuRobo 或执行冻结技能；部分作者会话及原始模型 I/O 未发布，不能复算这些会话审计 |
| ForkCast / 2610.18650v1 | PDF 第1页仅声明 “Code will be released”；未提供官方仓库/项目链接 | 论文与当前 arXiv/定向仓库检索 | `not_released_in_supplied_evidence`；未定位作者源码、任务权重、预测器/进展头，不用同名项目替代 |
| Fast-RUA / 2612.06021v1 | PDF 第1页 [roboterax/Fast-RUA](https://github.com/roboterax/Fast-RUA)，`612a74ae6eef5cc9575f426f2f4cc0eaac48fdd8` | 固定15份官方文档/入口源码、模型仓库元数据、依赖与命令 | 未下载/加载模型；Linux/vLLM/SAM3 未搭建，SAM3 为手动访问门控；当前27B-RL标44次更新，不能冒称论文30次更新曲线同快照 |

SCAR/ForkCast 的结论只针对已检查的论文、arXiv 页面和有限检索，不断言互联网上绝对没有代码，也没有请求作者或向他人发消息。LOGIV 官方仓库的重建说明已被 A 采用，因此能用作适配工程参考，不能把两包加载称论文20任务成绩复现。

来源目录为 `external/repro_sources/B_LOGIV`、`B_CompileOnce`、`B_FastRUA`。前后两者只取选定文本/入口文件，明确不是完整仓库克隆；Compile Once 是完整归档快照。共 719 个上游文件均核对固定树的 Git blob SHA-1 和本地 SHA256，清单在 [source_snapshots.json](../../../../runs/B_repro_20261211_v1/source_snapshots.json)。B_SOURCE_RECEIPT 是 B 附加的来源记录，不是上游文件；原文件未改。

## 许可与模型

Compile Once 代码为 Apache-2.0，数据、账本、冻结技能为 CC BY 4.0。第三方 RoboTwin、cuRobo、CLIP 沿各自许可。Fast-RUA 代码及所查五份模型卡为 Apache-2.0；SAM3 为独立许可和 manual gate。LOGIV 未声明许可，SCAR/ForkCast 没有已认证代码许可，均不替作者推定。

Fast-RUA README 直接链接的五模型 HF API 均 public、非 gated；下面仅为发布者元数据中的权重大小与版本，**没有下载二进制来验证 SHA**。各分片的发布者 LFS SHA 已保存于 [weight_inventory.json](../../../../runs/B_repro_20261211_v1/weight_inventory.json)。

| 模型 | 固定 HF revision | safetensors 字节 |
| --- | --- | ---: |
| Fast-RUA-4B-SFT | `80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101` | 10,350,019,328 |
| Fast-RUA-9B-SFT | `fe3303b771c8ffac285607e38e993d57e4840f80` | 18,819,722,392 |
| Fast-RUA-27B-SFT | `00c03a17e15d7fc08feee49199fb936a84b1a177` | 54,713,608,144 |
| Fast-RUA-27B-RL | `5b1079a212feeb20c649c516d46acc64227d5a44` | 55,635,071,320 |
| Fast-RUA-27B-Real | `77f167782d73a411d4f84646ed8eca9b7bcce2b1` | 54,713,608,144 |

4B 是模型产品名，不能将完整权重体积简单按4B参数计算；元数据还包含视觉组件等参数。DFlash2 草稿另约3.85GB，SAM3 safetensors 约3.44GB，后者 API 显示 manual gate；实际入口要求 `sam3.pt`，不能把这些元数据当作已拿到入口所需文件。27B-RL 的55.6GB权重本身约51.8GiB，尚未算 KV cache、运行时、视觉服务，显存峰值未测，不能把权重文件大小当最低显存。

Fast-RUA 当前官方安装文档要求 Linux，CUDA12.8+/13驱动，列举 H100/H200/B200/GB300 等服务设备。当前脚本默认 non-thinking 与 DFlash2；`SPEC_METHOD=none` 可避开草稿，但延迟条件改变。12月9日前的脚本默认有差异，不能用未固定版本混合论文延迟。后续 Qwen4 模型不混入论文27B原版。

## 已执行的官方 CPU 复现

首选 Compile Once，因为官方包同时提供完整账本、冻结技能、分析脚本和固定版本；无需先占 GPU 就能验证一个真实复现层级。最终可重复执行入口为 B 包装器，它只调用三份上游原版脚本并做输入前后摘要、输出比对，不修改原实现：

```powershell
.\.venv\Scripts\python.exe deployment/reproduction_b/run_compile_once_cpu.py --source external/repro_sources/B_CompileOnce --out runs/B_repro_20261211_recheck
```

输出目录必须是新的。最终实际产物为 [official_cpu_final/review.json](../../../../runs/B_repro_20261211_v1/official_cpu_final/review.json)，含完整命令与耗时；stdout/stderr 与453宏、9表、6CSV原样保留。

- `analysis/reproduce.py`：退出0，`0 check(s) failed`；25次正式编译的表逐字段一致，Claude 7/20冻结、覆盖4任务，复用代码148/150、DeepSeek caller147/150等与公开账本一致。
- `analysis/paper/extract_results.py`：退出0，453宏、9表、6CSV均生成；6CSV原字节一致，10个TeX仅 Windows CRLF 与参考LF不同，统一换行后16文件内容全部相同。原字节不等的回执保留，不声称16文件原字节全部一致。
- `ops/stage_frozen_skill.py move_can_pot_d885e5`：原版实际执行，技能清单校验通过，文件仅复制到B运行目录；没有启动 `reuse-start`、SSH或机器人。

另外下载并核实官方 release 的 `robotwin-official-6dde571.tar.gz`，12,946,698字节，SHA256 `e07f85c80d37661a7886d78d1c06d6fbe170e4401804ef7ee7b94634f660401a`，与源码常量及 GitHub release digest 一致，保存未解包，见 [runtime_tarball_receipt.json](../../../../runs/B_repro_20261211_v1/runtime_tarball_receipt.json)。这属于实际二进制摘要核验，区别于上面的模型元数据。

LOGIV 则已实际用官方 `load_task_bundle` 检查全部20标识：`move_can_pot` 有11动态原子、`build_bridge`有16，另18个缺配置资源。见 [logiv_bundle_smoke.json](../../../../runs/B_repro_20261211_v1/logiv_bundle_smoke.json)。未接 Fast Downward/VAL、GPT-4o、策略或仿真，不把资源加载包装成原版整任务实验。

## 下一次新机器人运行的最小方案

推荐首个新运行仍选择 Compile Once 的 `move_can_pot_d885e5`，先只执行代码臂 F，避免额外 caller 服务或重新编译训练。准备配置在 [first_reproduction_plan.json](../../../../runs/B_repro_20261211_v1/first_reproduction_plan.json)。A需依据实时资源选择独立Linux主机和一张兼容渲染/cuRobo的GPU；本轮没有申请或保留设备，也没有运行官方的主机权限/账户变更脚本。

| 条目 | 官方原运行要求 | 与当前本地项目差异 |
| --- | --- | --- |
| 环境 | Linux Python3.10；RoboTwin2 `6dde57155eafa3e4ebf6ad1f93a7cf7d5d41a755`；SAPIEN3.0.0b1、mplib0.2.1 | 当前项目为 Windows LIBERO-PRO/MuJoCo，不能在现有 `.venv` 中混装 |
| 计算 | torch2.8.0+cu128、torchvision0.23.0、cuRobo `d64c4b0`，CUDA12.8工具链；参考RTX5090/驱动595.71.05 | 已有Pi0.5/4B/YOLO环境不是此环境；其他GPU需重建cuRobo并记录新指纹，不保证同seed轨迹相同 |
| 资产与权重 | RoboTwin机器人/物体/纹理资产；CLIP ViT-B/32，官方声明SHA `40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af` | 原归档源码已取回；完整资产和CLIP未下载。磁盘峰值与最低显存未知，不能以12.9MB源码包估计全环境 |
| 运行入口 | setup完成后 `python runtime/driver.py reuse-start --skill-campaign 20261003T121728Z_move_can_pot-clutter_claude_code_d885e5 --name <name> --arms F` | 需要按官方site配置operator/host路径，官方实现涉及SSH；本轮没有调用该入口 |
| 时间与调用 | 90计费primitive、90仿真秒、240墙钟秒（不含caller延迟），判分另等2仿真秒 | 必须连同排除项报告；不能和本项目整任务等待/墙钟直接做差 |
| 权限 | 技能仅相机RGB-D/标定、CLIP角色、机器人状态及受限primitive；开发可读任务源码/示教与反馈，隐藏布局隔离 | 不能把预编译技能、额外官方源码/示教访问权与在线从零决策混成同权限 |

参考GPU规格不是已测最低显存。单回合计划只按官方90/240秒上限估计执行预算，安装/资产/编译可能数小时，当前不提供无依据的安装时长保证。正式运行前先测SAPIEN/cuRobo加载、源/模型/资产摘要、1slot峰值及操作者隔离；无需用户重复授权可逆准备，但应由A协调设备和具体范围。

官方实现复现继续用作者代码/任务/判分。若转用本项目 LIBERO、π0.5、现有感知和新阶段图，则标 `matched_adaptation`，按阶段库、视角、真值/示教、重启、预算、模型差异逐项登记；不得称原版LOGIV/SCAR/ForkCast。A当前机器协议已明确同执行器/阶段图、unknown和失败分母、额外观察及零token比值等必要边界；干扰参数和新留出布局仍未冻结，静态准备状态合理，本轮没有把它改成可运行成绩。

## 验证与失败保留

最终核验包括五PDF整文件SHA、719份固定commit上游文件前后摘要、Compile Once三条官方CPU命令与16输出内容、LOGIV20标识、模型发布元数据和已下载runtime归档、B源码Ruff/格式及本文链接；回执见 [verification.json](../../../../runs/B_repro_20261211_v1/verification.json)。

失败历史保留：初次PDF打印受GBK编码中止，显式UTF8后重取；初次把tree接口返回SHA与commit.tree混淆而断言停止，改用commit明确指向treeSHA；`-I`忽略PYTHONUTF8环境导致上游默认GBK读取失败，显式`-X utf8`后原代码正常；TeX换行原字节差异单列；B脚本首次Ruff导入/闭包变量检查失败后修正。没有将这些工具/平台问题计为机器人失败或论文数值错误，没有覆盖失败输出。

A的模型/仿真进程、旧源码及产物未改。后续按 A018 独立核验其适配视觉先导，属于另一审计交付，不混作本官方复现成绩。
