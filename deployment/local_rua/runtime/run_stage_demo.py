import argparse
import html
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).absolute().parent
ROOT = HERE.parents[2]
CASES = {
    "normal": "无故障注入",
    "miss_stop": "抓空后不恢复",
    "miss_recover": "抓空后局部恢复",
    "displace_prior": "先前成果被干扰后恢复",
}


def summarize(out):
    reports = []
    sections, rows = [], []
    for case, title in CASES.items():
        path = out / case / "report.json"
        if not path.exists():
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        reports.append(report)
        recoveries = html.escape(json.dumps(report.get("recovery_counts", {}), ensure_ascii=False))
        success = "成功" if report.get("native_success") else "未完成"
        rows.append(
            f"<tr><td><a href='#{case}'>{title}</a></td><td>{success}</td>"
            f"<td>{report.get('control_steps', '?')}</td><td>{recoveries}</td>"
            f"<td>{report.get('execution_wall_s', 0):.2f}s</td>"
            f"<td>{report['wall_elapsed_s']:.2f}s</td></tr>"
        )
        events = [
            json.loads(s)
            for s in (out / case / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        keep = {
            "stage_started",
            "stage_completed",
            "recovery_started",
            "recovery_finished",
            "displacement_verified",
            "plan_completed",
            "plan_blocked",
        }
        timeline = "\n".join(
            f"step {e['step']:4d} | {e['event']} | {e.get('stage_id', e.get('subject', ''))}"
            + (f" | {e['reason']}" if e.get("reason") else "")
            for e in events
            if e["event"] in keep
        )
        sections.append(
            f"<h2 id='{case}'>{title}：{success}</h2>"
            f"<video controls preload='metadata' src='{case}/episode.mp4'></video>"
            f"<pre>{html.escape(timeline)}</pre>"
            f"<details><summary>关键画面</summary><img src='{case}/overview.png'></details>"
            f"<p><a href='{case}/report.json'>原始结果</a> · "
            f"<a href='{case}/events.jsonl'>阶段与恢复日志</a> · "
            f"<a href='{case}/actions.jsonl'>逐步动作</a></p>"
        )
    summary = {
        "scope": "One task/seed; manual JSON plan; oracle-guided and oracle-checked diagnostics",
        "reports": reports,
        "online_model_requests": 0,
        "warning": "Not independent benchmark samples or an online 4B/VLA evaluation",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    document = (
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>分阶段执行与局部恢复</title>
<style>body{font:17px/1.65 system-ui;max-width:1100px;margin:32px auto;padding:0 20px}
video,img{max-width:100%;height:auto}table{border-collapse:collapse}
th,td{border:1px solid #bbb;padding:8px}
pre{white-space:pre-wrap;background:#eee;padding:12px}</style>
<h1>分阶段执行 → 检查 → 局部恢复 → 继续</h1>
<p>本机 LIBERO-PRO / libero_10 task7 / seed0：把汤罐和奶酪盒放入篮子。
每阶段一个主体。完成后检查当前阶段及之前成果；只恢复失效主体，unknown 或超预算则停止。</p>
<p><strong>本版是执行架构诊断：</strong>阶段计划来自人工 JSON；位置与结果检查使用仿真真值，
没有调用 4B、大模型或 VLA。不能将其当作视觉识别能力、自然语言自动规划或十倍提速结果。</p>
<p>抓空故障为抓点偏移9厘米。先前成果干扰为仅设置汤罐速度的仿真冲量，
不是自然碰撞统计；后续恢复使用机械臂动作，不回滚位置、物理时钟或整个环境。</p>
<table><tr><th>条件</th><th>官方判定</th><th>动作步数</th><th>局部恢复次数</th>
<th>执行墙钟</th><th>程序墙钟</th></tr>"""
        + "".join(rows)
        + "</table>"
    )
    document += (
        "<p>墙钟包含录像与日志开销；程序墙钟另含初始化等处理。"
        "不同条件可能失败，不能仅按较短耗时判断更好。</p>"
    )
    document += "".join(sections)
    document += (
        "<p>只有一个任务与初态；结果用于工程验证，不报告独立成功率。"
        "<a href='summary.json'>全部结果JSON</a></p></html>"
    )
    (out / "index.html").write_text(document, encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "runs" / ("A_stage_demo_" + datetime.now().strftime("%Y%m%d_%H%M%S")),
    )
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()
    out = args.out.absolute()
    if not args.summarize_only:
        out.mkdir(parents=True, exist_ok=False)
        for case in CASES:
            print(json.dumps({"phase": "start", "case": case}), flush=True)
            started = time.perf_counter()
            with (out / f"{case}.log").open("w", encoding="utf-8") as log:
                result = subprocess.run(
                    [
                        sys.executable,
                        str(HERE / "staged_simulation.py"),
                        "--out",
                        str(out / case),
                        "--scenario",
                        case,
                        "--max-steps",
                        "4500",
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    cwd=str(ROOT),
                    check=False,
                )
            print(
                json.dumps(
                    {
                        "phase": "finished",
                        "case": case,
                        "exit_code": result.returncode,
                        "process_wall_s": time.perf_counter() - started,
                    }
                ),
                flush=True,
            )
            if result.returncode:
                summarize(out)
                raise RuntimeError(f"Scenario process failed: {case}; see its log")
    summary = summarize(out)
    print(
        json.dumps(
            {
                "viewer": str(out / "index.html"),
                "results": [
                    (r["scenario"], r["status"], r.get("native_success"))
                    for r in summary["reports"]
                ],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
