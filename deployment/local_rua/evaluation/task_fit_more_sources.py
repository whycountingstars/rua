import concurrent.futures
import hashlib
import json

from task_fit_sources import OUT, fetch

EXTRA = {
    "calvin": [
        "calvin_models/calvin_agent/evaluation/evaluate_policy.py",
        "calvin_models/calvin_agent/evaluation/multistep_sequences.py",
    ],
    "PartManip": ["cfg/tasks/open_drawer.yaml", "tasks/open_drawer.py"],
    "robocasa": [
        "robocasa/environments/kitchen/composite/loading_dishwasher/load_dishwasher.py",
        "robocasa/environments/kitchen/composite/loading_dishwasher/prepare_dishwasher.py",
        "robocasa/utils/subtask_labeling/brewing/prepare_coffee.py",
    ],
}


def main():
    jobs = []
    for folder, paths in EXTRA.items():
        audit = json.loads((OUT / folder / "audit.json").read_bytes())
        for path in paths:
            if path not in audit["files"]:
                if folder == "PartManip":
                    candidates = [
                        p for p in audit["files"] if "open_" in p and p.endswith((".yaml", ".py"))
                    ]
                    print("PARTMANIP_CANDIDATES", candidates, flush=True)
                continue
            jobs.append((folder, audit, path))

    def download(job):
        folder, audit, path = job
        url = f"https://raw.githubusercontent.com/{audit['repo']}/{audit['commit']}/{path}"
        target = OUT / folder / path
        try:
            raw = fetch(url)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            return dict(
                repo=audit["repo"],
                commit=audit["commit"],
                path=path,
                url=url,
                sha256=hashlib.sha256(raw).hexdigest(),
            )
        except Exception as exc:
            return dict(path=path, error=f"{type(exc).__name__}: {exc}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(download, jobs))
    (OUT / "extra_sources.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows), flush=True)


if __name__ == "__main__":
    main()
