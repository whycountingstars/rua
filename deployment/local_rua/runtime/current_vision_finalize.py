import base64
import hashlib
import json
import re
from pathlib import Path

import imageio.v2 as imageio
from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_current_vision_sim_20261209_v1"


def read_lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def main():
    raw = (OUT / "remote_records_raw.txt").read_bytes()
    content = raw.decode("utf-16") if raw.startswith(b"\xff\xfe") else raw.decode("utf-8-sig")
    package = next(
        json.loads(line) for line in content.splitlines() if line.startswith('{"files":')
    )
    remote = OUT / "remote"
    remote.mkdir(exist_ok=True)
    for name, row in package["files"].items():
        assert Path(name).name == name
        data = base64.b64decode(row["base64"])
        assert len(data) == row["bytes"]
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        (remote / name).write_bytes(data)
    summary = json.loads((OUT / "summary.json").read_bytes())
    total_observations = []
    verification = {
        "all_complete": summary["all_finished"],
        "replays": {},
        "goal_transitions_evaluation_only": {},
        "sources": {},
        "remote_files_verified": len(package["files"]),
    }
    for row in summary["episodes"]:
        folder = OUT / row["directory"]
        replay = json.loads((folder / "replay/verification.json").read_bytes())
        assert replay["verified"]
        verification["replays"][row["directory"]] = replay
        history = read_lines(folder / "replay/partial_goals.jsonl")
        transitions = []
        previous = [False] * len(history[0]["goals"])
        for current in history:
            if current["goals"] != previous:
                transitions.append(current)
            previous = current["goals"]
        verification["goal_transitions_evaluation_only"][row["directory"]] = transitions
        prediction_path = folder / "current_vision/observations.jsonl"
        if prediction_path.exists():
            total_observations.extend(read_lines(prediction_path))
    panel = Image.new("RGB", (512 * 3, 320 * 2), "#f4f6f7")
    draw = ImageDraw.Draw(panel)
    panels = [("mugs_staged", [0, 84, 267]), ("mugs_observe", [104, 240, 800])]
    for row_index, (folder, steps) in enumerate(panels):
        video = imageio.get_reader(str(OUT / folder / "replay/episode_20fps.mp4"))
        for column, step in enumerate(steps):
            offset = (column * 512, row_index * 320)
            frame = Image.fromarray(video.get_data(step + 19 if step else 0))
            panel.paste(frame, (offset[0], offset[1] + 24))
            draw.text((offset[0] + 8, offset[1] + 5), f"{folder} | step {step}", fill="#172634")
        video.close()
    panel.save(OUT / "mugs_comparison.png")
    import statistics

    verification["vision_calls"] = len(total_observations)
    verification["vision_model_median_s"] = statistics.median(
        r["model_pipeline_s"] for r in total_observations
    )
    verification["vision_client_median_s"] = statistics.median(
        r["client_s"] for r in total_observations
    )
    source = OUT / "source_final"
    source.mkdir(exist_ok=True)
    for path in Path(__file__).parent.glob("current_vision*"):
        if path.is_file():
            (source / path.name).write_bytes(path.read_bytes())
            verification["sources"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "verification.json").write_text(json.dumps(verification, indent=2), encoding="utf-8")
    document = ROOT / "docs/research/A/local_rua/current-vision-simulation-20261209.zh-CN.md"
    links = re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8"))
    missing = [p for p in links if not (document.parent / p).exists()]
    page = (OUT / "index.html").read_text(encoding="utf-8")
    targets = re.findall(r'(?:src|href)="([^"]+)"', page)
    missing_targets = [p for p in targets if not (OUT / p).exists()]
    assert not missing and not missing_targets, (missing, missing_targets)
    receipt = {
        "document_links": len(links),
        "html_targets": len(targets),
        "source_hashes": len(verification["sources"]),
        "all_passed": True,
    }
    (OUT / "link_verification.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(
        json.dumps({k: v for k, v in verification.items() if k not in ["replays", "sources"]}),
        flush=True,
    )


if __name__ == "__main__":
    main()
