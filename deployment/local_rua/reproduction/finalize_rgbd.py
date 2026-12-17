import argparse
import ast
import hashlib
import html
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
from ground_rgbd_windows import PROMPT, validate
from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[3]
SOURCES = [
    "ground_rgbd_windows.py",
    "rgbd_evidence.py",
    "test_rgbd_evidence.py",
    "measure_rgbd_windows.py",
    "score_rgbd_windows.py",
    "finalize_rgbd.py",
]


def read(path):
    return json.loads(path.read_text("utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    ground = ROOT / "runs/A_repro_20261211_rgbd_ground_v1"
    measured = ROOT / "runs/A_repro_20261211_rgbd_measure_v2"
    plan, grounded = read(ground / "plan.json"), read(ground / "groundings.json")
    checks, report = read(measured / "scored_checks.json"), read(measured / "review.json")
    predictions = read(measured / "predictions.json")
    ledger = [
        json.loads(line) for line in (ground / "model_wait.jsonl").read_text().splitlines() if line
    ]
    snapshot = out / "source_final"
    snapshot.mkdir()
    for name in SOURCES:
        source = Path(__file__).with_name(name)
        ast.parse(source.read_text("utf-8"))
        (snapshot / name).write_bytes(source.read_bytes())
    input_hashes = {}
    montage = Image.new("RGB", (960, len(plan["calls"]) * 352), "#142030")
    draw = ImageDraw.Draw(montage)
    for row_index, (call, grounding) in enumerate(zip(plan["calls"], grounded, strict=True)):
        response_path = ground / "requests" / f"vision_{row_index + 1:03d}_response.json"
        response = read(response_path)
        answer = json.loads(response["choices"][0]["message"]["content"])
        assert response["choices"][0]["finish_reason"] == "stop"
        assert validate(answer, call["goals"]) == grounding["frames"]
        request_path = response_path.with_name(response_path.name.replace("_response", "_request"))
        request = read(request_path)
        assert request["system"] == PROMPT and request["model"] == plan["model"]
        assert json.loads(request["text"])["goals"] == call["goals"]
        for column, row in enumerate(call["inputs"]):
            source_base = ROOT / "runs/A_visual_acceptance_20261211_composite_v1" / call["case"]
            image_file = source_base / row["image"]
            with Image.open(image_file) as opened:
                image = opened.convert("RGB")
            uploaded = np.asarray(
                Image.open(request_path.parent / request["images"][column]).convert("RGB")
            )
            assert hashlib.sha256(uploaded.tobytes()).hexdigest() == row["pixel_sha256"]
            overlay = ImageDraw.Draw(image)
            for goal_index, target in enumerate(grounding["frames"][column]["goals"]):
                for key, color in [
                    ("target_body_polygon", "yellow"),
                    ("reference_surface_polygon", "cyan"),
                ]:
                    polygon = target[key]
                    if polygon:
                        overlay.line(
                            [tuple(p) for p in polygon] + [tuple(polygon[0])], fill=color, width=3
                        )
                evidence = next(
                    p
                    for p in predictions
                    if p["call_id"] == call["call_id"] and p["goal_index"] == goal_index
                )
                for track in evidence["body_motion"].get("tracked_pixels", []):
                    x, y = track[column]
                    overlay.ellipse((x - 2, y - 2, x + 2, y + 2), fill="lime")
                part = evidence["part_motion"].get("points", [])
                if len(part) == 3:
                    x, y = part[column]["point_xy"]
                    overlay.ellipse((x - 5, y - 5, x + 5, y + 5), outline="magenta", width=3)
            montage.paste(image.resize((320, 320)), (column * 320, row_index * 352))
            for path in [
                image_file,
                source_base / row["geometry"],
                request_path.parent / request["images"][column],
            ]:
                input_hashes[str(path.relative_to(ROOT))] = sha(path)
        selected = [r for r in checks if r["call_id"] == call["call_id"]]
        label = (
            call["call_id"]
            + " | "
            + ", ".join(
                f"{r['goal_id']}:body={r['arms']['rgbd_body_proxy']},part={r['arms']['rgbd_body_part_proxy']}"
                for r in selected
            )
        )
        draw.text((5, row_index * 352 + 324), label, fill="white")
        input_hashes[str(response_path.relative_to(ROOT))] = sha(response_path)
        input_hashes[str(request_path.relative_to(ROOT))] = sha(request_path)
    montage.save(out / "all_windows.jpg", quality=95)
    arm_rows = "".join(
        "<tr>"
        + "".join(
            f"<td>{html.escape(str(v))}</td>"
            for v in (
                arm,
                metrics["counts"]["pass"],
                metrics["counts"]["fail"],
                metrics["counts"]["unknown"],
                metrics["true_pass"],
                metrics["false_pass"],
                metrics["coverage"],
            )
        )
        + "</tr>"
        for arm, metrics in report["metrics"].items()
    )
    (out / "index.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>RUA RGB-D验收闭环</title>'
        "<body><h1>固定轨迹RGB-D与杯柄点对照</h1><p>10个开发检查；不是独立任务成功率或在线控制认证。</p>"
        '<table border="1"><tr><th>条件</th><th>通过</th><th>失败</th>'
        "<th>未知</th><th>正例通过</th>"
        "<th>误放行</th><th>可判覆盖</th></tr>" + arm_rows + "</table>"
        "<p>黄色：模型标的可见陶瓷区域；青色：参照可见表面；绿色：跨帧RGB-D跟踪点；紫色：已关联的旧杯柄候选。</p>"
        '<img width="960" alt="全部8观察窗口的输入、定位和跟踪" src="all_windows.jpg">'
        '<p><a href="../A_repro_20261211_rgbd_measure_v2/review.json">完整机器评分/成本</a> · '
        '<a href="../A_repro_20261211_rgbd_measure_v2/scored_checks.json">全部目标与原因</a> · '
        '<a href="decision.json">训练和部署决定</a></p></body></html>',
        encoding="utf-8",
    )
    decision = dict(
        experiment_status="completed_pending_independent_final_review",
        point_head_training="do_not_train_for_this_acceptance_task",
        scheduler_training="do_not_train_with_current_development_only_support",
        deploy_current_proxy=False,
        reasons=[
            "part_point_loses_one_true_positive_without_reducing_false_passes",
            "full_support_region_and_dense_contact_not_observed",
            "only_one_historical_positive_target_no_held_out_positive_layout",
            "extra_grounding_increases_measured_model_cost",
        ],
        tested_advantage="RGB-D_surface_tracking_resolves_two_sampled_positive_motion_unknowns",
        original_reproduction="Compile_Once_official_public_ledger_and_staging_only",
        proposed_main_experiment="matched_executor_persistent_effects_and_local_recovery_with_budget_controls",
        formal_72_episode_policy_comparison="not_run_because_visual_acceptance_readiness_failed",
    )
    save(out / "decision.json", decision)
    commands = [
        [sys.executable, "-m", "ruff", "check", *[str(snapshot / name) for name in SOURCES]],
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--check",
            *[str(snapshot / name) for name in SOURCES],
        ],
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(snapshot),
            "-p",
            "test_rgbd_evidence.py",
        ],
    ]
    validation = []
    for index, command in enumerate(commands):
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        (out / f"validation_{index}.log").write_text(
            result.stdout + result.stderr, encoding="utf-8"
        )
        validation.append(dict(command=command, returncode=result.returncode))
    document = ROOT / "docs/research/A/local_rua/visual-acceptance-final-20261211.zh-CN.md"
    save(out / "verification.json", dict(status="building_not_yet_verified"))
    missing = []
    for link in re.findall(r"\]\(([^)]+)\)", document.read_text("utf-8")):
        if (
            not re.match(r"https?://|#", link)
            and not (document.parent / link.split("#")[0]).exists()
        ):
            missing.append(link)
    verified = dict(
        eight_ledger_calls=len(ledger) == 8,
        grounding_wait_reconciled=abs(
            sum(row["finished_s"] - row["submitted_s"] for row in ledger)
            - report["grounding_model_wait_s"]
        )
        < 1e-6,
        all_8_grounding_responses_valid=len(grounded) == 8
        and all(g["status"] == "ok" for g in grounded),
        original_manifests_unchanged=all(
            sha(ROOT / k) == v for k, v in plan["input_source_hashes"].items()
        ),
        all_10_target_denominators_retained=len(checks) == 10,
        body_part_comparison_has_same_base_inputs=len(predictions) == 10,
        test_and_lint=all(r["returncode"] == 0 for r in validation),
        report_links=not missing,
        no_model_or_simulation_in_finalizer=True,
    )
    save(
        out / "verification.json",
        dict(
            checks=verified,
            passed=all(verified.values()),
            validation=validation,
            missing_links=missing,
            inputs_sha256=input_hashes,
            source_sha256={name: sha(snapshot / name) for name in SOURCES},
            measurements_sha256=sha(measured / "predictions.json"),
            review_sha256=sha(measured / "review.json"),
            cpu_timing_medians_s={
                key: statistics.median(r["cpu_times_s"][key] for r in predictions)
                for key in ["body", "part_increment", "reference", "total"]
            },
            cpu_timing_sum_s=sum(r["cpu_times_s"]["total"] for r in predictions),
            cumulative_tokens=report["cumulative_tokens"],
        ),
    )
    print(json.dumps(verified), flush=True)
    if not all(verified.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
