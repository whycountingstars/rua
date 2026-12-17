import numpy as np


def perturb_layout(env, seed):
    rng = np.random.default_rng(seed)
    sim = env.sim
    movable = {}
    for name, model in sorted(env.env.objects_dict.items()):
        if name.startswith("basket_") or not model.joints:
            continue
        qpos = np.array(sim.data.get_joint_qpos(model.joints[0]))
        if qpos.shape == (7,):
            movable[name] = (model.joints[0], qpos)
    if len(movable) < 3:
        raise ValueError("Insufficient independently movable objects")
    positions = {name: qpos[:2].copy() for name, (_, qpos) in movable.items()}
    records = []
    for name, (joint, before) in movable.items():
        others = [xy for other, xy in positions.items() if other != name]
        before_distance = min(np.linalg.norm(before[:2] - xy) for xy in others)
        minimum = min(0.10, before_distance)
        for _ in range(200):
            angle = rng.uniform(-np.pi, np.pi)
            radius = rng.uniform(0.025, 0.05)
            offset = radius * np.array([np.cos(angle), np.sin(angle)])
            xy = before[:2] + offset
            if min(np.linalg.norm(xy - other) for other in others) >= minimum:
                break
        else:
            raise ValueError("Cannot construct bounded noncloser layout")
        after = before.copy()
        after[:2] = xy
        sim.data.set_joint_qpos(joint, after)
        positions[name] = xy
        records.append(
            dict(
                target=name,
                joint=joint,
                before=before.tolist(),
                after=after.tolist(),
                horizontal_offset_m=offset.tolist(),
                minimum_center_clearance_m=minimum,
            )
        )
    sim.forward()
    return dict(
        seed=seed,
        objects=records,
        minimum_displacement_m=0.025,
        scope=(
            "Synthetic held-out layout variation within historical task families; "
            "not unseen scene-family certification"
        ),
    )
