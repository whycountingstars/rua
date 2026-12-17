import unittest

from package10_pairs import paired


class PairTests(unittest.TestCase):
    def test_gains_do_not_hide_losses(self):
        labels = [
            dict(packet_id="a", targets=["blue_and_white_mug"]),
            dict(packet_id="b", targets=[]),
        ]
        rows = [
            dict(
                packet_id="a",
                condition="baseline",
                raw='{"targets":["blue_mug"]}',
                latency_s=1,
                body_sha256="same",
            ),
            dict(
                packet_id="a",
                condition="adapter",
                raw='{"targets":["blue_and_white_mug"]}',
                latency_s=0.5,
                body_sha256="same",
            ),
            dict(
                packet_id="b",
                condition="baseline",
                raw='{"targets":[]}',
                latency_s=1,
                body_sha256="other",
            ),
            dict(
                packet_id="b",
                condition="adapter",
                raw='{"targets":["cup"]}',
                latency_s=0.5,
                body_sha256="changed",
            ),
        ]
        result = paired(labels, rows)
        self.assertEqual(result["transitions"]["baseline_False_adapter_True"], 1)
        self.assertEqual(result["transitions"]["baseline_True_adapter_False"], 1)
        self.assertEqual(result["body_hash_mismatches"], ["b"])
        self.assertEqual(result["per_capability"]["compound_color"]["adapter"], 1)
        self.assertFalse(result["deployed"])


if __name__ == "__main__":
    unittest.main()
