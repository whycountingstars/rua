import unittest
from concurrent.futures import Future

from entity_session import EntitySession


class ControlledExecutor:
    def __init__(self):
        self.calls = []

    def submit(self, callback, instruction):
        future = Future()
        future.set_running_or_notify_cancel()
        self.calls.append((callback, instruction, future))
        return future


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.executor = ControlledExecutor()
        self.identity = "a" * 64
        self.session = EntitySession(self.identity, lambda _: None, self.executor)

    def finish(self, index, raw='{"targets":["cube"]}', identity=None):
        _, instruction, future = self.executor.calls[index]
        future.set_result(
            dict(raw=raw, instruction=instruction, model_sha256=identity or self.identity)
        )

    def test_frame_polling_does_not_wait_or_repeat_model(self):
        first = self.session.begin("goal1", "Move the cube to the tray", ["cube"])
        self.assertEqual(first["status"], "pending")
        for _ in range(100):
            self.assertEqual(self.session.poll()["status"], "pending")
            self.session.begin("goal1", "Move the cube to the tray", ["cube"])
        self.assertEqual(len(self.executor.calls), 1)
        self.finish(0)
        ready = self.session.poll()
        self.assertEqual(ready["advice"]["targets"], ["cube"])
        self.assertFalse(ready["actionable"])
        self.assertNotIn("position", ready["advice"])
        self.session.begin("goal2", "Move the cube to the tray", ["cube"])
        self.assertEqual(len(self.executor.calls), 1)

    def test_late_superseded_result_cannot_replace_current_goal(self):
        self.session.begin("old", "Move the cube to the tray", ["cube"])
        self.session.begin("new", "Move the tool to the bin", ["tool"])
        self.finish(0)
        self.assertEqual(self.session.poll()["status"], "pending")
        self.finish(1, '{"targets":["tool"]}')
        ready = self.session.poll()
        self.assertEqual(ready["goal_id"], "new")
        self.assertEqual(ready["advice"]["targets"], ["tool"])

    def test_changed_vocabulary_requeries_and_wrong_model_is_rejected(self):
        instruction = "Move the cube to the tray"
        self.session.begin("g", instruction, ["cube"])
        self.finish(0)
        self.session.poll()
        self.session.begin("g", instruction, ["cube", "tool"])
        self.finish(1, identity="b" * 64)
        self.assertEqual(self.session.poll()["status"], "error")
        self.assertIsNone(self.session.poll()["advice"])
        self.session.close()
        with self.assertRaises(ValueError):
            self.session.poll()


if __name__ == "__main__":
    unittest.main()
