import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path

IDENTITY = ("suite", "task", "seed", "mode")
HASHES = ("initial_state_sha256", "initial_pixel_sha256")
METRICS = ("total_tokens", "model_wait_s")
COMPLETED = {"plan_finished", "agent_declared_complete", "execution_finished"}


def number(value):
    if type(value) in (float, int) and math.isfinite(value) and value >= 0:
        return value
    return None


def read_episode(root, entry):
    path = root / entry["directory"] / "result.json"
    launch = entry["launch_status"]
    row = {
        **entry,
        "result_path": str(path),
        "status": launch,
        "success": None,
        "pipeline_completed": None,
        **dict.fromkeys((*HASHES, *METRICS, "steps", "operation_s", "episode_s")),
    }
    if launch in {"scheduled", "launch_error", "running"}:
        return row
    row["success"] = False
    row["pipeline_completed"] = False
    try:
        result = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        row.update(status="result_unavailable", error=str(exc))
        return row
    if not isinstance(result, dict) or any(entry[k] != result.get(k) for k in IDENTITY):
        row["status"] = "result_identity_mismatch"
        return row
    status = result.get("status")
    row.update(status=status, environment_success=result.get("environment_success"))
    row["success"] = row["environment_success"] is True
    row["pipeline_completed"] = isinstance(status, str) and status in COMPLETED
    for key in HASHES:
        raw = result.get(key)
        if isinstance(raw, str) and re.fullmatch("[0-9a-fA-F]{64}", raw):
            row[key] = raw.lower()
    accounting = result.get("accounting")
    if not isinstance(accounting, dict):
        accounting = {}
    tokens = accounting.get("tokens")
    row["total_tokens"] = number(tokens.get("total_tokens")) if isinstance(tokens, dict) else None
    row["model_wait_s"] = number(accounting.get("model_wait_s"))
    for key in ("steps", "operation_s", "episode_s"):
        row[key] = number(result.get(key))
    if result.get("error"):
        row["error"] = result["error"]
    return row


def paired_metrics(pairs, modes):
    a, b = modes
    n = len(pairs)
    diff = sum(int(pair[a]["success"]) - int(pair[b]["success"]) for pair in pairs)
    output = {"pairs": n, "success_rate_difference": diff / n if n else None}
    for key in METRICS:
        complete = [p for p in pairs if all(p[m][key] is not None for m in modes)]
        totals = {m: sum(p[m][key] for p in complete) if complete else None for m in modes}
        output[key] = dict(
            complete_pairs=len(complete),
            missing_pairs=n - len(complete),
            totals=totals,
            ratio=totals[a] / totals[b] if totals[b] else None,
            mean_paired_difference=(totals[a] - totals[b]) / len(complete) if complete else None,
        )
    return output


def summarize(root, manifest):
    modes = manifest["modes"]
    if len(modes) != 2 or len(set(modes)) != 2:
        raise ValueError("Expected two different modes.")
    rows = [read_episode(root, e) for e in manifest["episodes"]]
    grouped = defaultdict(dict)
    counts = {}
    for mode in modes:
        arm = [r for r in rows if r["mode"] == mode]
        launched = [r for r in arm if r["launch_status"] not in {"scheduled", "launch_error"}]
        complete = [r for r in launched if r["success"] is not None]
        successes = sum(r["success"] for r in complete)
        native_observed = [r for r in complete if type(r.get("environment_success")) is bool]
        native_true = sum(r["environment_success"] for r in native_observed)
        pipeline_completed = sum(r["pipeline_completed"] for r in complete)
        counts[mode] = dict(
            scheduled=len(arm),
            unlaunched=len(arm) - len(launched),
            launched=len(launched),
            pending=len(launched) - len(complete),
            scored=len(complete),
            successes=successes,
            native_observed=len(native_observed),
            native_true=native_true,
            pipeline_completed=pipeline_completed,
            pipeline_blocked=len(complete) - pipeline_completed,
            success_rate=successes / len(complete) if complete else None,
        )
    for row in rows:
        key = tuple(row[k] for k in IDENTITY[:3])
        if row["mode"] not in modes or row["mode"] in grouped[key]:
            raise ValueError(f"Unexpected or duplicate mode for {key}")
        grouped[key][row["mode"]] = row
    paired, diagnostics = [], []
    for (suite, task, seed), pair in grouped.items():
        reason = "matched"
        if any(m not in pair or pair[m]["success"] is None for m in modes):
            reason = "incomplete_pair"
        elif any(not pair[m][k] for m in modes for k in HASHES):
            reason = "missing_initial_hash"
        elif any(pair[modes[0]][k] != pair[modes[1]][k] for k in HASHES):
            reason = "initial_hash_mismatch"
        else:
            paired.append(pair)
        diagnostics.append(dict(suite=suite, task=task, seed=seed, status=reason))
    return dict(
        benchmark_family=manifest["benchmark_family"],
        modes=modes,
        counts=counts,
        paired=paired_metrics(paired, modes),
        both_successful=paired_metrics(
            [p for p in paired if all(r["success"] for r in p.values())], modes
        ),
        cases=diagnostics,
        episodes=rows,
    )


def render(summary):
    def show(value):
        return "—" if value is None else f"{value:.4g}"

    a, b = summary["modes"]
    lines = [
        "# 在线配对试点",
        "",
        "LIBERO-PRO 套件属于同一 benchmark 家族。下列数字为描述性结果。",
        "",
        "| 条件 | 已启动 | 待结束 | 原生成功 / 已计分 | 成功率 | 管线完成 / 阻塞 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for mode, counts in summary["counts"].items():
        lines.append(
            f"| {mode} | {counts['launched']} | {counts['pending']} | "
            f"{counts['successes']} / {counts['scored']} | {show(counts['success_rate'])} | "
            f"{counts['pipeline_completed']} / {counts['pipeline_blocked']} |"
        )
    paired = summary["paired"]
    lines.extend(
        [
            "",
            f"初态与画面 SHA 均匹配的已计分回合对数为 {paired['pairs']}。"
            f"成功率差（{a} − {b}）为 {show(paired['success_rate_difference'])}。",
            "",
            f"| 成本 | 双方有数值的对数 | 总量比 {a} / {b} |",
            "|---|---:|---:|",
        ]
    )
    for key in METRICS:
        measure = paired[key]
        lines.append(f"| {key} | {measure['complete_pairs']} | {show(measure['ratio'])} |")
    lines.extend(
        [
            "",
            "破折号表示数据不足或分母为零。成功率取原生环境终态判定。"
            "已结束且缺少可信终态的回合按失败计。管线验收与原生成功分列。"
            "配对成本按双方均有测量的回合汇总，缺测对数和逐回合状态见 JSON。",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Summarize an online-matrix manifest.")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", type=Path, help="Defaults to the matrix directory")
    args = parser.parse_args()
    root = args.manifest.resolve().parent
    summary = summarize(root, json.loads(args.manifest.read_text(encoding="utf-8-sig")))
    out = args.out or root
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    (out / "report.zh-CN.md").write_text(render(summary), encoding="utf-8")


if __name__ == "__main__":
    main()
