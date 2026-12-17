import ast
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

import imageio.v2 as imageio
from PIL import Image, ImageDraw
from visual_acceptance_collect import rows, save

ROOT = Path(__file__).absolute().parents[3]
DATA = ROOT / "runs/A_visual_acceptance_20261210_v2"
PREDICTIONS = ROOT / "runs/A_visual_acceptance_20261210_predictions_v1"
OUT = ROOT / "runs/A_visual_acceptance_20261210_review_v1"
SOURCES = sorted(Path(__file__).parent.glob("visual_acceptance_*.py"))


def main():
    verification = dict(checks={}, sources={})
    for name, command in (
        ("ruff", [sys.executable, "-m", "ruff", "check", *map(str, SOURCES)]),
        ("format", [sys.executable, "-m", "ruff", "format", "--check", *map(str, SOURCES)]),
        ("tests", [sys.executable, str(Path(__file__).with_name("visual_acceptance_tests.py"))]),
    ):
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        (OUT / f"{name}_final.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        verification["checks"][name] = result.returncode == 0
        assert result.returncode == 0, name
    snapshots = OUT / "source_final"
    snapshots.mkdir(exist_ok=True)
    for path in SOURCES:
        raw = path.read_bytes()
        ast.parse(raw)
        (snapshots / path.name).write_bytes(raw)
        verification["sources"][path.name] = hashlib.sha256(raw).hexdigest()
    for original, current in (
        (DATA / "collector_source.py", Path(__file__).with_name("visual_acceptance_collect.py")),
        (
            PREDICTIONS / "predictor_source.py",
            Path(__file__).with_name("visual_acceptance_predict.py"),
        ),
    ):
        same = ast.dump(ast.parse(original.read_bytes())) == ast.dump(
            ast.parse(current.read_bytes())
        )
        verification["checks"][f"{original.name}_ast_unchanged"] = same
        assert same
    checks = rows(OUT / "paired_checks.jsonl")
    by_id = {}
    for row in checks:
        by_id.setdefault(row["sample_id"], []).append(row)
    videos = []
    for manifest in sorted(DATA.glob("*/inputs.jsonl")):
        records = rows(manifest)
        path = OUT / f"{manifest.parent.name}_checks_4fps.mp4"
        with imageio.get_writer(path, fps=4, codec="libx264") as writer:
            for row in records:
                image = Image.new("RGB", (640, 688), "#16202a")
                image.paste(Image.open(manifest.parent / row["image"]), (0, 48))
                draw = ImageDraw.Draw(image)
                record = by_id[row["sample_id"]][0]
                a, b = (
                    record["parent_temporal"]["status"],
                    record["parent_and_part_temporal"]["status"],
                )
                draw.text(
                    (8, 5),
                    f"{manifest.parent.name} | step {row['step']} | historical replay",
                    fill="white",
                )
                draw.text(
                    (8, 20),
                    f"Released/still subcheck: {a}; +part: {b} | full goal: UNKNOWN",
                    fill="white",
                )
                draw.text((8, 34), "5-control-step sampling; no model wait shown", fill="white")
                import numpy as np

                writer.append_data(np.array(image))
        reader = imageio.get_reader(path)
        decoded = sum(1 for _ in reader)
        reader.close()
        assert decoded == len(records)
        videos.append(dict(file=path.name, decoded_frames=decoded, fps=4))
    verification["videos"] = videos
    report = ROOT / "docs/research/A/local_rua/visual-acceptance-20261210.zh-CN.md"
    missing = []
    for target in re.findall(r"\]\(([^)]+)\)", report.read_text(encoding="utf-8")):
        if "://" not in target and not (report.parent / target.split("#")[0]).exists():
            missing.append(target)
    verification["checks"]["report_links"] = not missing
    verification["missing_links"] = missing
    assert not missing
    summary = json.loads((OUT / "summary.json").read_bytes())
    assert summary["frames"] == 174 and summary["target_checks"] == 229
    assert summary["parent"] == summary["parent_and_part"]
    assert all(
        row["full_goal_parent_status"] == row["full_goal_part_status"] == "unknown"
        for row in checks
    )
    verification["checks"]["full_goal_never_certified"] = True
    verification["checks"]["all_paired_statuses_identical"] = True
    verification["known_warmup_outside_frame_timing"] = dict(
        detector_blank_image_calls=1, explicit_part_crop_calls=1
    )
    verification["summary_sha256"] = hashlib.sha256((OUT / "summary.json").read_bytes()).hexdigest()
    save(OUT / "verification.json", verification)
    links = "\n".join(
        f'<li><a href="{html.escape(row["file"])}">{html.escape(row["file"])}</a> '
        f"({row['decoded_frames']} frames)</li>"
        for row in videos
    )
    (OUT / "index.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>VA-20261210</title>'
        "<h1>历史轨迹视觉验收</h1><p>174帧，229目标检查。加杯柄点输出无变化；完整目标均UNKNOWN。</p>"
        "<p>子条件pass不等于完整任务完成；稀疏回放不显示模型等待。</p>"
        '<p><a href="../../docs/research/A/local_rua/'
        'visual-acceptance-20261210.zh-CN.md">报告</a> · '
        '<a href="summary.json">汇总</a> · <a href="verification.json">核验</a></p>'
        '<img src="overview.jpg" style="max-width:100%" alt="16帧验收对照">'
        f"<ul>{links}</ul></html>",
        encoding="utf-8",
    )
    print(json.dumps(verification["checks"]), flush=True)


if __name__ == "__main__":
    main()
