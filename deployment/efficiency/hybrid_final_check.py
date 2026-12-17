import argparse
import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    args = parser.parse_args()
    sources = sorted((ROOT / "deployment/hybrid").glob("*.py"))
    sources += [
        ROOT / "deployment/efficiency" / name
        for name in [
            "hybrid_review.py",
            "plot_hybrid.py",
            "hybrid_proof.py",
            "hybrid_final_check.py",
        ]
    ]
    for source in sources:
        ast.parse(source.read_text(encoding="utf-8"))
    python = str(ROOT / ".venv/Scripts/python.exe")
    tests = []
    for folder, count in [("hybrid", 10), ("perception", 26), ("efficiency", 15)]:
        test = subprocess.run(
            [
                python,
                "-m",
                "unittest",
                "discover",
                "-s",
                str(ROOT / "deployment" / folder),
                "-p",
                "test_*.py",
            ],
            capture_output=True,
            text=True,
            cwd=ROOT,
            timeout=45,
        )
        if test.returncode or f"Ran {count} tests" not in test.stderr:
            raise ValueError(test.stdout + test.stderr)
        tests.append(dict(folder=folder, tests=count, status="passed"))
    lint = subprocess.run(
        [python, "-m", "ruff", "check", *map(str, sources)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=45,
    )
    if lint.returncode:
        raise ValueError(lint.stdout + lint.stderr)
    docs = [
        ROOT / "docs/research/A" / name
        for name in ["report-20261204-package7.md", "plan-20261204-package7.md"]
    ]
    docs.append(ROOT / "deployment/hybrid/README.md")
    links = 0
    for doc in docs:
        content = doc.read_text(encoding="utf-8")
        if "\ufffd" in content:
            raise ValueError("Invalid replacement character")
        for link in re.findall(r"\]\(([^)]+)\)", content):
            target = link.split("#")[0]
            if target and "://" not in target:
                if not (doc.parent / target).exists():
                    raise ValueError(f"Broken document link: {doc.name}: {target}")
                links += 1
    report = json.loads((args.review / "summary.json").read_text())
    model = ROOT / "runs/A_hybrid_20261204_onnx/locator.onnx"
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    expected = json.loads((ROOT / "deployment/hybrid/profile.json").read_text())["locator_sha256"]
    if digest != expected:
        raise ValueError("Local model digest changed")
    if report["claimed_tenfold_task_speedup"]:
        raise ValueError("Current package does not support tenfold claim")
    result = dict(
        ast_files=len(sources),
        source_sha256={
            p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sources
        },
        tests=tests,
        tests_passed=sum(t["tests"] for t in tests),
        lint=lint.stdout.strip(),
        document_links=links,
        onnx_sha256=digest,
        completed_native_hybrid_tasks=report["candidate_successes"],
        tenfold_end_to_end_proven=False,
        visual_arm_occlusion_classifier_available=False,
    )
    (args.review / "final_validation.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
