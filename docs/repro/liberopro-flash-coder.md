# LIBERO-Pro Flash＋4B 复现说明

这份说明对应 seed 0 的 LIBERO-Pro swap 对照。纯 Flash 使用 `72a1675`，历史结果为 29/40。Flash＋原版 PyRUA 4B 使用 `0ece1bd`，历史结果为 34/40。两组用相同的 object、spatial、goal、10 四套任务，每套任务 0–9。

## 环境与服务

从 [上游 RPent](https://github.com/RLinf/RPent) 准备一个干净的独立 checkout，将 `RPENT_ROOT` 设为其绝对路径。在本仓库根目录执行下面的命令，应用实验使用的分割边界和掩码改动。

```bash
repo=$(pwd -P)
git -C "$RPENT_ROOT" switch --detach 886b3b274d3dd30bbc15615ea512d65ae90bc8b3 &&
  git -C "$RPENT_ROOT" apply --index "$repo/scripts/repro/liberopro_flash_coder/rpent-masked-evidence.patch" &&
  git -C "$RPENT_ROOT" write-tree
```

最后一条命令应输出 `3f50e2cdff417b9db58a819ff63603cc093d430a`，即历史实验使用的 RPent `1637c8d1f2767ae239a15e48c4207717a07af06c` 的文件树。应用后可以直接使用这个 checkout。

1. 按 [通用安装说明](../setup.md#the-rpent-stacks) 搭建 Linux/GPU 上的 Python 3.11 LIBERO-Pro 环境，在补丁应用后的 RPent checkout 中安装 `libero-pro` extra，并准备资产。
2. 安装 Codex CLI `0.155.1`，设置 `PYRUALEAN_CODEX_BIN` 为真实二进制路径。将 qwen3.8-flash 的兼容 API 地址设为 `FLASH_BASE_URL`，将自己的凭据导出为 `PYRUALEAN_FLASH_KEY`。
3. 准备 Pi0.5 `RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT` 和 SAM3 `facebook/sam3`。将 RPent 的 Pi0.5 和 SAM3 服务地址（`host:port`）分别设为 `VLA_ENDPOINT`、`SAM3_ENDPOINT`。4B 协作组另需原版 `DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B`，将兼容服务地址设为 `CODER_BASE_URL`（如 `http://127.0.0.1:18829/v1`）。历史运行使用 SGLang，4B 上下文为 65,536 token。

## 固定仿真初态

在本仓库根目录、激活上述 Python 环境后操作。补丁给 LIBERO-Pro 的场景采样补上 NumPy 随机种子。以下命令复制可导入的 `liberopro` 包到单次运行的独立目录，再给副本打补丁。

```bash
repo=$(pwd -P)
: "${STORAGE_ROOT:?set STORAGE_ROOT to an absolute experiment storage path}"
run_id=R-YYYYMMDD-smoke-ab12  # 改成新的 smoke ID
art="$STORAGE_ROOT/robot_harness/artifacts/$run_id"
logs="$STORAGE_ROOT/robot_harness/logs/$run_id"
mkdir -p "$(dirname "$art")" "$(dirname "$logs")"
mkdir "$art" "$logs" || exit 1
overlay="$art/liberopro-overlay"
mkdir "$overlay"
libero_package=$(python -c 'import importlib.util; print(next(iter(importlib.util.find_spec("liberopro").submodule_search_locations)))')
cp -a "$libero_package" "$overlay/liberopro"
patch_root="$overlay"
if [ -f "$overlay/liberopro/liberopro/envs/env_wrapper.py" ]; then
  patch_root="$overlay/liberopro"
fi
patch --batch --forward -p1 -d "$patch_root" \
  < "$repo/scripts/repro/liberopro_flash_coder/liberopro-seed.patch" || exit 1
export PYTHONPATH="$overlay:$repo/src:$RPENT_ROOT"
export LIBERO_TYPE=pro ROBOT_PLATFORM=LIBERO MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export XLA_PYTHON_CLIENT_PREALLOCATE=false
```

## 先跑一题

以下启动 `0ece1bd` 的 4B 协作组。顶部 Flash 用 high reasoning、100 万上下文、94.5 万压缩阈值，以及 40 次机器人 Python 调用、7200 秒的预算。每次 4B 委派最多 6 个 Python 单元和 600 秒。

```bash
case_dir="$logs/libero_object_swap_t0_s0"
codex_home="$case_dir/codex_home"
mkdir -p "$codex_home" "$case_dir/libero_config"
export LIBERO_CONFIG_PATH="$case_dir/libero_config"
export PYRUALEAN_CODEX_RETRIES=2
unset CODEX_AUTO_COMPACT_TOKEN_LIMIT
python - "$repo" "$art" "$codex_home" <<'PY'
import json
import sys
from pathlib import Path

repo, art, codex_home = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / "scripts"))
from run_flash_liberopro import write_codex_catalog

catalog = art / "codex-flash-catalog.json"
write_codex_catalog(catalog)
(codex_home / "config.toml").write_text(
    'approval_policy = "never"\n'
    'model_context_window = 1000000\n'
    'model_auto_compact_token_limit = 945000\n'
    f'model_catalog_json = {json.dumps(str(catalog))}\n\n'
    '[features]\nmemories = false\nmulti_agent = false\nmulti_agent_v2 = false\n',
    encoding="utf-8",
)
PY

python -m pyrualean play --arm cells --suite libero_object_swap --task 0 --seed 0 \
  --out "$case_dir" --cuda-device "${SIM_GPU:-0}" --rpent-root "$RPENT_ROOT" \
  --codex-bin "$PYRUALEAN_CODEX_BIN" --codex-home "$codex_home" \
  --model qwen3.8-flash --reasoning high --max-turns 40 --budget-s 7200 \
  --base-url "$FLASH_BASE_URL" --api-key-env PYRUALEAN_FLASH_KEY \
  --vla-endpoint "$VLA_ENDPOINT" --sam3-endpoint "$SAM3_ENDPOINT" \
  --guides --images on-demand --feedback pure \
  --coder-base-url "$CODER_BASE_URL" --coder-max-cells 6 --coder-budget-s 600 \
  --coder-scoped --coder-no-thinking --coder-appearance-evidence --coder-route-observations
python -m pyrualean summarize "$case_dir"
```

查看 `result.json` 里的 `environment_success` 和 `generation`。检查完 smoke 结果后清理该 R 的日志和产物。40 题评测使用四套 swap 任务的 ID 0–9，每题单独的配置和结果目录，并在该 R 的 `manifest.md` 记录代码版本、模型、配置、路径和状态。跑纯 Flash 对照时，从 `72a1675` checkout 加载 PyRUA-Lean，使用同一 RPent 和初态补丁，省略全部 `--coder-*` 参数。Flash token 统计 `generation` 的顶层输入和输出，包含缓存输入，4B 用量另计。

历史批跑和续跑记录在 iSee 的 `R-20261109-a73c` 和 `R-20261109-63e7`。最终 `summary.json` 列出正式结果，`initial-state-audit.json` 记录初始场景配对检查。
