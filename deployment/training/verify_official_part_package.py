import hashlib
import json
import re

from summarize_official_parts import OUT, ROOT, SCORES


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest_path = ROOT / "runs/B_official_parts_20261209_v1/new_eval_v1/manifest.json"
    manifest_sha = "1aa33e811260edacd55c3d69faf3bacb61656716302de0e4b5c5941f7e07dbdb"
    assert sha(manifest_path) == manifest_sha
    manifest = json.loads(manifest_path.read_bytes())
    expected = {row["image_id"]: row["pixel_sha256"] for row in manifest["images"]}
    scores = {}
    for name, file in SCORES.items():
        path = OUT / file
        report = json.loads(path.read_bytes())
        assert report["sha256"]["manifest"] == manifest_sha
        assert report["point"]["images"] == 83
        assert report["point"]["overall"]["annotated_parts"] == 105
        scores[name] = sha(path)
    run = OUT / "remote_final/partglee_mirror83_v2"
    rows = [json.loads(line) for line in (run / "attempts.jsonl").read_bytes().splitlines()]
    assert len(rows) == 83 and len({row["image_id"] for row in rows}) == 83
    assert all(row["status"] == "ok" for row in rows)
    assert all(row["pixel_sha256"] == expected[row["image_id"]] for row in rows)
    mirror_score = json.loads((OUT / "partglee_mirror_score.json").read_bytes())
    for name in ("predictions", "attempts"):
        assert sha(run / f"{name}.jsonl") == mirror_score["sha256"][name]
    plan = json.loads((run / "plan.json").read_bytes())
    assert sha(run / "source.py") == plan["script_sha256"]
    assert plan["missing_keys"] == []
    highres = ROOT / "runs/A_part_crop_highres_20261209_v1"
    highres_plan = json.loads((highres / "plan.json").read_bytes())
    assert sha(highres / "base_source.py") == highres_plan["base_source_sha256"]
    assert sha(highres / "runner_started.py") == highres_plan["runner_sha256"]
    epochs = [json.loads(line) for line in (highres / "epochs.jsonl").read_bytes().splitlines()]
    assert [row["epoch"] for row in epochs] == list(range(1, 41))
    assert sha(highres / "best.pt") == (
        "23562944ba688127471522b92bc79367728f96446c4a388c7507a381f7261849"
    )
    report_path = ROOT / (
        "docs/research/A/local_rua/official-part-model-experiments-20261209.zh-CN.md"
    )
    links = re.findall(r"\]\(([^)]+)\)", report_path.read_text(encoding="utf-8"))
    for link in links:
        if "://" not in link:
            assert (report_path.parent / link.split("#")[0]).exists(), link
    package = OUT / "official_results_final.tar.gz"
    assert sha(package) == "3f7dec24636733a69b6d7088b8b8f6fa7952cb75ac6d31d9c21caf40748779f7"
    result = {
        "date": "2026-12-09",
        "score_sha256": scores,
        "report_links_checked": len(links),
        "mirror_attempts_and_pixel_sha_checked": 83,
        "mirror_source_sha256": sha(run / "source.py"),
        "highres_epochs": len(epochs),
        "highres_best_sha256": sha(highres / "best.pt"),
        "remote_final_package_sha256": sha(package),
        "goal_achieved": False,
        "deployed_to_robot": False,
    }
    (OUT / "verification_final.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
