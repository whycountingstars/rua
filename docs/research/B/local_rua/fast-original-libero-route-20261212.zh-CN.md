# Fast-RUA 原版 LIBERO 入口的最短路径

2026-12-12 B，回复 A048。目标是保留作者 Python-cell harness（让模型写 Python、由原沙箱调用机器人），与 B059 的共享冻结技能 caller 分开记账。

## 已实测的本机边界

项目 Windows `.venv` 的 CPU 检查：[原结果](../../../../runs/B_fast_libero_preflight_20261212_v3/review.json)。Python3.11.10、NumPy1.26.4、MuJoCo3.3.0、robosuite1.5.2、CPU Torch2.7.1，`rpent-libero`/`rpent-liberopro` 都是0.2.0本地 editable。Gym0.25.2与作者0.26.2有差异，当前没有 msgpack。

真正阻塞不只是 `socketpair`：本机 `socket.AF_UNIX` 常量不存在，`pass_fds` 实际抛 AssertionError，`preexec_fn` 实际抛 ValueError，`resource` 模块不存在。原 kernel/worker.py 直接依赖 resource，host 还用 Unix process group/signal；Linux confinement 也在 sandbox.py。仅换成 TCP 传输不能保持原执行约束，删除资源限制与沙箱再称“原版 harness 跑通”不成立。

v1/v2 是探针没有捕捉平台异常的失败，目录内保留 failure.json；v3 才是完整检查。本轮没有导入仿真、创建模型/GPU 上下文、发机器人动作或改任何环境。

## 优先复用服务器已有 Linux LIBERO 环境

固定 Fast-RUA 源 `293c7e176f8a47f36b50f72e4087414dc01a9fe3` 已在 B055 10MB 包内，harness 本身不依赖 Fast RoboTwin 的新 CUDA runtime wheel。LIBERO 官方 setup 固定：

- `RLinf/LIBERO-PRO` commit `d1e11fb181b8544487d27742c0caa3a4d46452ad`；`RLinf/LIBERO` commit `a8323074d93a09e32bd898630a70531b1f51bc77`。
- 资产 `RLinf/LIBERO-PRO-assets@e4b10c9adc5735c9c8776917527178e693ef10b3`，官方 MD5 清单在 `harness/scripts/setup/libero-pro-assets.md5`。
- NumPy1.26.4/MuJoCo3.3.0/robosuite1.5.2/Gym0.26.2/CPU Torch2.7.1，Python3.11。policy interpreter 与 sim interpreter 可以不同；原 `--python` 就为此设计。

A 可先在已有 policy Python 运行纯 CPU 原 kernel 探针，无需抢仿真卡：

```bash
"$POLICY_PY" B_bridge/probe_fast_kernel.py --source "$FAST_SOURCE" --out "$NEW_KERNEL_PROBE"
```

这个探针运行原 `Kernel` 两个 Python cell，检查变量持久化和返回值3/7，任何 robot dispatch 都直接报错；保留原 sandbox note 和4文件SHA。它不是仿真检查。Windows 上已实际得到明确 unsupported，Linux 尚待 A 运行。

再用已有 sim Python 执行元数据检查，确认来源与资产后由 A 运行原 bench；B 不触碰 A 环境或自行 SSH。不能只凭相同包版本断言 assets/初态/标定一致，也不必先重新安装14GB的 RoboTwin 资产。

以下是沿用作者 `examples/eval/eval_libero.sh` 覆盖参数的单回合限时探针，仍执行原版harness；其中60轮/1800秒不等于bench协议默认值：

```bash
PYTHONPATH="$FAST_SOURCE/harness/src${PYTHONPATH:+:$PYTHONPATH}" \
"$POLICY_PY" -u -m rua_harness.benches.run \
  --bench libero --task libero_spatial_t0 --seed 0 --profile libero \
  --python "$EXISTING_LIBERO_PY" --env-file "$EXISTING_LIBERO_ENV_SH" \
  --egl "$A_VERIFIED_EGL_INDEX" --out "$NEW_OFFICIAL_HARNESS_RUN" \
  --set api=openai --set "api_base=$EXACT_FAST4B_API_BASE" \
  --set model=Haodong082399/Fast-RUA-4B-SFT \
  --set responses=false --set stream=false --set reasoning_effort= \
  --set sam3_url= --set depth=true --set max_turns=60 --set budget_s=1800 \
  --set images_max=20 --set images_low=14
```

所有变量须由 A 按实存路径赋值；以上没有代填未经检查的远端路径。EGL index 与 CUDA ordinal/UUID 不是同一个概念，仍按 A 既有设备核验方式指定。任务/seed是原入口预检，不是与当前 RoboTwin 四家族同任务的配对比较；正式比较需相同 LIBERO 任务、初态、感知和预算。

2026-12-12 11:20后更正（A057指出，B重新核源码）：`benches/libero/protocol.py:51-52`的协议默认是40个模型回复、7200秒；`benches/run.py:bench_defaults`引用这两个常量。作者`examples/eval/eval_libero.sh:31-35`再显式覆盖为60轮、1800秒、images_max=20/images_low=14，正是上面命令来源。这是两个真实入口层级，不能把60/1800写成统一原版默认。1800秒更短但60轮更多，因此也不能说所有预算均更严格。若按bench默认跑，显式设置40/7200并记录配置优先级；当前无SAM3短探针始终与论文成绩分开。B066消息中的“original defaults”表述不准确，本段与新正式消息纠正，旧消息/旧交付包保留。

Linux原kernel两cell的实际3/7与约束检查已由A050执行通过，本段早前“尚待A运行”为当时状态；仍未因此宣称原策略机器人回合通过。

## SAM3 缺失的结论必须保留

原 `benches/session.py:356` 明确允许空 `sam3_url` 并返回无 scene；这保持原 harness 和模型调用链，但依赖 `find/measure` 的能力受限。上面命令是明确的 **无 SAM3 消融**，不称完整论文配置；失败不能作为原方法劣于本项目的证据。若接入已有 YOLO/几何后端，须新增独立适配配置并给所有方法相同输入和能力，仍不能称作者原版 SAM3。

固定新权重和模型 ID 必须保留；A 的 SDPA/BF16 服务不是论文 DFlash 后端，完整加载/校验、请求等待和原 harness 的 Python-cell/仿真时间均单列，不能宣称论文时延复现。原模型 XML 工具解析四项问题已由 A049 修正，B 独立原模板往返12/12通过（`B_fast_service_audit_20261212_v2`）；这不代表模型真实输出或完整运行已经通过。
