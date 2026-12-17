import unittest

from deployment.local_rua.runtime.stage_engine import Check, Stage, run_plan


def placement(plan_id, subject, *requires):
    return Stage(plan_id, subject, ("placed",), requires)


class StageEngineTest(unittest.TestCase):
    def test_repairs_prior_object_without_repeating_other_stages(self):
        plan = (
            placement("cup", "cup"),
            placement("bowl", "bowl", "cup"),
            placement("tray", "tray", "cup", "bowl"),
        )
        placed = set()
        executed = []
        repaired = []
        events = []

        def execute(stage):
            executed.append(stage.id)
            placed.add(stage.subject)
            if stage.subject == "bowl":
                placed.remove("cup")

        def check(stage, effect):
            return Check("pass" if stage.subject in placed else "fail", {"effect": effect})

        def recover(stage, failed):
            repaired.append((stage.id, tuple(failed)))
            placed.add(stage.subject)

        result = run_plan(plan, execute, check, recover, on_event=events.append)

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.completed, ("cup", "bowl", "tray"))
        self.assertEqual(executed, ["cup", "bowl", "tray"])
        self.assertEqual(repaired, [("cup", ("placed",))])
        self.assertEqual(tuple(events), result.events)
        repaired_event = next(row for row in events if row["event"] == "recovery_finished")
        self.assertEqual(repaired_event["active_stage_id"], "bowl")

    def test_checks_prior_effect_again_after_current_stage_recovery(self):
        plan = (placement("cup", "cup"), placement("bowl", "bowl", "cup"))
        placed = set()
        repaired = []

        def execute(stage):
            if stage.subject == "cup":
                placed.add("cup")

        def check(stage, effect):
            return Check("pass" if stage.subject in placed else "fail")

        def recover(stage, failed):
            repaired.append(stage.subject)
            placed.add(stage.subject)
            if stage.subject == "bowl":
                placed.remove("cup")

        result = run_plan(plan, execute, check, recover)

        self.assertEqual(result.status, "completed")
        self.assertEqual(repaired, ["bowl", "cup"])

    def test_unknown_stops_and_prevents_destructive_guess(self):
        plan = (placement("cup", "cup"), placement("bowl", "bowl", "cup"))
        calls = []

        def check(stage, effect):
            return Check("unknown", {"reason": "occluded"})

        result = run_plan(plan, lambda stage: calls.append(stage.id), check, self.fail)

        self.assertEqual(result.status, "blocked")
        self.assertEqual(result.reason, "effect_unknown")
        self.assertEqual(result.blocked_stage, "cup")
        self.assertEqual(result.completed, ())
        self.assertEqual(calls, ["cup"])

    def test_recovery_limit_leaves_verified_completed_stages(self):
        plan = (placement("cup", "cup"), placement("bowl", "bowl", "cup"))
        attempts = []

        def check(stage, effect):
            return Check("pass" if stage.id == "cup" else "fail")

        def recover(stage, failed):
            attempts.append(stage.id)

        result = run_plan(plan, lambda stage: None, check, recover, max_recoveries=2)

        self.assertEqual(result.status, "blocked")
        self.assertEqual(result.reason, "recovery_limit")
        self.assertEqual(result.completed, ("cup",))
        self.assertEqual(attempts, ["bowl", "bowl"])

    def test_invalid_dependency_is_rejected_before_actuation(self):
        plan = (placement("cup", "cup", "bowl"), placement("bowl", "bowl"))

        with self.assertRaisesRegex(ValueError, "requires earlier stages"):
            run_plan(plan, self.fail, self.fail, self.fail)

    def test_callback_failure_cannot_combine_old_checks_with_partial_motion(self):
        plan = (placement("cup", "cup"), placement("bowl", "bowl", "cup"))

        def execute(stage):
            if stage.id == "bowl":
                raise RuntimeError("action budget exceeded")

        result = run_plan(plan, execute, lambda stage, effect: Check("pass"), self.fail)

        self.assertEqual(result.status, "blocked")
        self.assertEqual(result.reason, "execution_error")
        self.assertEqual(result.blocked_stage, "bowl")
        self.assertEqual(result.completed, ())
        self.assertIn("action budget exceeded", result.events[-1]["error"])


if __name__ == "__main__":
    unittest.main()
