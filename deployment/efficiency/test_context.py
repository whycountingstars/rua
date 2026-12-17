import copy
import json
import unittest

from context import bounded_history


class ContextTest(unittest.TestCase):
    def test_prunes_old_images_preserves_tool_pairs_errors_and_current_image(self):
        initial = dict(
            role="user",
            content=[
                dict(type="text", text="task"),
                dict(type="image_url", image_url={"url": "old"}),
            ],
        )
        messages = [initial]
        for index in range(4):
            key = str(index)
            messages.append(
                dict(
                    role="assistant",
                    tool_calls=[
                        dict(
                            id=key,
                            function=dict(
                                name="python", arguments=json.dumps(dict(code=f"v{index}={index}"))
                            ),
                        )
                    ],
                )
            )
            messages.append(
                dict(
                    role="tool",
                    tool_call_id=key,
                    content=json.dumps(
                        dict(
                            state={"step": index},
                            exception="partial failure" if index == 0 else None,
                            stdout=f"value {index}",
                        )
                    ),
                )
            )
            messages.append(
                dict(
                    role="user",
                    content=[
                        dict(type="text", text=f"frame {index}"),
                        dict(type="image_url", image_url={"url": f"image {index}"}),
                    ],
                )
            )
        body = dict(messages=messages, tools=[{"name": "python"}])
        before = copy.deepcopy(body)
        result = bounded_history(body)
        self.assertEqual(body, before)
        self.assertEqual(result["tools"], body["tools"])
        parts = [
            p
            for r in result["messages"]
            if isinstance(r.get("content"), list)
            for p in r["content"]
            if p.get("type") == "image_url"
        ]
        self.assertEqual([p["image_url"]["url"] for p in parts], ["image 3"])
        self.assertIn("partial failure", str(result))
        self.assertIn("v0=0", str(result))
        calls = {c["id"] for r in result["messages"] for c in r.get("tool_calls", [])}
        self.assertTrue(
            all(r["tool_call_id"] in calls for r in result["messages"] if r["role"] == "tool")
        )


if __name__ == "__main__":
    unittest.main()
