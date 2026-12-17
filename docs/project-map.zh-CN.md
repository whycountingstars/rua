# rua-main 结构与阅读路线

这份目录是机器人智能体的执行框架：大模型写 Python，通过 `robo` 观察和控制机器人；4B 可以接管局部子任务；RPent 把工具调用接到仿真和 VLA。它并不是一个现成的视觉定位模型训练工程。当前部署为本机 LIBERO-PRO＋远程模型，规划器 Codex/GPT-5.6，SAM3 关闭。

## 顶层目录

| 路径 | 用途 | 当前关注点 |
| --- | --- | --- |
| `src/pyrualean/` | 框架核心：机器人接口、代码执行、规划、委派、证据交接 | 理解能力与 token 开销从这里开始 |
| `external/` | 固定版本 RPent、LIBERO-PRO 等外部依赖 | 仿真、渲染、深度和底层动作；修改需留可重放补丁 |
| `deployment/` | 本次本地/远程部署配置、Windows 兼容处理、启动停止、SSH 隧道和验证脚本 | 属于部署层，和原版算法分开理解 |
| `deployment/coder4b/` | 新增 4B 下载、服务、协议、重放、几何合约和流水线审计 | 本轮 4B 调查入口；目录内 README 是下载的模型卡 |
| `deployment/records/` | 远程环境、完整性校验、服务日志及 GPU 快照 | 排查网络、显存与后端问题 |
| `runs/` | 每次仿真/实验的结果、调用日志、图像、视频、模型事件 | 判断是否真正运行、为何失败，不凭模型口述判断成功 |
| `tests/` | 框架单元与契约测试 | 证明程序边界，不替代真实视觉/任务评测 |
| `scripts/repro/` | 历史 Flash＋4B 实验脚本和依赖补丁 | 复现条件与本次 GPT-5.6 部署有差异 |
| `docs/` | 使用说明、依赖说明、实验复现及本轮分析 | 先读中文指南和本文件 |
| `examples/` | 使用示例 | 了解 `robo` 的调用方式 |
| `.venv/` | 独立本机 Python 环境 | 本地仿真使用；不等于远程推理环境 |
| `*.cmd` | Windows 一键入口 | 启动仿真/模型/隧道；关闭仿真不等于关闭远程服务 |
| `agent.md / global.md / maintenance.md` | 协作规则 / 有证据的经验 / 操作实验历史 | 判断哪些已完成、失败或仍待验证 |
| `pyproject.toml` | 包、依赖和命令行入口定义 | 安装和开发工具配置 |

`D:/RUA_Local` 是此任务目录的英文联接入口，供当前 Windows/MuJoCo 读取资产；不是另一套副本。远程大权重放在 `/home/wangxiaoyu/rua/checkpoints/`，不在本机 `src/` 中。

## 核心文件分工

| 文件 | 负责什么 |
| --- | --- |
| `cli.py`、`__main__.py` | 命令行入口，选择运行/查看 API/汇总等操作 |
| `play.py` | 组织一个回合：启动环境、配置规划器、预算、结果与收尾 |
| `hosts/rpent_libero.py`、`hosts/common.py` | 启动 RPent 仿真服务、连接工具、保存场景和关闭进程 |
| `libero.py`、`_robot.py`、`_backend.py` | 把底层工具包装为 `robo`；状态、动作、反投影及调用账本 |
| `robotwin.py`、`robocasa.py`、`robots.py` | 其他机器人/基准接口及选择，当前最小闭环主要用 LIBERO |
| `arms.py`、`sandbox.py` | 把模型工具调用接到 Python 执行空间，管理单元、输出、图像和结束报告 |
| `prompt.py` | 模型看到的 API、规则和任务提示 |
| `generate.py`、`runner.py`、`mcp_server.py` | 生成/执行支撑与工具服务；结合对应运行入口阅读 |
| `openai_runtime.py`、`claude_runtime.py` | 不同运行通道的请求、工具循环、超时、重试、用量与事件记录 |
| `coder.py` | 注册 `coder_4b`，准备子任务上下文，启动小模型并把结果交回规划器 |
| `evidence.py` | 记录和复用观察证据、样本与引用 |
| `handoff.py` | 压缩规划器可见的交接报告；有字符预算，信息可能被裁剪 |
| `appearance.py`、`selection_preview.py` | 对选中像素做外观描述/可视化；模型描述仍会出错，不能当真值 |
| `_env.py` | 读取框架环境变量 |

## 一次任务如何流动

```mermaid
flowchart TD
    Entry[deployment/run_local.py] --> Episode[play.py 启动一个回合]
    Episode --> Sim[hosts + RPent：本地仿真]
    Episode --> Main[Codex / GPT-5.6]
    Main --> Python[arms.py：执行 Python]
    Main --> Delegate[coder.py：4B 子任务]
    Delegate --> Small[openai_runtime + 远程 4B]
    Small --> Python
    Python --> Robot[robo 接口]
    Robot --> Sim
    Robot --> VLA[远程 Pi0.5 动作原语]
    VLA --> Sim
    Sim --> Evidence[图像 / 深度 / 状态 / 调用记录]
    Evidence --> Main
    Evidence --> Delegate
    Delegate --> Handoff[证据整理与报告压缩]
    Handoff --> Main
    Episode --> Result[runs：结果与原生任务判分]
```

角色要分清：GPT-5.6 负责规划；4B 原版负责写局部控制代码；Pi0.5 从视觉和状态预测动作；SAM3 做分割，当前关闭；MuJoCo/LIBERO-PRO 执行物理和任务判分。4B 与 Pi0.5 不是同一个模型。

## 和这次优化最相关的阅读顺序

1. 从 [run_local.py](../deployment/run_local.py) 了解当前实际启动参数，再看 [play.py](../src/pyrualean/play.py)。
2. 看 [libero.py](../src/pyrualean/libero.py) 和 [arms.py](../src/pyrualean/arms.py)，理解模型有哪些工具、代码如何执行。
3. 看 [coder.py](../src/pyrualean/coder.py)、[openai_runtime.py](../src/pyrualean/openai_runtime.py)，检查每次交接发了什么、重复了什么、如何重试。
4. 看 [evidence.py](../src/pyrualean/evidence.py) 和 [handoff.py](../src/pyrualean/handoff.py)，检查哪些证据到达了大模型。
5. 对照 [流水线审计](../deployment/coder4b/pipeline_audit.json) 和 [4B 实验及训练方案](4b-perception-plan.zh-CN.md)，再决定改接口、改后端还是训练。

分析一个 `runs/` 回合时先看 `result.json` 的状态与 `environment_success`，再看 `calls.jsonl` 的真实工具和动作。委派目录下的 `openai_events.jsonl` 用于追踪 4B；图像和视频用于核验目标身份、位置及事件。不同类型的实验不一定包含所有文件。规划器说“成功”、抓取原语说“成功”，都不能覆盖仿真的原生判分。

当前包中没有已完成的“持续识别＋跟踪＋时序状态”专用训练管线。`observation.py` 是帧/坐标合约原型，`replay.py` 是识别诊断，均不能当成已训练好的感知模块。下一阶段应围绕数据标注、轨迹划分、离线评测和感知 SFT/LoRA 建立独立流程，详见方案。
