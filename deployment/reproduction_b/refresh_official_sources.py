import argparse
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    requests = [
        ("SCAR_arxiv", "https://arxiv.org/html/2612.01225v1"),
        ("ForkCast_arxiv", "https://arxiv.org/html/2610.18650v1"),
        ("SCAR_search", "https://api.github.com/search/repositories?q=SCAR+Stage-Contracted"),
        ("ForkCast_search", "https://api.github.com/search/repositories?q=ForkCast+robot"),
        ("FastRUA_commit", "https://api.github.com/repos/roboterax/Fast-RUA/commits/main"),
        ("LOGIV_commit", "https://api.github.com/repos/Enqiao-Lu/LOGIV/commits/main"),
        (
            "FastRUA_4B",
            "https://huggingface.co/api/models/Haodong082399/Fast-RUA-4B-SFT?blobs=true",
        ),
        (
            "PyRUA_4B",
            "https://huggingface.co/api/models/DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B/revision/0f8014190d645392e9da2859f087e7b200849935?blobs=true",
        ),
        ("SAM3", "https://huggingface.co/api/models/facebook/sam3?blobs=true"),
    ]

    def fetch(item):
        name, url = item
        started = time.monotonic()
        receipt = dict(name=name, url=url, checked_at=datetime.now(timezone.utc).isoformat())
        request = urllib.request.Request(url, headers={"User-Agent": "rua-B-public-source-audit"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
                receipt.update(
                    status=response.status, sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw)
                )
            (args.out / (name + ".raw")).write_bytes(raw)
            if name.endswith("arxiv"):
                text = raw.decode("utf-8", errors="replace")
                links = [html.unescape(value) for value in re.findall(r'href=["\']([^"\']+)', text)]
                receipt["code_or_project_links"] = sorted(
                    set(
                        link
                        for link in links
                        if any(term in link.lower() for term in ("github", "code", "project"))
                    )
                )
                receipt["release_sentences"] = [
                    html.unescape(
                        re.sub(
                            "<[^>]+>", " ", text[max(0, match.start() - 150) : match.end() + 200]
                        )
                    )
                    for match in re.finditer(r"code.{0,50}(releas|available)|github", text, re.I)
                ][:30]
            else:
                payload = json.loads(raw)
                if name.endswith("search"):
                    receipt["total_count"] = payload.get("total_count")
                    receipt["repositories"] = [
                        dict(
                            name=item["full_name"],
                            description=item.get("description"),
                            url=item["html_url"],
                        )
                        for item in payload.get("items", [])[:10]
                    ]
                elif name.endswith("commit"):
                    receipt["commit"] = payload.get("sha")
                    receipt["commit_date"] = (
                        payload.get("commit", {}).get("committer", {}).get("date")
                    )
                else:
                    receipt.update(
                        model_id=payload.get("id"),
                        revision=payload.get("sha"),
                        gated=payload.get("gated"),
                        card=payload.get("cardData", {}),
                    )
                    receipt["files"] = payload.get("siblings", [])
        except Exception as error:
            receipt.update(error_type=type(error).__name__, error=str(error))
        receipt["seconds"] = time.monotonic() - started
        (args.out / (name + ".receipt.json")).write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return receipt

    with ThreadPoolExecutor(max_workers=5) as pool:
        receipts = dict((item["name"], item) for item in pool.map(fetch, requests))
    fast, old = receipts["FastRUA_4B"], receipts["PyRUA_4B"]

    def weights(receipt):
        return [
            dict(
                name=item["rfilename"],
                bytes=item.get("lfs", {}).get("size", item.get("size")),
                sha256=item.get("lfs", {}).get("sha256"),
            )
            for item in receipt.get("files", [])
            if item["rfilename"].endswith(".safetensors")
        ]

    fast_weights, old_weights = weights(fast), weights(old)
    old_hashes = {item["sha256"] for item in old_weights if item["sha256"]}
    common = [item for item in fast_weights if item["sha256"] in old_hashes]
    comparison = dict(
        scope="published_LFS_byte_identity_not_downloaded_binary_or_model_equivalence",
        fast_revision=fast.get("revision"),
        old_revision=old.get("revision"),
        fast_weights=fast_weights,
        old_weights=old_weights,
        total_fast_weight_bytes=sum(item["bytes"] or 0 for item in fast_weights),
        common_files_by_sha=common,
        reusable_bytes_by_published_sha=sum(item["bytes"] or 0 for item in common),
        all_fast_weight_bytes_reusable=bool(fast_weights) and len(common) == len(fast_weights),
        full_model_files_and_tokenizer_also_must_match=True,
        local_binary_hashes_not_checked=True,
    )
    (args.out / "weight_reuse.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    summary = dict(
        checks={
            name: {key: value for key, value in item.items() if key not in {"files", "card"}}
            for name, item in receipts.items()
        },
        weight_reuse=comparison,
        absence_of_a_search_result_not_proof_of_global_code_absence=True,
    )
    (args.out / "review.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                name: dict(
                    status=item.get("status"),
                    commit=item.get("commit"),
                    revision=item.get("revision"),
                    count=item.get("total_count"),
                    error=item.get("error"),
                )
                for name, item in receipts.items()
            }
        )
    )
    print(json.dumps(comparison))


if __name__ == "__main__":
    main()
