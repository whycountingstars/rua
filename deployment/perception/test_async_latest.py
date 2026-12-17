import threading
import time
import unittest

from async_latest import Frame, LatestFrameWorker


class LatestFrameTest(unittest.TestCase):
    def frame(self, index, timestamp=None):
        return Frame(
            "episode",
            "agentview",
            index,
            time.monotonic() if timestamp is None else timestamp,
            f"pixels{index}",
            "can",
            None,
        )

    def test_overload_drops_backlog_and_retains_actual_frame(self):
        entered, release = threading.Event(), threading.Event()
        seen = []

        def infer(frame):
            seen.append(frame.frame_id)
            if frame.frame_id == 0:
                entered.set()
                if not release.wait(2):
                    raise RuntimeError("test inference stuck")
            return dict(
                target_id=frame.target_id,
                pixel_sha256=frame.pixel_sha256,
                visibility="visible",
                identity_verified=False,
            )

        worker = LatestFrameWorker(infer, max_age_s=3)
        try:
            worker.submit(self.frame(0))
            self.assertTrue(entered.wait(1))
            for index in range(1, 20):
                worker.submit(self.frame(index))
            release.set()
            with worker.condition:
                self.assertTrue(
                    worker.condition.wait_for(lambda: worker.counts["completed"] == 2, 2)
                )
            self.assertEqual(seen, [0, 19])
            row = worker.snapshot()
            self.assertEqual(row["frame_id"], 19)
            self.assertFalse(row["actionable"])
            self.assertEqual(worker.counts["dropped_pending"], 18)
        finally:
            release.set()
            self.assertTrue(worker.close())

    def test_stale_and_cross_frame_results_are_never_relabelled_fresh(self):
        worker = LatestFrameWorker(
            lambda f: dict(target_id="can", pixel_sha256="wrong"), max_age_s=0.1
        )
        try:
            worker.submit(self.frame(0))
            with worker.condition:
                self.assertTrue(worker.condition.wait_for(lambda: worker.error is not None, 1))
            self.assertEqual(worker.snapshot()["status"], "unknown")
        finally:
            worker.close()
        worker = LatestFrameWorker(
            lambda f: dict(target_id="can", pixel_sha256=f.pixel_sha256), max_age_s=0.1
        )
        try:
            worker.submit(self.frame(0, time.monotonic() - 1))
            deadline = time.monotonic() + 1
            while worker.counts["rejected_stale"] == 0 and time.monotonic() < deadline:
                time.sleep(0.001)
            self.assertEqual(worker.snapshot()["status"], "unknown")
            self.assertEqual(worker.counts["rejected_stale"], 1)
            with self.assertRaises(ValueError):
                worker.submit(self.frame(0))
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main()
