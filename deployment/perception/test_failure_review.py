import unittest

from failure_review import parse_diagnostic


class DiagnosticParsingTest(unittest.TestCase):
    def test_fence_recovery_does_not_accept_nested_or_natural_language_answers(self):
        text = (
            '{"target_id":"can","visibility":"absent","bbox_xyxy_norm":null,"anchor_xy_norm":null}'
        )
        result, parser = parse_diagnostic("```json\n" + text + "\n```")
        self.assertEqual(parser, "fence_only_diagnostic")
        self.assertEqual(result["visibility"], "absent")
        result, parser = parse_diagnostic('{"can":{"visibility":"absent"}}')
        self.assertIsNone(result)
        result, parser = parse_diagnostic("There is no can.")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
