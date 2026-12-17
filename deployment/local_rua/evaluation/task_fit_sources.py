import concurrent.futures
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1/official_sources"
REPOS = [
    "stepjam/RLBench",
    "PKU-EPIC/PartManip",
    "haosulab/ManiSkill",
    "mees/calvin",
    "robocasa/robocasa",
    "ARISE-Initiative/robosuite",
]


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "RUA-benchmark-fit-audit"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def inspect(repo):
    folder = OUT / repo.split("/")[-1]
    folder.mkdir(parents=True, exist_ok=True)
    previous = folder / "audit.json"
    if previous.exists():
        saved = json.loads(previous.read_bytes())
        if saved.get("status") == "fetched" and saved.get("repo") == repo:
            return saved
    result = {"repo": repo, "url": "https://github.com/" + repo}
    try:
        metadata = json.loads(fetch("https://api.github.com/repos/" + repo))
        branch = metadata["default_branch"]
        commit = json.loads(fetch(f"https://api.github.com/repos/{repo}/commits/{branch}"))["sha"]
        result.update(commit=commit, branch=branch)
        tree = json.loads(
            fetch(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1")
        )
        result["tree_truncated"] = tree.get("truncated", False)
        files = [row["path"] for row in tree.get("tree", []) if row["type"] == "blob"]
        result["files"] = files
        paths = ["README.md"]
        if repo == "stepjam/RLBench":
            paths.extend(
                p
                for p in files
                if p.startswith("rlbench/tasks/")
                and any(
                    v in p for v in ["laptop", "bottle", "peg", "hanger", "drawer", "stack", "cup"]
                )
            )
        elif repo == "PKU-EPIC/PartManip":
            paths.extend(
                p for p in files if "config" in p.lower() and p.endswith((".yaml", ".yml"))
            )
        elif repo == "mees/calvin":
            paths.extend(p for p in files if p.endswith("new_playtable_tasks.yaml"))
        elif repo == "haosulab/ManiSkill":
            paths.extend(
                p
                for p in files
                if p.startswith("mani_skill/envs/tasks/tabletop/")
                and any(v in p for v in ["peg_insertion", "assembling", "plug", "stack_cube"])
            )
        elif repo == "robocasa/robocasa":
            paths.extend(
                p
                for p in files
                if p.startswith("robocasa/environments/kitchen/")
                and any(v in p.lower() for v in ["coffee", "dishwash", "stock", "meal", "snack"])
            )
        else:
            paths.extend(
                p
                for p in files
                if p.startswith("robosuite/environments/manipulation/")
                and any(v in p for v in ["tool_hang", "nut_assembly", "stack"])
            )
        paths = list(dict.fromkeys(paths))[:26]
        downloads = []
        for path in paths:
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
            try:
                raw = fetch(url)
                target = folder / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                downloads.append(dict(path=path, url=url, sha256=hashlib.sha256(raw).hexdigest()))
            except Exception as exc:
                downloads.append(
                    dict(path=path, url=url, error=type(exc).__name__ + ": " + str(exc))
                )
        result["downloads"] = downloads
        result["status"] = "fetched"
    except Exception as exc:
        result.update(status="error", error=type(exc).__name__ + ": " + str(exc))
    (folder / "audit.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(inspect, REPOS))
    (OUT / "sources.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(
        json.dumps([{k: r.get(k) for k in ["repo", "status", "commit", "error"]} for r in results]),
        flush=True,
    )


if __name__ == "__main__":
    main()
