import json
import unittest

import httpx
from experiment import request


class FailureAccounting(unittest.TestCase):
    def test_oom_and_network_are_not_zero_cost_success(self):
        def oom(req):
            return httpx.Response(500, json={"error": "CUDA out of memory"}, request=req)

        def network(req):
            raise httpx.ReadTimeout("reply lost after submission", request=req)

        for handler, expected in [(oom, "oom"), (network, "timeout")]:
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                result = request(client, {"messages": []}, {"sample_id": "fixed"})
            self.assertEqual(result["error_category"], expected)
            self.assertIsNone(result["usage"])
            self.assertIn("latency_s", result)
            self.assertNotIn("selection", result)

    def test_response_provenance_survives_format_failure(self):
        def bad(req):
            return httpx.Response(200, json={"usage": {"prompt_tokens": 12}}, request=req)

        with httpx.Client(transport=httpx.MockTransport(bad)) as client:
            result = request(client, {}, dict(sample_id="fixed", pixel_sha256="digest"))
        self.assertEqual(result["sample_id"], "fixed")
        self.assertEqual(result["pixel_sha256"], "digest")
        self.assertEqual(result["usage"]["prompt_tokens"], 12)
        self.assertIn("error", result)
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()
