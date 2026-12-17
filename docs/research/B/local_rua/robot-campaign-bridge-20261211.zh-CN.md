# 原版机器人运行入口与 LOGIV 匹配桥接

2026-12-11，执行 B；RC-20261211 / A023—A025。目标是先取得原方法的实际机器人仿真回合，再在相同任务与预算上比较本项目。这里交付运行准备和 CPU 验证，**尚无新机器人成功率，也无本项目优于前作的结论**。

Compile Once 是把生成的技能代码冻结后复用的前作；本包的 F 是其已发布技能。LOGIV 是检查任务依赖、发现失效后局部修复的前作；本包的 L 是把作者发布的重建核心接到 F 同一底层接口的匹配适配，不是原论文完整实验复现。A 负责实际 Linux 环境、下载与机器人运行；B 没有启动模型、训练、仿真、远程连接或 GPU 作业。

## 交付与验证

- [运行代码](../../../../deployment/reproduction_b/robot_campaign/compile_once_entry.py)：普通账户 prepare / materialize / episode。
- [LOGIV 桥接](../../../../deployment/reproduction_b/robot_campaign/logiv_bridge.py)、[实际入口](../../../../deployment/reproduction_b/robot_campaign/logiv_entry.py)、[独立账本准备](../../../../deployment/reproduction_b/robot_campaign/stage_logiv.py)。
- [CPU 验证入口](../../../../deployment/reproduction_b/robot_campaign/verify_logiv_bridge.py)、[最终结果](../../../../runs/B_robot_campaign_20261211_v1/logiv_contract_delivery/verification.json)。
- [资产来源检查](../../../../runs/B_robot_campaign_20261211_v1/assets_inspection/assets_review.json)、[ZIP 元数据原结果](../../../../runs/B_robot_campaign_20261211_v1/assets_zip_metadata/review.json)。

普通账户 F 准备实际执行成功：官方 runtime 48 个文件逐项 MANIFEST 校验、冻结技能文件核验、作者发布的 RoboTwin 归档整文件 SHA 核验、安全解包、原 task_card extract / finalize 均完成。`prepared_worker` 保留首轮，`prepared_logiv` 是单独生成并标为 L 的 CPU 准备实例。路径在 Windows 生成；目标 Linux 应重新 prepare，不能直接把 Windows 绝对路径 JSON 当 Linux 配置。

LOGIV 的最终 29 项 CPU 检查包括：官方图构造、核验、修复器在正常三动作下完成；锅移位后插入 grasp-pot / align-pot、保留罐抓持与后续放置；未知证据重复四次观察后停止；公开 API 端到端接通；动作返回 ok 但证据不成立时不能成功；左右臂配置；缺扶锅执行器明确报错；错观察编号拒收；成功/失败调用都保留等待、失败 usage 为 null。规划和物理世界使用显式 fixture，分别替代 Fast Downward、VAL 和仿真，不计机器人复现成功率。运行平台为 Windows / Python 3.11.10。

## 原版 F 的执行方式

在 Linux 普通账户独立目录中，以下变量只是占位路径，须替换为 A 实际环境；不要修改共享环境。CLIP 是固定图像特征模型，供原版角色分配使用。

```bash
PY=/personal/env/bin/python
B=/personal/bridge
SRC=/personal/B_CompileOnce
ARCHIVE=/personal/robotwin-official-6dde571.tar.gz
ASSETS=/personal/assets
CLIP=/personal/ViT-B-32.pt
GPU=GPU-assigned-uuid
F=/personal/new_F

"$PY" "$B/compile_once_entry.py" prepare --source "$SRC" --tarball "$ARCHIVE" --work-root "$F" --assets "$ASSETS"
"$PY" "$B/compile_once_entry.py" worker --work-root "$F" --clip-path "$CLIP" --device-uuid "$GPU" --operation materialize --seed 100001
"$PY" "$B/compile_once_entry.py" worker --work-root "$F" --clip-path "$CLIP" --device-uuid "$GPU" --operation episode --seed 100001
```

先运行原版 F，不依赖 LOGIV 或大模型。默认 seed100001 在 measurement 范围并排除了该技能 manifest 中的 dev/val/exam/caller seeds；这是公开的先导种子，不能在看过结果后改称未见测试集。保留 clutter、90 次 primitive、90 秒仿真、240 秒墙钟和 2 秒 settle。`materialize.py` / `episode.py` 均为原字节；不调用作者隔离、root SSH coordinator、broker 或训练流程。运行前再核 runtime 和候选文件摘要；显式设备 UUID，记录 envfp。

唯一原版执行重定位是模块导入前把 common.CLIP_PATH 从作者的 /root 缓存改为用户传入路径，并核相同 CLIP 整文件 SHA；单 slot、个人 RSI_REMOTE_ROOT。不改判分、技能和 runtime 文件。A024 已接收此路径；原机器 RTX5090、原二进制数值与当前 GPU/重编环境不同，仍需在报告列偏差。作者给出的单 slot 约 6GB 是参考注释，不是本机实测峰值。

## LOGIV 匹配适配的执行方式

另外新建目录 L，使用与 F 相同 source、归档、资产、seed、设备和预算，不向原 F 的结果目录写入。Fast Downward 是把符号问题变为动作计划的规划器，VAL 是验证计划条件与效果的工具；二者必须实际安装，不能用 CPU fixture 冒充。

```bash
L=/personal/new_L
LOGIV=/personal/B_LOGIV
DOWNWARD=/personal/downward/fast-downward.py
VAL=/personal/VAL/Validate

"$PY" "$B/compile_once_entry.py" prepare --source "$SRC" --tarball "$ARCHIVE" --work-root "$L" --assets "$ASSETS"
"$PY" "$B/stage_logiv.py" --work-root "$L" --logiv-source "$LOGIV"
"$PY" "$B/compile_once_entry.py" worker --work-root "$L" --clip-path "$CLIP" --device-uuid "$GPU" --operation materialize --seed 100001
"$PY" "$B/logiv_entry.py" --work-root "$L" --clip-path "$CLIP" --device-uuid "$GPU" --seed 100001 --logiv-source "$LOGIV" --downward "$DOWNWARD" --val "$VAL" --model gpt-4o
```

凭据只从环境变量 OPENAI_API_KEY 读取，服务地址可从 OPENAI_BASE_URL 读取；不写进日志。stage 要求新目录且无历史结果，给 candidate L、不同 campaign_id 和 matched_adaptation scope，保存适配器及官方 LOGIV 全部来源摘要。入口重新核这些摘要，拒绝把适配 L 混记为原版 F。阶段图轮数上限 12，额外观察最多 3；同一原 primitive/sim/wall 限制继续生效。模型等待仍消耗原墙钟预算，属于明确偏差，不声明预算完全等价于论文。

官方 LOGIV commit 为 0ea7a7ff765016a33409c54572d733bed4503d4d；官方 Compile Once commit 为 3483ea128ba432730f135aac326da1b768b671e4。LOGIV 声明 Python>=3.11，而原 F 环境为3.10。本机仅完成 17 个官方 Python 源码的 3.10 语法解析，**没有实际验证 Python3.10 运行兼容性**；A 可先在隔离环境作 CPU import/task_bundle 探针。不要因此静默覆盖共享环境或把元数据要求改成3.10。

观察入口只调用公开 API.observe / ee_pose / gripper_state，模型输入包含同一次保存的头相机 RGB、相机标定、检测器的合法深度定位与机器人自身状态。PNG 必须匹配本次观察编号，不复用旧图片；不读 actor pose、layout 或 check_success。反馈为空；动作返回值仅记录，不能直接写为符号真值。锅参考 XY=[0,0] 来自发布技能的固定任务配置，明确标来源。初帧检测可靠时才绑定持罐手，初态静态关系与模型物体描述同步更新，避免作者示例左臂假设与右侧初态冲突。

LOGIV grasp / place / retreat 调用相同冻结技能；lift 增加显式上抬，之后原 place 仍会再上抬，动作开销差异保留。F 没有扶锅技能；真实桥接遇到 grasp-pot / align-pot 会明确 unsupported_action 失败，不把 fixture 修复成功当物理恢复。只有所有比较组共用新增并验证的扶锅执行器后，才适合声称对这类扰动做了完整恢复比较。作者原论文 VLA/WAM 执行器与本包冻结 primitive 不同；完整20任务的原始配置/任务权重未发布在此仓库。

`evidence/<episode>/logiv_adapter/model_calls/` 保存每次请求、原响应、原 usage 和等待回执；API 失败的 usage 为 null，不当零。API.observe 等 primitive 仍在原 calls.jsonl；原 episode 的 decision token 字段不覆盖这个新入口，不能据其 null 声称免费。累计成本须另合并 model_calls，缓存/推理 token 不重复相加，未知费用保留。最终官方成功仍由未改 episode 的 settle 后 check_success 独立判断；LOGIV 自报 GOAL_VERIFIED 不能替代它。

## 资产与录像

cuRobo 的上游精确 commit 已实际 GitHub API 解析为 d64c4b005459db10c5dd867d8b30a87d5bda9bdb，tree fa311cf154de8c8ed148aeefd064119532324d5a。源码归档地址为 https://codeload.github.com/NVlabs/curobo/tar.gz/d64c4b005459db10c5dd867d8b30a87d5bda9bdb 。本包没有下载/编译该归档，不把 API 解析当二进制摘要复现。

固定 HF revision 3dc3b798668feb99ac61cc9086d84cbcc3d79186 的 objects.zip，B 实际通过 11 个 Range 读取 10070 条中央目录和 objaverse/list.json、same.json，保留原字节与 SHA，两个元数据 CRC 通过。只有约 1.264MB 的读取，没有整包 SHA 验证。清单确认 objaverse 26 类和数字前缀120目录；后者是上界，尚未逐个读 stable 标志，不能报最小精确杂物集。

官方杂物读取逻辑会合并 objaverse 全列表及所有数字前缀目录中 stable=true 且有 center/extents 的模型，再按 same.json 排除任务实体同类，排序后均匀抽类别、再抽模型；目标10件、最多50次失败。删除目录/模型会改变候选集与 RNG 路径；只装罐锅或几件抽中过的杂物不合规。需要 objaverse/list.json 所有引用资源、same.json、所有候选模型的网格/贴图/碰撞依赖；本任务另需全部7种锅和5种罐及 aloha-agilex。建议 A 按已启动的完整 objects.zip 下载，不为未经验证的精简打断主线。

原 F 使用 move_pose/gripper，而原官方连续视频逻辑在 take_action；仅设 eval_video_path 不会录全动作。API.observe 保存的图片可离线拼离散预览，必须明确不是连续视频。更稳妥的动作录像是正式计分后另做同 seed / 布局 / 动作重放，在 scene.step 的外层按仿真时间采样渲染，不增加物理步，不读 actor；记录动作摘要和摄像开销并标重放视频。渲染会消耗墙钟，不能拿触发了预算变化的录像回合替换原成绩。

## 复跑、失败与限制

在项目目录、新输出路径运行 CPU 验证：

```powershell
.\.venv\Scripts\python.exe deployment/reproduction_b/robot_campaign/verify_logiv_bridge.py --source external/repro_sources/B_LOGIV --out runs/B_robot_campaign_recheck_contract
```

v1 检查器误把官方 Python 文件数写成22（实际17），其余19行为检查通过；v2纠正计数后20项通过，v3扩展入口/成本/帧测试29项通过，最终交付又按最终源码29项通过。历史结果保留。首次 Ruff 长行、导入排序及测试闭包未显式绑定循环变量的问题已修正，七份源码最终 Ruff/format 通过。只读探查曾误猜 executor.py/engine.py/simulator.py 路径，随后 rg 定位；一次 PowerShell rg 通配路径失败也保留，不当机器人失败。

独立 Linux 的实际导入、CLIP/CUDA/SAPIEN/cuRobo 渲染、Fast Downward/VAL 实际工具调用、大模型返回和真实机器人动作均未在 B 本机执行。B 的合同测试不能给原方法成功率，也不能证明本项目提升；这些是 A 的下一阶段实测。A/B 自检与独立审计仍应分列，未验证与 unknown 必须留在分母。
