import unittest

from labels import TemporalLabeller
from labels_v2 import ReviewedTemporalLabeller
from test_labels import truth


class ReviewedLabelsTest(unittest.TestCase):
    def acquired(self, model):
        for i in range(8):
            model.update(truth(i))
        for i in range(8, 14):
            model.update(truth(i, height=0.13, contact=True, support=False))

    def test_old_version_reacquires_before_contact_duration_but_v2_refuses(self):
        old, new = TemporalLabeller(), ReviewedTemporalLabeller()
        for model in (old, new):
            self.acquired(model)
            for i in range(14, 16):
                model.update(truth(i, height=0.13, support=False))
        transient = truth(16, height=0.13, contact=True, support=False)
        self.assertEqual(old.update(transient)["state"], "held")
        self.assertEqual(new.update(transient)["state"], "unknown")
        for i in range(17, 21):
            result = new.update(truth(i, height=0.13, contact=True, support=False))
        self.assertEqual(result["state"], "held")

    def test_long_unexplained_contact_gap_expires_confirmation_without_fake_drop(self):
        model = ReviewedTemporalLabeller()
        self.acquired(model)
        for i in range(14, 24):
            result = model.update(truth(i, height=0.13, support=False))
            self.assertNotIn("lost_grasp", result["events"])
        self.assertFalse(result["evidence"]["active_held"])
        transient = model.update(truth(24, height=0.13, contact=True, support=False))
        self.assertNotEqual(transient["state"], "held")
        resumed = []
        for i in range(25, 30):
            result = model.update(truth(i, height=0.13, contact=True, support=False))
            resumed.extend(result["events"])
        self.assertEqual(result["state"], "held")
        self.assertNotIn("lifted", resumed)

    def test_original_genuine_lift_loss_and_settle_remain_detected(self):
        model = ReviewedTemporalLabeller()
        self.acquired(model)
        events = []
        for i in range(14, 20):
            result = model.update(truth(i, height=0.08, relative=[0, 0, -0.12], support=False))
            events.extend(result["events"])
        self.assertEqual(events.count("lost_grasp"), 1)
        for i in range(20, 31):
            result = model.update(truth(i, relative=[0, 0, -0.16]))
            events.extend(result["events"])
        self.assertEqual(result["state"], "settled")
        self.assertEqual(events.count("settled"), 1)


if __name__ == "__main__":
    unittest.main()
