import argparse
import hashlib
import json
import tarfile
from pathlib import Path

import numpy as np
from PIL import Image


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_bytes())
    checks, pairs = [], []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))

    payload = args.archive.read_bytes()
    check("archive_size", len(payload) == receipt["bytes"])
    check("archive_sha", digest(payload) == receipt["sha256"])
    with tarfile.open(args.archive) as tar:
        members = tar.getmembers()
        manifest = json.loads(tar.extractfile("manifest.json").read())
        expected = {row["path"]: row for row in manifest["files"]}
        check("member_set_exact", {m.name for m in members} == set(expected) | {"manifest.json"})
        check("member_count_receipt", len(expected) == receipt["files"])
        for member in members:
            if member.name == "manifest.json":
                continue
            content = tar.extractfile(member).read()
            row = expected[member.name]
            check(
                "member:" + member.name,
                len(content) == row["bytes"] and digest(content) == row["sha256"],
            )
    root = args.extracted / "overnight_20261212/head_capture_development_v1"
    for seed in (110001, 110002, 110003):
        original = (
            root
            / "original/move_can_pot_d885e5/campaign/evidence"
            / f"F__fallback__reproduction__{seed}__a1/observation_00"
        )
        candidate = (
            root
            / "head_capture/move_can_pot_d885e5/campaign/evidence"
            / f"F__fallback__reproduction__{seed}__a1/observation_00"
        )
        row = dict(seed=seed)
        for name in ("rgb.png", "depth_mm.npy", "calibration.json"):
            left, right = original / name, candidate / name
            check(f"exists:{seed}:{name}", left.is_file() and right.is_file())
            if name.endswith(".png"):
                a, b = (
                    np.asarray(Image.open(left).convert("RGB")),
                    np.asarray(Image.open(right).convert("RGB")),
                )
            elif name.endswith(".npy"):
                a, b = np.load(left, allow_pickle=False), np.load(right, allow_pickle=False)
            else:
                a, b = json.loads(left.read_bytes()), json.loads(right.read_bytes())
            equal = a == b if isinstance(a, dict) else np.array_equal(a, b) and a.dtype == b.dtype
            check(f"equal:{seed}:{name}", equal)
            row[name] = dict(equal=bool(equal), sha256=digest(right.read_bytes()))
        pairs.append(row)
    report = dict(
        scope="actual_head_capture_visual_archive_member_and_array_audit",
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        pairs=pairs,
        limitations=[
            "Three old development layouts only",
            "Pixel equality does not prove hidden renderer state or held-out speed",
            "Metadata archive still required for complete calls/actions/cost",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"])))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
