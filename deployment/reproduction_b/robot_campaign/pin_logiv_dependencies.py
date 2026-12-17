import argparse
import hashlib
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "rua-reproduction-B"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    entries = (
        ("FastDownward", "https://api.github.com/repos/aibasel/downward/commits/main"),
        ("VAL", "https://api.github.com/repos/KCL-Planning/VAL/commits/master"),
        ("OpenAI", "https://pypi.org/pypi/openai/1.109.1/json"),
        ("Pillow", "https://pypi.org/pypi/Pillow/11.3.0/json"),
    )

    def one(entry):
        name, url = entry
        try:
            raw = fetch(url)
            (args.out / (name + "_metadata.json")).write_bytes(raw)
            data = json.loads(raw)
            if "sha" in data:
                repo = "aibasel/downward" if name == "FastDownward" else "KCL-Planning/VAL"
                commit = data["sha"]
                archive_url = "https://codeload.github.com/" + repo + "/tar.gz/" + commit
                archive = fetch(archive_url)
                path = args.out / (name + "_" + commit + ".tar.gz")
                path.write_bytes(archive)
                return dict(
                    name=name,
                    source_url=url,
                    commit=commit,
                    archive_url=archive_url,
                    file=path.name,
                    bytes=len(archive),
                    sha256=hashlib.sha256(archive).hexdigest(),
                    built=False,
                    executed=False,
                )
            artifacts = [
                dict(
                    filename=item["filename"],
                    url=item["url"],
                    sha256=item["digests"]["sha256"],
                    bytes=item["size"],
                )
                for item in data["urls"]
            ]
            return dict(
                name=name,
                source_url=url,
                version=data["info"]["version"],
                requires_python=data["info"]["requires_python"],
                requires_dist=data["info"]["requires_dist"],
                artifacts=artifacts,
                installed=False,
                executed=False,
            )
        except Exception as error:
            return dict(
                name=name,
                source_url=url,
                status="failed_preserved",
                error_type=type(error).__name__,
                error=str(error),
            )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, entries))
    (args.out / "dependencies.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            [
                {key: row[key] for key in ("name", "commit", "version", "status") if key in row}
                for row in results
            ]
        )
    )


if __name__ == "__main__":
    main()
