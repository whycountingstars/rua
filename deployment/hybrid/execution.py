import numpy as np


def consume_chunk(actions, step, can_execute):
    actions = np.asarray(actions)
    if actions.ndim != 2 or actions.shape[1] != 7 or not np.isfinite(actions).all():
        raise ValueError("Invalid VLA chunk")
    count = 0
    for action in actions:
        if not can_execute():
            return dict(
                executed_actions=count,
                discarded_actions=len(actions) - count,
                execution_stopped=True,
            )
        step(action)
        count += 1
    return dict(executed_actions=count, discarded_actions=0, execution_stopped=False)
