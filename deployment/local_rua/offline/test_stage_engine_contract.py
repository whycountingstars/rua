import unittest

from deployment.local_rua.runtime.stage_engine import Check, Stage, run_plan


def placement(name, *requires):
    return Stage(name, name, ("placed",), requires)


class StageEngineContractTest(unittest.TestCase):
    def test_partial_recovery_failure_invalidates_prior_effect_checks(self):
        plan = (placement("cup"), placement("bowl", "cup"))
        placed = {"cup"}

        def check(stage, effect):
            return Check("pass" if stage.subject in placed else "fail")

        def recover(stage, failed):
            placed.remove("cup")
            raise RuntimeError("recovery stopped after collision")

        result = run_plan(plan, lambda stage: None, check, recover)

        self.assertEqual(result.status, "blocked")
        self.assertEqual(result.reason, "recovery_error")
        self.assertEqual(result.completed, ())
        self.assertEqual(result.events[-1]["active_stage_id"], "bowl")

    def test_successful_stages_never_trigger_recovery(self):
        plan = (placement("cup"), placement("bowl", "cup"))
        executed = []
        result = run_plan(
            plan,
            lambda stage: executed.append(stage.id),
            lambda stage, effect: Check("pass"),
            self.fail,
        )

        self.assertEqual(result.status, "completed")
        self.assertEqual(executed, ["cup", "bowl"])
        self.assertEqual(result.completed, ("cup", "bowl"))

    def test_unknown_prior_effect_blocks_even_when_current_effect_failed(self):
        plan = (placement("cup"), placement("bowl", "cup"))
        active = []

        def execute(stage):
            active.append(stage.id)

        def check(stage, effect):
            if active[-1] == "cup":
                return Check("pass")
            return Check("unknown" if stage.id == "cup" else "fail")

        result = run_plan(plan, execute, check, self.fail)

        self.assertEqual(result.reason, "effect_unknown")
        self.assertEqual(result.blocked_stage, "cup")
        self.assertEqual(result.completed, ())
        self.assertEqual(result.events[-1]["active_stage_id"], "bowl")

    def test_recovery_receives_only_failed_effects_then_rechecks_all_effects(self):
        plan = (Stage("cup", "cup", ("placed", "released")),)
        released = False
        checked = []
        repaired = []

        def check(stage, effect):
            checked.append(effect)
            return Check("fail" if effect == "released" and not released else "pass")

        def recover(stage, failed):
            nonlocal released
            repaired.append(tuple(failed))
            released = True

        result = run_plan(plan, lambda stage: None, check, recover)

        self.assertEqual(result.status, "completed")
        self.assertEqual(repaired, [("released",)])
        self.assertEqual(checked, ["placed", "released", "placed", "released"])

    def test_recovery_budget_is_per_stage_across_later_regressions(self):
        plan = (placement("cup"), placement("bowl", "cup"))
        placed = set()
        repaired = []

        def execute(stage):
            if stage.id == "bowl":
                placed.add("bowl")
                placed.remove("cup")

        def check(stage, effect):
            return Check("pass" if stage.subject in placed else "fail")

        def recover(stage, failed):
            repaired.append(stage.id)
            placed.add(stage.subject)

        result = run_plan(plan, execute, check, recover, max_recoveries=1)

        self.assertEqual(result.reason, "recovery_limit")
        self.assertEqual(result.blocked_stage, "cup")
        self.assertEqual(repaired, ["cup"])
        self.assertEqual(result.completed, ())

    def test_zero_recovery_budget_stops_after_first_failed_effect(self):
        result = run_plan(
            (placement("cup"),),
            lambda stage: None,
            lambda stage, effect: Check("fail"),
            self.fail,
            max_recoveries=0,
        )

        self.assertEqual(result.reason, "recovery_limit")
        self.assertFalse(any(row["event"] == "recovery_started" for row in result.events))

    def test_invalid_check_result_blocks_next_stage(self):
        executed = []
        result = run_plan(
            (placement("cup"), placement("bowl", "cup")),
            lambda stage: executed.append(stage.id),
            lambda stage, effect: True,
            self.fail,
        )

        self.assertEqual(result.reason, "check_error")
        self.assertEqual(executed, ["cup"])
        self.assertEqual(result.completed, ())


if __name__ == "__main__":
    unittest.main()
