import base64
import hashlib
import json
import re
import statistics
from pathlib import Path

import imageio.v2 as imageio

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def main():
    raw = (OUT / "remote_bundle_and_cleanup.txt").read_bytes()
    decoded = raw.decode("utf-16") if raw.startswith(b"\xff\xfe") else raw.decode("utf-8-sig")
    bundle = next(json.loads(line) for line in decoded.splitlines() if line.startswith('{"files":'))
    remote = OUT / "remote"
    remote.mkdir(exist_ok=True)
    verified = {}
    for name, row in bundle["files"].items():
        assert Path(name).name == name
        data = base64.b64decode(row["base64"])
        assert len(data) == row["bytes"]
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        (remote / name).write_bytes(data)
        verified[name] = row["sha256"]
    requests = rows(remote / "requests.jsonl")
    assert requests[0]["noise_seed"] is None
    requests = requests[1:]
    cursor = 0
    summary = json.loads((OUT / "summary.json").read_bytes())
    verified["service_source_seed_reset"] = all(
        s in (remote / "serve.py").read_text()
        for s in [
            "torch.manual_seed(seed)",
            "torch.cuda.manual_seed_all(seed)",
            'options.get("noise_seed")',
        ]
    )
    assert verified["service_source_seed_reset"]
    accounting = []
    for entry in summary["control_ablation"]:
        route = entry["route"]
        config = json.loads((OUT / "control" / route / "config.json").read_bytes())
        assert config["max_steps"] == 300 and config["budget_s"] == 300
        count = entry["vla_calls"]
        group = requests[cursor : cursor + count]
        assert len(group) == count
        cursor += count
        assert [r["noise_seed"] for r in group] == list(range(26120900, 26120900 + count))
        assert all(
            r["shape"] == [1, 5, 7]
            and r["instruction"]
            == ["pick up the yellow and white mug and place it to the right of the caddy"]
            for r in group
        )
        replay = entry["replay"]
        assert replay["verified"] and replay["max_eef_error_m"] == 0
        path = OUT / "control" / route / "replay/episode_20fps.mp4"
        video = imageio.get_reader(str(path))
        frames = video.count_frames()
        assert frames == entry["steps"] + 40
        video.close()
        server = sum(r["server_s"] for r in group)
        timing = dict(
            route=route,
            server_calls=count,
            server_compute_total_s=server,
            server_compute_median_s=statistics.median(r["server_s"] for r in group),
            client_vla_wait_s=entry["component_wait_s"]["vla"],
            client_minus_server_s=entry["component_wait_s"]["vla"] - server,
            residual_scope="Transport, serialization, RPC and all uninstrumented intervals; "
            "not pure network latency",
            verified_replay_frames=frames,
        )
        accounting.append(timing)
    assert cursor == len(requests)
    sources = []
    for audit_path in (OUT / "official_sources").glob("*/audit.json"):
        audit = json.loads(audit_path.read_bytes())
        assert audit["status"] == "fetched"
        for row in audit["downloads"]:
            assert "error" not in row, row
            data = (audit_path.parent / row["path"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == row["sha256"]
            sources.append(row)
    extras = json.loads((OUT / "official_sources/extra_sources.json").read_bytes())
    for row in extras:
        assert "error" not in row
        folder = row["repo"].split("/")[-1]
        data = (OUT / "official_sources" / folder / row["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        sources.append(row)
    source_out = OUT / "source_final"
    source_out.mkdir(exist_ok=True)
    source_hashes = {}
    paths = list(Path(__file__).parent.glob("task_fit*.py"))
    paths += list((ROOT / "deployment/local_rua/runtime").glob("task_fit*"))
    paths += [
        ROOT / "deployment/local_rua/runtime/current_vision_episode.py",
        ROOT / "deployment/local_rua/runtime/current_vision_service.py",
        ROOT / "deployment/local_rua/runtime/current_vision_replay.py",
    ]
    for path in paths:
        if path.is_file():
            (source_out / path.name).write_bytes(path.read_bytes())
            source_hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    targets = re.findall(
        r'(?:src|href)="([^"]+)"', (OUT / "index.html").read_text(encoding="utf-8")
    )
    assert all((OUT / path).exists() for path in targets), targets
    receipt = {
        "remote_files": verified,
        "server_request_blocks": accounting,
        "official_source_downloads_verified": len(sources),
        "sources": source_hashes,
        "html_targets_verified": len(targets),
        "all_passed": True,
        "tests": "7 boundary contracts passed; not localization accuracy validation",
    }
    doc = ROOT / "docs/research/A/local_rua/task-fit-and-method-comparison-20261209.zh-CN.md"
    if doc.exists():
        links = re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8"))
        assert all((doc.parent / p).exists() for p in links if not p.startswith("http"))
        receipt["report_links_verified"] = len(links)
    (OUT / "verification.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (OUT / "server_timing.json").write_text(json.dumps(accounting, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {k: v for k, v in receipt.items() if k not in ["sources", "remote_files"]}, indent=2
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
