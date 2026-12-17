import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deployment.local_rua.evaluation.model_wait_ledger import ModelWaitLedger, load_calls
from deployment.local_rua.runtime.planner_client import PlannerClient


class PlannerAccountingIntegrationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.out = Path(temporary.name)
        self.clock = 100.0
        self.client = object.__new__(PlannerClient)
        self.client.out = self.out
        self.client.ledger = ModelWaitLedger(self.out / "model_wait.jsonl", episode_id="mock")
        self.client.model = "mock-no-model-called"
        self.client.base_url = "http://127.0.0.1:1"
        self.client.key = None
        self.client.calls, self.client.max_calls, self.client.timeout_s = 0, 3, 10

    def fake_response(self, content):
        outer = self

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                outer.clock += 3.0
                return json.dumps(
                    {
                        "choices": [{"message": {"content": content}}],
                        "usage": {"prompt_tokens": 30, "completion_tokens": 4, "total_tokens": 34},
                    }
                ).encode()

        return Response()

    def test_slow_response_file_write_is_excluded_from_model_wait(self):
        original_write = Path.write_text

        def delayed_write(path, *args, **kwargs):
            result = original_write(path, *args, **kwargs)
            if path.name.endswith("_response.json"):
                self.clock += 20
            return result

        with (
            patch(
                "deployment.local_rua.runtime.planner_client.urllib.request.urlopen",
                return_value=self.fake_response('{"ok": true}'),
            ),
            patch("deployment.local_rua.runtime.planner_client.time.monotonic", lambda: self.clock),
            patch.object(Path, "write_text", delayed_write),
        ):
            result = self.client.ask("test", "mocked request")

        self.assertEqual(result, {"ok": True})
        self.assertEqual(self.clock, 123)
        summary = self.client.ledger.summary()
        self.assertEqual(summary["model_wait_s"], 3)
        self.assertEqual(summary["tokens"]["total_tokens"], 34)

    def test_invalid_answer_retains_usage_and_network_completion_time(self):
        with (
            patch(
                "deployment.local_rua.runtime.planner_client.urllib.request.urlopen",
                return_value=self.fake_response("invalid json answer"),
            ),
            patch("deployment.local_rua.runtime.planner_client.time.monotonic", lambda: self.clock),
        ):
            with self.assertRaises(ValueError):
                self.client.ask("test", "mocked malformed response")

        calls = load_calls(self.client.ledger.path)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["status"], "failed")
        self.assertEqual(calls[0]["usage"]["total_tokens"], 34)
        self.assertEqual(calls[0]["finished_s"], 103)
        self.assertTrue((self.out / "planner_001_response.json").is_file())
        self.assertTrue((self.out / "planner_001_error.json").is_file())


if __name__ == "__main__":
    unittest.main()
