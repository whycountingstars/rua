import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

COMMIT = "3483ea128ba432730f135aac326da1b768b671e4"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def verify_sources(source):
    receipt = json.loads((source / "B_SOURCE_RECEIPT.json").read_bytes())
    assert receipt["commit"] == COMMIT
    for item in receipt["files"]:
        assert sha(source / item["path"]) == item["sha256"], item["path"]
    return len(receipt["files"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source, out = args.source.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source_count = verify_sources(source)
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    commands = [
        ("reproduce", [str(source / "analysis/reproduce.py")]),
        (
            "extract",
            [
                str(source / "analysis/paper/extract_results.py"),
                "--pdata",
                str(source),
                "--out",
                str(out / "paper_numbers"),
            ],
        ),
        (
            "stage",
            [
                str(source / "ops/stage_frozen_skill.py"),
                "move_can_pot_d885e5",
                "--local-root",
                str(out / "staged_skill"),
            ],
        ),
    ]
    receipts = []
    for name, arguments in commands:
        command = [sys.executable, "-X", "utf8", "-I", "-B", *arguments]
        start = time.perf_counter()
        process = subprocess.run(
            command,
            cwd=source,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=150,
        )
        (out / f"{name}.stdout.txt").write_text(process.stdout, encoding="utf-8")
        (out / f"{name}.stderr.txt").write_text(process.stderr, encoding="utf-8")
        receipt = dict(
            command=command, returncode=process.returncode, wall_s=time.perf_counter() - start
        )
        receipts.append(receipt)
        save(out / "command_receipts.json", receipts)
        if process.returncode != 0:
            raise RuntimeError(f"{name} failed; see saved stdout/stderr")
    comparisons = []
    for reference in sorted((source / "analysis/paper/expected").iterdir()):
        if not (
            reference.name == "results_numbers.tex"
            or reference.suffix == ".csv"
            or (reference.name.startswith("tab_") and reference.name.endswith("_rows.tex"))
        ):
            continue
        generated = out / "paper_numbers" / reference.name
        actual, expected = generated.read_bytes(), reference.read_bytes()
        normalized_equal = actual.replace(b"\r\n", b"\n") == expected.replace(b"\r\n", b"\n")
        comparisons.append(
            dict(
                file=reference.name,
                bytes_equal=actual == expected,
                lf_normalized_equal=normalized_equal,
                generated_sha256=sha(generated),
                expected_sha256=sha(reference),
            )
        )
        assert normalized_equal, reference.name
    assert len(comparisons) == 16
    assert "0 check(s) failed" in (out / "reproduce.stdout.txt").read_text(encoding="utf-8")
    macro_count = (
        (out / "paper_numbers/results_numbers.tex")
        .read_text(encoding="utf-8")
        .count("\\newcommand")
    )
    assert macro_count == 453
    after = verify_sources(source)
    assert source_count == after
    save(
        out / "review.json",
        dict(
            checked_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
            upstream_commit=COMMIT,
            source_files_verified_unchanged=source_count,
            commands=receipts,
            output_comparisons=comparisons,
            macro_count=macro_count,
            numeric_content_matches=True,
            upstream_code_modified=False,
            scope="official_implementation_cpu_ledger_reproduction_not_new_robot_trials",
            model_calls=0,
            simulation_calls=0,
            gpu_calls=0,
            training_calls=0,
        ),
    )
    print(
        json.dumps(
            dict(
                source_files_verified=source_count,
                macro_count=macro_count,
                compared_files=len(comparisons),
                numeric_content_matches=True,
            )
        )
    )


if __name__ == "__main__":
    main()
