CONTRACT = """Control the local LIBERO simulation with python(code) and finish(status,summary).
Python cells persist variables. robo, np, math are available; do not use private attributes,
external files, hidden simulator state, or historical runs. Ground positions in this run's
RGB and same-frame depth. SAM3/segment and VLA are unavailable. Both cameras are 1024x1024;
pixels are (row,col), origin top left. Depth returns visible surface, not object centre.
Batch independent reads/calculations in one cell. Observe after meaningful motion; call
robo.show('agentview') or robo.show('wrist') when visual feedback is needed. A closed claw
does not prove holding. Check motion outcomes and images, do not infer success from text.
Stop and finish when terminated; truncated means action budget exhausted.
Aim for <=6 purposeful cells: obtain source/receiver geometry and approach in one cell,
then inspect the wrist, refine/descend/close/lift in one cell and inspect the lifted target.
Do not send a separate cell just to re-show the unchanged initial RGB already attached.
For a side grasp the visible object top is ABOVE the jaw contact height: estimate the
object's vertical extent from same-frame geometry and descend to its side, not above its top.
Sample a small top-surface region with a measured z band; side pixels bias object xy.
Refine with wrist only when it agrees within a few cm with global RGB/depth identity.
robo.OPEN=-1, robo.CLOSE=+1. Grip opening near zero suggests empty; it is not proof alone.

robo.state(step=-1): State(step,eef_pos,eef_quat,gripper_opening,terminated,truncated).
robo.back_project(row,col,camera='agentview',resolution='high',step=-1): .world_xyz.
robo.region_center(row_range,col_range,camera='agentview',resolution='high',
 z_min=None,z_max=None,step=-1): .center_xyz, .median_xyz, .n_valid.
robo.image(camera='agentview',resolution='high',step=-1): RGB uint8 numpy array.
robo.world_map(camera='agentview',resolution='high',step=-1): HxWx3 world surface map.
robo.move_to(xyz,gripper=-1,tol=.012,step_clip=.025,max_steps=80):
 .reached,.final_eef_pos,.final_dist_m,.steps_used,.terminated,.truncated.
 One planar move <=.30m; split longer travel. gripper=-1 open,+1 closed. World metres.
robo.set_gripper(gripper,steps=5); robo.release(max_steps=20).
robo.rotate_wrist(target_yaw=None,delta_yaw=None,gripper=1,max_steps=40).
robo.rotate_pitch(target_pitch=None,delta_pitch=None,gripper=1,max_steps=40).
robo.done: native task predicate (not a model assessment).
Use approach/descent/close/lift/carry/lower/release with adequate simulator budget.
Use conservative motion around clutter, inspect target after grasp and placement.
Never move after episode termination. Finish honestly if stuck.
"""


def compact_prompt(card):
    return CONTRACT + "\n" + card.render()
