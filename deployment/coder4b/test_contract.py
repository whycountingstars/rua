"""Boundary tests for untrusted model selections, tool parsing and frame geometry."""

import json
import unittest

import numpy as np
from observation import FrameKey, inverse_rotate_xyzw, receipt, validate_selection
from protocol import parse_reply


class ContractTest(unittest.TestCase):
    def test_rotation_is_inverse(self):
        # 90deg about z: world +y is EEF +x.
        np.testing.assert_allclose(
            inverse_rotate_xyzw([0, 1, 0], [0, 0, 2**-0.5, 2**-0.5]), [1, 0, 0], atol=1e-8
        )

    def test_frame_binding_and_finite_depth(self):
        selection = dict(
            target_id="can",
            visibility="visible",
            bbox_xyxy_norm=[0, 0, 1, 1],
            anchor_xy_norm=[0.5, 0.5],
        )
        frame = FrameKey("episode-a", 0, "agentview")
        points = np.ones((3, 3, 3))
        with self.assertRaises(ValueError):
            receipt(
                selection,
                frame,
                points,
                [0, 0, 0],
                [0, 0, 0, 1],
                current_frame=FrameKey("episode-a", 1, "agentview"),
            )
        points[1, 1] = np.nan
        result = receipt(selection, frame, points, [0, 0, 0], [0, 0, 0, 1], current_frame=frame)
        self.assertIsNone(result["surface_point"])
        self.assertEqual(result["task_complete"], "unknown")

    def test_no_silent_clipping_or_xyz_from_model(self):
        invalid = dict(
            target_id="can",
            visibility="visible",
            bbox_xyxy_norm=[0, 0, 1, 1],
            anchor_xy_norm=[1.1, 0.5],
        )
        with self.assertRaises(ValueError):
            validate_selection(invalid)
        invalid.update(anchor_xy_norm=[0.5, 0.5], xyz=[1, 2, 3])
        with self.assertRaises(ValueError):
            validate_selection(invalid)

    def test_tool_roundtrip_and_no_partial_actions(self):
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "python",
                    "parameters": {
                        "type": "object",
                        "properties": {"code": {"type": "string"}},
                        "required": ["code"],
                        "additionalProperties": False,
                    },
                },
            }
        ]
        raw = (
            '<tool_call>\n<function=python>\n<parameter=code>\nprint("a<b")\n'
            "</parameter>\n</function>\n</tool_call>"
        )
        msg, reason = parse_reply(raw, tools)
        self.assertEqual(
            json.loads(msg["tool_calls"][0]["function"]["arguments"]), {"code": 'print("a<b")'}
        )
        self.assertEqual(reason, "tool_calls")
        msg, reason = parse_reply(raw[:-8], tools, truncated=True)
        self.assertNotIn("tool_calls", msg)
        with self.assertRaises(ValueError):
            parse_reply(raw.replace("function=python", "function=unknown"), tools)


if __name__ == "__main__":
    unittest.main()
