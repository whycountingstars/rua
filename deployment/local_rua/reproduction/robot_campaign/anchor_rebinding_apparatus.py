import json
from pathlib import Path


def translate(task, offset_y, out, settle_seconds=0.2):
    import sapien

    if offset_y not in (-0.06, 0.0, 0.06) or settle_seconds != 0.2:
        raise ValueError("apparatus_scope_mismatch")
    actor = task.pot.actor
    before = task.pot.get_pose()
    can_before = task.can.get_pose()
    position = [float(x) for x in before.p]
    position[1] += offset_y
    actor.set_root_pose(sapien.Pose(position, before.q))
    steps_before = task.scene.steps
    for _ in range(round(settle_seconds / task.scene.dt)):
        task.scene.step()
    after = task.pot.get_pose()
    can_after = task.can.get_pose()
    row = dict(
        evaluation_only=True,
        artificial_intervention="pot_root_translation_after_first_observation",
        commanded_y=offset_y,
        pot_before=[float(x) for x in before.p],
        pot_after=[float(x) for x in after.p],
        can_before=[float(x) for x in can_before.p],
        can_after=[float(x) for x in can_after.p],
        pot_quaternion_before=[float(x) for x in before.q],
        pot_quaternion_after=[float(x) for x in after.q],
        steps_before=steps_before,
        steps_after=task.scene.steps,
        settle_seconds=settle_seconds,
        never_returned_to_policy=True,
    )
    path = Path(out) / "apparatus_evaluation_only.json"
    path.write_text(json.dumps(row, indent=2), encoding="utf-8")
