import html
import json
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]


def main():
    out = ROOT / "runs/A_online_progress_20261209"
    out.mkdir(exist_ok=True)
    episodes = []
    for path in sorted((ROOT / "runs").glob("A_online_*/result.json")):
        value = json.loads(path.read_text(encoding="utf-8"))
        value["run_directory"] = path.parent.name
        episodes.append(value)
    rows = []
    videos = []
    for row in episodes:
        costs = row["accounting"]
        name = row["run_directory"]
        cells = [
            name,
            "成功" if row["environment_success"] else "失败",
            row["status"],
            str(row["steps"]),
            str(costs["tokens"]["total_tokens"]),
            f"{costs['model_wait_s']:.2f}",
            f"{row['operation_s']:.2f}",
        ]
        rows.append("<tr>" + "".join("<td>" + html.escape(c) + "</td>" for c in cells) + "</tr>")
        videos.append(
            f'<h2>{html.escape(name)}</h2><video controls width="768" '
            f'src="../{name}/episode.mp4"></video><p>'
            f'<a href="../{name}/result.json">原始结果</a> · '
            f'<a href="../{name}/model_wait.jsonl">逐请求账本</a></p>'
        )
    report = dict(
        episodes=episodes,
        limitations=[
            "development pilot, not native RPent replication",
            "shared native-success terminal supervision",
            "dev1 staged final persistent verification blocked by budget",
            "deployment transfer overlaps local reactive dev1 timing",
            "no significant improvement or 0.1 target claim",
        ],
    )
    (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    page = (
        """<!doctype html><meta charset="utf-8"><title>RUA 在线仿真进展</title>
<style>body{max-width:1100px;margin:40px auto;font:16px/1.6 sans-serif;color:#142635}
table{border-collapse:collapse;font-size:14px}td,th{border:1px solid #ccd7df;padding:10px}
video{max-width:100%;background:#102030}aside{background:#fff3d4;padding:16px}</style>
<h1>真实在线仿真与当前限制</h1>
<p>任务拆解 → 单主体阶段 → 冻结 Pi0.5 VLA → 双视角视觉验收 → 持久效果复查 / 局部恢复。</p>
<aside>这是开发试点。原生任务成功与管线全部验收分开统计。视频仅显示动作，
不会用重复帧展示模型等待。动作耗时是仿真 step 调用耗时，不是真机运动时间。
reactive dev1 与部署传输重叠，等待比不能用于证明提速。未完成正式 RPent 对照或跨家族评测。</aside>
<table><tr><th>回合</th><th>原生判分</th><th>管线状态</th><th>动作</th><th>总 token</th>
<th>模型等待/秒</th><th>仿真 step/秒</th></tr>"""
        + "".join(rows)
        + "</table>"
        + "".join(videos)
    )
    (out / "index.html").write_text(page, encoding="utf-8")
    print(json.dumps({"episodes": len(episodes), "report": str(out / "index.html")}))


if __name__ == "__main__":
    main()
