import ast
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_repro_20261211_final_v2"


def read(path):
    return json.loads(path.read_text("utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=False)
    scenes = ROOT / "runs/A_repro_20261211_scenes_v1"
    visual = ROOT / "runs/A_repro_20261211_visual_baseline_v2"
    scene_review, visual_review = read(scenes / "review.json"), read(visual / "review.json")
    plan = read(visual / "plan.json")
    checks = read(visual / "scored_checks.json")
    montage = Image.new("RGB", (768, len(plan["calls"]) * 282), "#142030")
    draw = ImageDraw.Draw(montage)
    for row_index, call in enumerate(plan["calls"]):
        for column, row in enumerate(call["inputs"]):
            path = ROOT / "runs/A_visual_acceptance_20261211_composite_v1" / call["case"]
            with Image.open(path / row["image"]) as image:
                montage.paste(
                    image.convert("RGB").resize((256, 256)), (column * 256, row_index * 282)
                )
        selected = [c for c in checks if c["call_id"] == call["call_id"]]
        label = (
            call["call_id"]
            + " | "
            + ", ".join(
                f"{c['prediction']['id']}:{c['full_status']} / "
                f"diagnostic:{c['composite_diagnostic_truth']}"
                for c in selected
            )
        )
        draw.text((5, row_index * 282 + 260), label, fill="white")
    montage.save(OUT / "baseline_overview.jpg", quality=94)
    rows = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in values) + "</tr>"
        for values in (
            (
                c["call_id"],
                c["prediction"]["id"],
                c["prediction"]["identity"],
                c["prediction"]["relation"],
                c["prediction"]["released"],
                c["prediction"]["stationary"],
                c["full_status"],
                c["composite_diagnostic_truth"],
            )
            for c in checks
        )
    )
    (OUT / "index.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>RUA 实际先导</title>'
        "<body><h1>场景与精简强视觉验收先导</h1><p>开发诊断；无新策略回合、训练或原方法成功率复现。</p>"
        '<p><a href="../A_repro_20261211_scenes_v1/review.json">七任务场景实测</a> · '
        '<a href="../A_repro_20261211_visual_baseline_v2/review.json">强视觉评分与成本</a></p>'
        '<img width="1024" alt="七任务各三个初态及初态零重复" '
        'src="../A_repro_20261211_scenes_v1/overview.jpg">'
        "<p>三列为过去三个时点。diagnostic 为评分侧复合诊断，非专家支撑真值。</p>"
        '<img width="768" alt="八个实际请求的全部输入与结果" src="baseline_overview.jpg">'
        '<table border="1"><tr><th>请求</th><th>目标</th><th>身份</th><th>关系</th>'
        "<th>释放</th><th>静止</th><th>合取输出</th><th>复合诊断</th></tr>"
        + rows
        + "</table></body></html>",
        encoding="utf-8",
    )
    files = sorted(Path(__file__).parent.glob("*.py"))
    snapshots = OUT / "source_final"
    snapshots.mkdir()
    for path in files:
        ast.parse(path.read_text("utf-8"))
        (snapshots / path.name).write_bytes(path.read_bytes())
    lint = {}
    for action in [["check"], ["format", "--check"]]:
        result = subprocess.run(
            [sys.executable, "-m", "ruff", *action, *map(str, files)],
            capture_output=True,
            text=True,
            check=False,
        )
        lint[" ".join(action)] = dict(
            returncode=result.returncode, output=result.stdout + result.stderr
        )
    report = ROOT / "docs/research/A/local_rua/reproduction-pilot-20261211.zh-CN.md"
    missing_links = []
    for link in re.findall(r"\]\(([^)]+)\)", report.read_text("utf-8")):
        if not re.match(r"https?://|#", link) and not (report.parent / link).exists():
            missing_links.append(link)
    sources = read(scenes / "plan.json")["source_hashes"]
    verified = dict(
        valid_scene_frames=scene_review["valid_frames"] == 28,
        seven_exact_repeat_states=scene_review["tasks_with_exact_repeat_flat_state"] == 7,
        source_inputs_unchanged=all(sha(ROOT / k) == v for k, v in sources.items()),
        all_api_responses_accounted=visual_review["actual_api_responses_including_recovered"] == 8,
        ten_target_checks_retained=len(checks) == 10,
        pilot_response_hashes_unchanged=all(
            sha(Path(k)) == v for k, v in visual_review["response_request_hashes"].items()
        ),
        all_source_syntax_valid=True,
        ruff=all(v["returncode"] == 0 for v in lint.values()),
        report_links=not missing_links,
    )
    save(
        OUT / "verification.json",
        dict(
            checks=verified,
            passed=all(verified.values()),
            lint=lint,
            missing_links=missing_links,
            source_sha256={path.name: sha(path) for path in files},
            scene_review_sha256=sha(scenes / "review.json"),
            visual_review_sha256=sha(visual / "review.json"),
        ),
    )
    print(json.dumps(verified), flush=True)
    if not all(verified.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
