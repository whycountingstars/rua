import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    details = read(args.audit / "details.json")
    manifest = {
        r["frame_id"]: r
        for r in [json.loads(x) for x in (args.data / "manifest.jsonl").read_text().splitlines()]
    }
    invisible = sorted(
        [r for r in details if not r["visible_pixels"] and not r["refused"]],
        key=lambda r: -r["confidence"],
    )
    misses = sorted(
        [r for r in details if r["visible_pixels"] and not r["hit"]],
        key=lambda r: -r["visible_pixels"],
    )
    absent = sorted(read(args.audit / "absent.json"),
                    key=lambda r: -r["detection"]["confidence"])
    cases = []
    for r in invisible[:2]:
        cases.append((r["frame_id"], "Zero visible pixels: " + r["category"],
                      r["anchor_xy"], r["target"]))
    for r in misses[:2]:
        cases.append((r["frame_id"], f"Missed {r['category']}: {r['visible_pixels']} pixels",
                      r["anchor_xy"], r["target"]))
    for r in absent[:2]:
        cases.append((r["frame_id"], "Absent category: " + r["detection"]["category"],
                      r["detection"]["anchor_xy"], None))
    fig, axes = plt.subplots(2, 3, figsize=(15, 10), layout="constrained")
    evidence = []
    for axis, (frame, title, point, target) in zip(axes.flat, cases, strict=True):
        row = manifest[frame]
        rgb = np.asarray(Image.open(args.data / row["image"]).convert("RGB"))
        truth = np.load(args.data / row["mask"], allow_pickle=False)["instance_map"]
        axis.imshow(rgb)
        item = next((i for i in row["instances"] if i["target"] == target), None)
        if item is not None and item["visible_pixels"]:
            mask = truth == item["mask_id"]
            overlay = np.zeros((*mask.shape, 4))
            overlay[mask] = [0, 1, 0, 0.75]
            axis.imshow(overlay)
            ys, xs = np.where(mask)
            axis.plot([xs.min(), xs.max(), xs.max(), xs.min(), xs.min()],
                      [ys.min(), ys.min(), ys.max(), ys.max(), ys.min()], color="lime")
        anchor_truth = None
        if point is not None:
            axis.scatter([point[0]], [point[1]], c="red", marker="x", s=100)
            mask_id = int(truth[point[1], point[0]])
            anchor_truth = next((i["target"] for i in row["instances"]
                                 if i["mask_id"] == mask_id), "background/robot")
        axis.set_title(title + "\n" + frame.rsplit("_f", 1)[-1], fontsize=10)
        axis.set_axis_off()
        evidence.append(dict(frame_id=frame, title=title, anchor_xy=point,
                             anchor_truth=anchor_truth))
    fig.suptitle("B4 frozen r2 diagnostic: false visible, visible misses and absent categories")
    fig.savefig(args.out / "failure_cases.png", dpi=150)
    plt.close(fig)
    (args.out / "failure_cases.json").write_text(json.dumps(evidence, indent=2))
    targets = sorted({r["target"] for r in details})
    fig, axes = plt.subplots(2, 1, figsize=(12, 6), layout="constrained", sharex=True)
    for axis, camera in zip(axes, ["agentview", "robot0_eye_in_hand"], strict=True):
        for index, target in enumerate(targets):
            selected = [r for r in details if r["target"] == target and r["camera"] == camera]
            for r in selected:
                color = "#238b45" if r["hit"] else "#cb181d"
                if not r["visible_pixels"]:
                    color = "#fdae6b" if not r["refused"] else "#d9d9d9"
                axis.scatter(r["simulation_time_s"], index, c=color, marker="s", s=12)
        axis.set(yticks=range(len(targets)), yticklabels=targets, title=camera)
    axes[-1].set_xlabel("Simulation capture time (seconds); irregular samples retained")
    fig.suptitle("Green hit; red visible miss; orange invisible reported visible; gray invisible")
    fig.savefig(args.out / "timeline.png", dpi=160)
    plt.close(fig)
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
