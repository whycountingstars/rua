import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]


def main():
    names = [
        "dense_locator.py",
        "dense_locator_run.py",
        "dense_device_guard.py",
        "reliability_package6_remote.py",
        "reliability_prepare_layouts.py",
        "reliability_small_audit.py",
        "reliability_collect_layouts.py",
        "test_dense_locator.py",
        "dense_locator_evaluate.py",
        "dense_locator_pair.py",
        "package6_review.py",
        "package6_fetch.py",
        "crossview_predict.py",
        "crossview_review.py",
        "package6_final_check.py",
    ]
    sources = [ROOT / "deployment/training" / name for name in names]
    sources += [
        ROOT / "deployment/perception" / name
        for name in ["crossview_geometry.py", "test_crossview_geometry.py"]
    ]
    sources += [ROOT / "deployment/trajectory" / name for name in ["layout.py", "collect.py"]]
    hashes = {}
    for path in sources:
        ast.parse(path.read_text(encoding="utf-8"))
        hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    docs = [
        ROOT / "docs/research/A" / name
        for name in ["report-20261204-package6.md", "plan-20261204-package6.md"]
    ]
    links = 0
    for path in docs:
        text = path.read_text(encoding="utf-8")
        if "\ufffd" in text:
            raise ValueError("Replacement character in document")
        for link in re.findall(r"\]\(([^)]+)\)", text):
            target = link.split("#")[0]
            if target and "://" not in target:
                if not (path.parent / target).exists():
                    raise ValueError(f"Broken link: {path.name}: {target}")
                links += 1
    tests = []
    for folder, pattern, expected in [
        ("perception", "test_*.py", 26),
        ("training", "test_dense_locator.py", 5),
        ("training", "test_reliability.py", 4),
        ("trajectory", "test_*.py", 16),
    ]:
        argv = [
            str(ROOT / ".venv/Scripts/python.exe"),
            "-m",
            "unittest",
            "discover",
            "-s",
            str(ROOT / "deployment" / folder),
            "-p",
            pattern,
        ]
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=45)
        if result.returncode or f"Ran {expected} tests" not in result.stderr:
            raise ValueError(f"Test mismatch: {result.stdout} {result.stderr}")
        tests.append(
            dict(folder=folder, pattern=pattern, tests=expected, exit_code=result.returncode)
        )
    lint = subprocess.run(
        [str(ROOT / ".venv/Scripts/python.exe"), "-m", "ruff", "check", *map(str, sources)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=45,
    )
    if lint.returncode:
        raise ValueError(lint.stdout + lint.stderr)
    weight = ROOT / "runs/A_reliability_20261204_dense_remote/final/selected.pt"
    if (
        hashlib.sha256(weight.read_bytes()).hexdigest()
        != "10eca1424235fd1040a22ba9abaa58303867dc78ed34fbb1985703716d5614ff"
    ):
        raise ValueError("Saved training checkpoint changed")
    acceptance = json.loads(
        (ROOT / "runs/A_reliability_20261204_review/acceptance.json").read_text()
    )
    if acceptance["passes_all_native_low_primary_wrist"] or acceptance["candidate_replaced"]:
        raise ValueError("Failed candidate incorrectly accepted")
    report = dict(
        ast_files=len(sources),
        sources=hashes,
        document_links=links,
        tests=tests,
        tests_passed=sum(t["tests"] for t in tests),
        lint=lint.stdout.strip(),
        checkpoint_sha256=hashlib.sha256(weight.read_bytes()).hexdigest(),
        independently_verified_images=acceptance["inputs_verified"],
        independently_verified_queries_per_model=acceptance["visible_queries_per_model"],
        candidate_replaced=False,
        goal_achieved=False,
        resource_exit_evidence="runs/A_reliability_20261204_resources_exit/",
    )
    out = ROOT / "runs/A_reliability_20261204_review/final_validation.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
