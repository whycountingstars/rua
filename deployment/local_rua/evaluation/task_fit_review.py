import hashlib
import json
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"
sys.path.insert(0, str(ROOT / "deployment/local_rua/evaluation"))
from model_wait_ledger import load_calls, summarize_calls  # noqa: E402

LABELS = {
    "bottle_rack": "瓶子放到窄酒架",
    "single_mug": "单杯移到收纳架右侧",
    "red_mug_caddy": "多杯中选红杯",
    "book_narrow_slot": "书本插入窄槽",
    "stack_bowls": "两个碗叠放",
    "stack_then_transport": "叠碗后搬入托盘",
    "open_then_insert": "打开抽屉再放碗",
    "close_then_open": "关下抽屉再开上抽屉",
    "bowl_then_drawer_close": "碗入抽屉再关闭",
    "mug_then_microwave_close": "杯入微波炉再关门",
    "truncated_study_1": "截断书桌任务1（排除）",
    "truncated_study_2": "截断书桌任务2（排除）",
}


def rows(path):
    return (
        [json.loads(line) for line in path.read_bytes().splitlines() if line]
        if path.exists()
        else []
    )


def main():
    catalog = json.loads((OUT / "catalog.json").read_bytes())
    plan = json.loads((OUT / "scene_plan_v2.json").read_bytes())
    scenes = []
    sheet = Image.new("RGB", (320 * 4, 350 * 3), "#f2f5f7")
    draw = ImageDraw.Draw(sheet)
    for index, (suite, task, name) in enumerate(plan["cases"]):
        path = OUT / "scenes_v2" / name
        data = json.loads((path / "result.json").read_bytes())
        assert data["status"] == "rendered_and_inferred", data
        obs = rows(path / "current_vision/observations.jsonl")[0]
        rgb = np.asarray(Image.open(path / "current_vision/frame_0000.png").convert("RGB"))
        assert hashlib.sha256(rgb.tobytes()).hexdigest() == obs["pixel_sha256"]
        scoring = json.loads((path / "scoring_evaluation_only.json").read_bytes())
        scene = {
            k: data[k]
            for k in ["suite", "task", "language", "initial_native_success", "model_s", "client_s"]
        }
        scene.update(
            name=name,
            label=LABELS[name],
            parent_count=len(obs["parents"]),
            part_count=len(obs["parts"]),
            initial_goal_values_evaluation_only=scoring["initial_goal_values"],
            predicted_object_instances_evaluation_only=[
                {"kind": r["kind"], "class": r["prediction"]["category"], "instance": r["instance"]}
                for r in scoring["point_object_instance"]
            ],
            vision_received_object_truth=False,
        )
        scenes.append(scene)
        x, y = index % 4 * 320, index // 4 * 350
        draw.text((x + 8, y + 5), f"{suite} / {task} | {name}", fill="#152632")
        draw.text(
            (x + 8, y + 20),
            f"objects {len(obs['parents'])} | parts {len(obs['parts'])}",
            fill="#152632",
        )
        image = (
            Image.open(path / "current_vision/frame_0000_overlay.png")
            .convert("RGB")
            .resize((320, 320))
        )
        sheet.paste(image, (x, y + 30))
    sheet.save(OUT / "task_scenes.jpg", quality=92)
    control = []
    for route in ["direct", "center", "part"]:
        folder = OUT / "control" / route
        if not (folder / "result.json").exists():
            control.append({"route": route, "status": "pending"})
            continue
        data = json.loads((folder / "result.json").read_bytes())
        actions = rows(folder / "actions.jsonl")
        events = rows(folder / "events.jsonl")
        accounting = summarize_calls(load_calls(folder / "model_wait.jsonl"))
        assert accounting == data["accounting"]
        assert len(actions) == data["steps"]
        control.append(
            dict(
                route=route,
                status=data["status"],
                native_success=data["environment_success"],
                steps=data["steps"],
                vla_calls=data["vla_calls"],
                visual_control_steps=sum(a["owner"] == "perception" for a in actions),
                waiting_s=accounting["model_wait_s"],
                component_wait_s={
                    k: v["model_wait_s"] for k, v in accounting["components"].items()
                },
                operation_s=data["operation_s"],
                episode_s=data["episode_s"],
                token_count=accounting["tokens"]["total_tokens"],
                initial_state_sha256=data["initial_state_sha256"],
                initial_pixels_sha256=data["initial_pixel_sha256"],
                handoff=[e["reason"] for e in events if e["event"] == "handoff_vla"],
            )
        )
        replay_path = folder / "replay/verification.json"
        if replay_path.exists():
            replay = json.loads(replay_path.read_bytes())
            control[-1]["replay"] = replay
            assert replay["verified"]
    finished = [r for r in control if r["status"] != "pending"]
    summary = {
        "schema": "task-fit-review-v1",
        "catalog_tasks": len(catalog["tasks"]),
        "catalog_suites": len(catalog["suites"]),
        "scenes": scenes,
        "control_ablation": control,
        "control_finished": len(finished) == 3,
        "control_same_initial_state": len({r["initial_state_sha256"] for r in finished}) <= 1,
        "control_same_initial_pixels": len({r["initial_pixels_sha256"] for r in finished}) <= 1,
        "scope": "Task fit audit + one-layout approach ablation; not a success-rate estimate",
        "vision_scene_model_median_s": statistics.median(r["model_s"] for r in scenes),
        "excluded_initial_success_tasks": [
            r["name"] for r in scenes if r["initial_native_success"]
        ],
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    body = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>任务适配检查与部位接近对照</title><style>
body{font-family:system-ui;max-width:1100px;margin:32px auto;padding:0 20px;line-height:1.7}
img{max-width:100%}section{border-top:1px solid #bbb;padding:20px 0}
video{width:768px;max-width:100%}table{border-collapse:collapse}
td,th{border:1px solid #ddd;padding:8px}a{color:#165c87}</style>
<h1>合理任务筛选：12个实际场景与3组接近动作对照</h1>
<p>整物体检测框为绿框；部位点为红点。加载与识别成功不等于任务成功。
两个截断书桌任务初始即满足官方条件，排除。当前模型支持杯柄/瓶盖/笔记本屏幕；
抽屉把手、微波炉门、书本窄槽、碗叠放关系尚无对应后端。</p>
<p><a href="task_scenes.jpg">打开12场景大图</a> · <a href="summary.json">原始统计</a></p>
<img src="task_scenes.jpg" alt="12个候选场景的识别结果">
<h2>单杯任务三组对照</h2><p>相同初态/预算和按请求序号固定动作噪声。
direct直接VLA；center先接近检测框中心；part先接近杯柄预测点，再交VLA。
只测接近策略，任务不要求抓杯柄；不把结果当作精细操作或总体成功率。
大模型规划器未调用，三组文字token均为0，不能证明token节省。</p>"""
    for row in control:
        route = row["route"]
        if row["status"] == "pending":
            body += f"<section><h2>{route}</h2><p>尚未完成</p></section>"
            continue
        state = "官方条件通过" if row["native_success"] else "未通过"
        video = f"control/{route}/episode.mp4"
        if row.get("replay", {}).get("verified"):
            video = f"control/{route}/replay/episode_20fps.mp4"
        body += (
            f"<section><h2>{route}：{state}</h2>"
            f"<p>{row['steps']}步；视觉驱动{row['visual_control_steps']}步；"
            f"模型等待{row['waiting_s']:.3f}秒；VLA调用{row['vla_calls']}次。</p>"
            f'<video controls preload="metadata" src="{video}"></video>'
            "<p>视频省略模型等待；逐步核验通过后采用20帧/秒重放，首尾各停留1秒。</p></section>"
        )
    body += "</html>"
    (OUT / "index.html").write_text(body, encoding="utf-8")
    print(
        json.dumps(
            {
                "scenes": len(scenes),
                "control_finished": len(finished),
                "excluded": summary["excluded_initial_success_tasks"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
