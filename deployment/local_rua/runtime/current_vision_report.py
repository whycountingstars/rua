import hashlib
import html
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/local_rua/evaluation"))
from model_wait_ledger import load_calls, summarize_calls  # noqa: E402

OUT = ROOT / "runs/A_current_vision_sim_20261209_v1"
CASES = {
    "bottle_assisted_v2": "瓶子搬到抽屉顶部：规划＋当前识别＋动作模型",
    "bottle_vla_only": "相同瓶子任务：只用动作模型的对照",
    "mugs_staged": "两个杯子分别放到盘子：本项目分阶段管线",
    "mugs_observe": "相同双杯任务：动作模型执行完整指令，当前识别旁观记录",
}


def rows(path):
    return (
        [json.loads(line) for line in path.read_bytes().splitlines() if line]
        if path.exists()
        else []
    )


def config_value(path, key):
    return json.loads((path / "config.json").read_bytes())[key]


def main():
    entries = []
    for folder, label in CASES.items():
        path = OUT / folder
        if not (path / "result.json").exists():
            entries.append(dict(directory=folder, label=label, status="pending"))
            continue
        result = json.loads((path / "result.json").read_bytes())
        events = rows(path / "events.jsonl")
        actions = rows(path / "actions.jsonl")
        observations = rows(path / "current_vision/observations.jsonl")
        calls = load_calls(path / "model_wait.jsonl")
        recalculated = summarize_calls(calls)
        assert recalculated == result["accounting"]
        assert len(actions) == result["steps"]
        assert all(row["owner"] in {"vla", "perception"} for row in actions)
        for observation in observations:
            import numpy as np
            from PIL import Image

            image = path / "current_vision" / f"{observation['observation_id']}.png"
            pixels = np.asarray(Image.open(image).convert("RGB"))
            assert hashlib.sha256(pixels.tobytes()).hexdigest() == observation["pixel_sha256"]
        vision_latency = [r["model_pipeline_s"] for r in observations]
        entry = dict(
            directory=folder,
            label=label,
            status=result["status"],
            native_success=result["environment_success"],
            steps=result["steps"],
            wall_s=result["episode_s"],
            operation_s=result["operation_s"],
            waiting_s=recalculated["model_wait_s"],
            tokens=recalculated["tokens"]["total_tokens"],
            planner_calls=recalculated["components"]["planner"]["calls"],
            vla_calls=result["vla_calls"],
            vision_calls=len(observations),
            visual_actions=sum(row["owner"] == "perception" for row in actions),
            component_wait_s={k: v["model_wait_s"] for k, v in recalculated["components"].items()},
            vision_model_p50_s=statistics.median(vision_latency) if vision_latency else None,
            vision_parents=[len(r["parents"]) for r in observations],
            vision_parts=[len(r["parts"]) for r in observations],
            stages_started=sum(e["event"] == "stage_started" for e in events),
            stages_accepted=len(result["completed_stages"]),
            acceptance_unknown=sum(
                e["event"] == "stage_verified" and e["finding"]["status"] == "unknown"
                for e in events
            ),
            handoffs=[e["reason"] for e in events if e["event"] == "handoff_vla"],
            state_sha256=result["initial_state_sha256"],
            pixel_sha256=result["initial_pixel_sha256"],
            policy=result["perception_policy"],
            video_frames=None,
            video_duration_s=None,
            max_steps=config_value(path, "max_steps"),
            budget_s=config_value(path, "budget_s"),
            pipeline_completed=result["pipeline_completed"],
        )
        if (path / "episode.mp4").exists():
            import imageio.v2 as imageio

            reader = imageio.get_reader(str(path / "episode.mp4"))
            entry["video_frames"] = reader.count_frames()
            entry["video_duration_s"] = entry["video_frames"] / reader.get_meta_data()["fps"]
            reader.close()
        replay_path = path / "replay/verification.json"
        if replay_path.exists():
            replay = json.loads(replay_path.read_bytes())
            entry["replay_verification"] = replay
            entry["goal_values_evaluation_only"] = replay["final_goal_values"]
        entries.append(entry)
    complete = [e for e in entries if e["status"] != "pending"]
    summary = {
        "schema": "current-vision-demo-results-v1",
        "episodes": entries,
        "all_finished": len(complete) == len(entries),
        "not_statistical_benchmark": True,
        "vla_random_state_reset_between_episodes": False,
        "termination": "First native success or step/time budget; release/stability not required",
        "vision_sampling": "Stage checks or every 100 simulation steps; not continuous FPS",
        "success_attribution": "Current model does not certify target identity or goal relation; "
        "zero visual actions means execution success belongs to VLA",
        "verification": "Ledger recomputed; actions counted; perception PNG pixel digests checked",
    }
    pairs = []
    for a, b in [("bottle_assisted_v2", "bottle_vla_only"), ("mugs_staged", "mugs_observe")]:
        left = next((e for e in complete if e["directory"] == a), None)
        right = next((e for e in complete if e["directory"] == b), None)
        if left and right:
            pairs.append(
                {
                    "a": a,
                    "b": b,
                    "same_initial_state": left["state_sha256"] == right["state_sha256"],
                    "same_initial_pixels": left["pixel_sha256"] == right["pixel_sha256"],
                    "same_budgets": left["max_steps"] == right["max_steps"]
                    and left["budget_s"] == right["budget_s"],
                }
            )
    summary["pairs"] = pairs
    (OUT / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    sections = []
    for entry in entries:
        title = html.escape(entry["label"])
        if entry["status"] == "pending":
            sections.append(f"<section><h2>{title}</h2><p>尚未完成</p></section>")
            continue
        folder = entry["directory"]
        video_path = f"{folder}/episode.mp4"
        if entry.get("replay_verification", {}).get("verified"):
            video_path = f"{folder}/replay/episode_20fps.mp4"
        achieved = "成功" if entry["native_success"] else "未完成"
        details = (
            f"仿真原生判分：{achieved}；执行 {entry['steps']} 步；模型等待 "
            f"{entry['waiting_s']:.2f} 秒；仿真步进耗时 {entry['operation_s']:.2f} 秒；"
            f"大模型 token {entry['tokens']}。"
        )
        roles = (
            f"识别调用 {entry['vision_calls']} 次；识别驱动动作 {entry['visual_actions']} 步；"
            f"已验收阶段 {entry['stages_accepted']}/{entry['stages_started']}；"
            f"无法确认阶段完成 {entry['acceptance_unknown']} 次。"
        )
        sections.append(
            f"<section><h2>{title}</h2><p>{details}</p><p>{roles}</p>"
            f'<video controls preload="metadata" src="{video_path}"></video>'
            f'<div><figure><img src="{folder}/initial_vla.png">'
            "<figcaption>初始画面</figcaption></figure>"
            f'<figure><img src="{folder}/final_vla.png">'
            "<figcaption>结束画面</figcaption></figure></div>"
            f'<p><a href="{folder}/result.json">完整结果</a> · '
            f'<a href="{folder}/events.jsonl">决策与交接记录</a></p></section>'
        )
    content = (
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>当前识别模型整体仿真演示</title>
<style>
body{font-family:system-ui,sans-serif;max-width:1000px;margin:32px auto;
padding:0 20px;line-height:1.7;color:#172634;background:#f4f6f7}
section{background:white;padding:22px;margin:24px 0;border:1px solid #d5dce0;border-radius:8px}
h1{font-size:27px}h2{font-size:20px}video{width:100%;max-width:768px}
figure{display:inline-block;margin:12px 20px 0 0}img{width:256px;max-width:100%}a{color:#155a89}
</style>
<h1>当前识别模型：完整任务实际运行</h1>
<p><a href="mugs_comparison.png">查看双杯六帧过程对照</a></p>
<p>本机仿真与识别，远程 π0.5 动作模型。
当前模型为 YOLO11m 960 半精度整物体检测＋256 像素部位定位头；4B 文字模型未参与本次。</p>
<p>“官方成功”取第一次仿真任务条件成立，不保证已松爪、落稳。
当前阶段验收只记录识别结果，对未支持的完成关系返回未知；
不能把识别旁观的操作成功归因于识别。动作模型随机状态未逐回合重置。
双杯完整指令对照使用800步/720秒预算，分阶段回合500步/420秒；不是严格成对效应实验。</p>
<p>视频省略模型等待，等待时间单独列出，视频时长不代表任务真实耗时。
若动作重放逐步核验通过，播放每秒20帧的完整动作录像，首尾各停留1秒；
否则播放运行时每五步保存一帧的录像。重放不新增策略回合。
检测到物体或部位不能证明任务完成；阶段验收无法确认时保留“未知”。
本页是两个任务的演示，不是总体成功率。</p>
"""
        + "".join(sections)
        + "</html>"
    )
    (OUT / "index.html").write_text(content, encoding="utf-8")
    print(
        json.dumps(
            {"finished": len(complete), "pending": len(entries) - len(complete), "pairs": pairs}
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
