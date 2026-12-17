import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = args.project / "external/LIBERO-PRO"
    manifest_path = args.project / "runs/B8_sim_package_20261204/files.json"
    manifest = json.loads(manifest_path.read_bytes())
    tree = subprocess.check_output(
        ["git", "-C", str(root), "ls-tree", "-r", "-z", "d1e11fb181b8544487d27742c0caa3a4d46452ad"]
    )
    tracked = {}
    for row in tree.split(b"\0"):
        if row:
            header, name = row.split(b"\t", 1)
            tracked[name.decode()] = header.split()[2].decode()
    rows = []
    for item in manifest:
        name = item["name"]
        file = root / name
        data = file.read_bytes() if file.is_file() else None
        row = dict(
            name=name,
            expected_sha256=item["sha256"],
            local_matches_manifest=data is not None and sha(data) == item["sha256"],
        )
        if data is not None and name in tracked:
            raw, normalized = blob(data), blob(data.replace(b"\r\n", b"\n"))
            row["git_comparison"] = (
                "exact"
                if raw == tracked[name]
                else "CRLF_only"
                if normalized == tracked[name]
                else "modified"
            )
        else:
            row["git_comparison"] = "not_in_git_tree" if data is not None else "local_missing"
        rows.append(row)
    remote_path = args.project / "runs/A_robot_campaign_20261212_v1/fast_sim_imports_v1.json"
    remote_report = json.loads(json.loads(remote_path.read_bytes())["stdout"])
    report = dict(
        scope="local_manifest_and_original_git_no_remote_execution",
        manifest=str(manifest_path),
        manifest_sha256=sha(manifest_path.read_bytes()),
        files=len(rows),
        matching_manifest=sum(row["local_matches_manifest"] for row in rows),
        git_summary=dict(Counter(row["git_comparison"] for row in rows)),
        source_deviations=[row for row in rows if row["git_comparison"] == "modified"],
        remote_A_receipt=remote_report["source_manifest"],
        remote_manifest_identity_independently_verified=False,
        rows=rows,
        limits=[
            "A remote receipt reports count and mismatches but not files.json digest",
            "Remote manifest identity requires its digest from A",
            "Git provenance does not certify external dependencies or robot behavior",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}))


if __name__ == "__main__":
    main()
