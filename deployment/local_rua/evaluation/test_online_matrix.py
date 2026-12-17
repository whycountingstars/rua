import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deployment.local_rua.evaluation import run_online_matrix
from deployment.local_rua.evaluation.run_online_matrix import DEV, PANELS, build_manifest
from deployment.local_rua.evaluation.summarize_online import summarize


class OnlineMatrixTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = build_manifest(DEV, ("staged", "reactive"), {})

    def write(self, index, **changes):
        row = self.manifest["episodes"][index]
        row.update(launch_status="finished", returncode=0)
        result = {k: row[k] for k in ("suite", "task", "seed", "mode")}
        result.update(
            status="execution_finished",
            environment_success=True,
            initial_state_sha256="a" * 64,
            initial_pixel_sha256="b" * 64,
            accounting={"tokens": {"total_tokens": 50}, "model_wait_s": 2.5},
        )
        result.update(changes)
        directory = self.root / row["directory"]
        directory.mkdir(exist_ok=True)
        (directory / "result.json").write_text(json.dumps(result), encoding="utf-8")

    def test_hash_mismatch(self):
        self.write(0)
        for key in ("initial_state_sha256", "initial_pixel_sha256"):
            with self.subTest(key=key):
                self.write(1, **{key: "c" * 64})
                out = summarize(self.root, self.manifest)
                self.assertEqual(out["paired"]["pairs"], 0)
                self.assertEqual(out["cases"][0]["status"], "initial_hash_mismatch")
                self.assertEqual(out["counts"]["reactive"]["scored"], 1)

    def test_missing_costs_and_zero_denominator(self):
        self.write(0, accounting={"tokens": {"total_tokens": None}, "model_wait_s": 1})
        self.write(1, accounting={"tokens": {"total_tokens": 50}, "model_wait_s": 0})
        out = summarize(self.root, self.manifest)["paired"]
        self.assertEqual(out["total_tokens"]["missing_pairs"], 1)
        self.assertIsNone(out["total_tokens"]["totals"]["staged"])
        self.assertIsNone(out["total_tokens"]["ratio"])
        self.assertEqual(out["model_wait_s"]["complete_pairs"], 1)
        self.assertIsNone(out["model_wait_s"]["ratio"])
        self.write(0, accounting={"known_model_wait_s": 0, "tokens": {"total_tokens": 10}})
        out = summarize(self.root, self.manifest)["paired"]
        self.assertIsNone(out["model_wait_s"]["ratio"])
        self.assertEqual(out["total_tokens"]["ratio"], 0.2)

    def test_failures_persist_and_keep_costs(self):
        self.write(0, environment_success=False)
        self.write(1)
        out = summarize(self.root, self.manifest)
        self.assertEqual(out["counts"]["staged"]["scored"], 1)
        self.assertEqual(out["counts"]["staged"]["success_rate"], 0)
        self.assertEqual(out["paired"]["success_rate_difference"], -1)
        self.assertEqual(out["paired"]["total_tokens"]["ratio"], 1)
        self.assertEqual(out["both_successful"]["pairs"], 0)
        self.write(1, status="error")
        counts = summarize(self.root, self.manifest)["counts"]["reactive"]
        self.assertEqual((counts["successes"], counts["pipeline_completed"]), (1, 0))

    def test_native_success_with_blocked_persistent_effect_recheck(self):
        self.write(0, status="persistent_effect_unresolved", environment_success=True, steps=498)
        self.write(1, environment_success=False)
        out = summarize(self.root, self.manifest)
        counts = out["counts"]["staged"]
        self.assertEqual(
            (counts["success_rate"], counts["pipeline_completed"], counts["pipeline_blocked"]),
            (1, 0, 1),
        )
        self.assertEqual(out["paired"]["success_rate_difference"], 1)

    def test_timeout_with_and_without_trustworthy_terminal_result(self):
        self.write(0)
        for entry in self.manifest["episodes"]:
            entry.update(launch_status="timeout", returncode=1)
        out = summarize(self.root, self.manifest)
        self.assertEqual(out["counts"]["staged"]["success_rate"], 1)
        self.assertEqual(out["counts"]["reactive"]["success_rate"], 0)
        self.assertEqual(out["counts"]["reactive"]["native_observed"], 0)

    def test_crash_and_unlaunched_separate(self):
        self.manifest["episodes"][0].update(launch_status="finished", returncode=1)
        out = summarize(self.root, self.manifest)
        self.assertEqual(out["counts"]["staged"]["scored"], 1)
        self.assertEqual(out["counts"]["staged"]["success_rate"], 0)
        self.assertIsNone(out["counts"]["reactive"]["success_rate"])
        self.assertEqual(out["cases"][0]["status"], "incomplete_pair")

    def test_result_identity(self):
        self.write(0, task=6)
        self.write(1)
        out = summarize(self.root, self.manifest)
        self.assertEqual(out["episodes"][0]["status"], "result_identity_mismatch")
        self.assertEqual(out["paired"]["pairs"], 0)

    def test_plan_and_summary_cli(self):
        base = Path(__file__).parent
        out = self.root / "plan"
        subprocess.run(
            [
                sys.executable,
                str(base / "run_online_matrix.py"),
                "--plan-only",
                "--panel",
                "all",
                "--out",
                str(out),
            ],
            check=True,
        )
        manifest_path = out / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        episodes = manifest["episodes"]
        self.assertEqual(
            [r["mode"] for r in episodes], ["staged", "reactive", "reactive", "staged"] * 2
        )
        self.assertEqual([(r["suite"], r["task"], r["seed"]) for r in episodes[::2]], PANELS["all"])
        subprocess.run(
            [sys.executable, str(base / "summarize_online.py"), str(manifest_path)], check=True
        )
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["counts"]["staged"]["unlaunched"], 4)
        self.assertIn("同一 benchmark 家族", (out / "report.zh-CN.md").read_text(encoding="utf-8"))

    def test_subprocess_arguments_and_failure_continuation(self):
        stub = self.root / "stub.py"
        stub.write_text(
            "import json, os, sys\n"
            "print(json.dumps([os.environ['RUA_LOCAL_ROOT'], sys.argv[1:]]))\n"
            "sys.exit(1 if 'staged' in sys.argv else 0)\n",
            encoding="utf-8",
        )
        self.manifest["settings"].update(
            max_steps=10,
            budget_s=2,
            grace_s=2,
            approach=True,
            verifier_endpoint="http://localhost:1234",
        )
        with patch.dict(os.environ):
            os.environ.pop("RUA_LOCAL_ROOT", None)
            with patch.object(run_online_matrix, "PIPELINE", stub):
                run_online_matrix.run_matrix(self.root, self.manifest)
        stored = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([e["returncode"] for e in stored["episodes"]], [1, 0])
        for entry in stored["episodes"]:
            asset_root, args = json.loads((self.root / (entry["directory"] + ".log")).read_text())
            self.assertEqual(asset_root, "D:/RUA_Local")
            self.assertEqual(
                args,
                [
                    "--mode",
                    entry["mode"],
                    "--suite",
                    "libero_10",
                    "--task",
                    "7",
                    "--seed",
                    "0",
                    "--max-steps",
                    "10",
                    "--budget-s",
                    "2",
                    "--verifier-endpoint",
                    "http://localhost:1234",
                    "--approach",
                    "--out",
                    str(self.root / entry["directory"]),
                ],
            )


if __name__ == "__main__":
    unittest.main()
