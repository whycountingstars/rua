from pathlib import Path


def main():
    directory = Path(__file__).resolve().parent
    source = (directory / "probe_fast_original_sim.sh").read_text("utf-8")
    before = source.index(" for cam in ['agentview','wrist']:")
    after = source.index(" report['status_before_step']", before)
    source = (
        source[:before]
        + """ observation=sim.observe()
 report['observation_keys']=list(observation)
 for cam in ['agentview','wrist']:
  for key in ['images','depth','robot']:
   value=observation[key][cam]
   report[cam+'_'+key]={'shape':list(value.shape),'dtype':str(value.dtype),'finite':bool(np.isfinite(value).all()),'sha256':hashlib.sha256(value.tobytes()).hexdigest()}
   if key=='images':Image.fromarray(value).save(out/(cam+'_rgb.png'))
  np.savez_compressed(out/(cam+'_depth_robot.npz'),depth=observation['depth'][cam],robot=observation['robot'][cam])
"""
        + source[after:]
    )
    source = source.replace("fast_original_sim_probe_v1", "fast_original_sim_probe_v2")
    source = source.replace(
        'export PYTHONPATH="$RC_OUT/fast_official_source/harness/src:',
        'export PYTHONPATH="$RC_OUT/fast_sim_overlay_v1:$RC_OUT/fast_official_source/harness/src:',
    )
    source = source.replace(
        "RC_UUID=GPU-",
        """while [ ! -f "$RC_OUT/fast_sim_overlay_build_v1.json" ]; do sleep 10; done
python3 - "$RC_OUT/fast_sim_overlay_build_v1.json" <<'PY'
import json,sys
if json.load(open(sys.argv[1]))['status']!='passed':raise RuntimeError('overlay_build_not_passed')
PY
RC_UUID=GPU-""",
        1,
    )
    project = directory.parents[3]
    (project / "runs/A_robot_campaign_20261212_v1/probe_fast_original_sim_v2.sh").write_text(
        source, encoding="utf-8", newline="\n"
    )
    remote = "/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212"
    stage = f'''set -euo pipefail
RC_OUT={remote}
cat > "$RC_OUT/probe_fast_original_sim_v2.sh" <<'RUA_SIM_PROBE'
{source}
RUA_SIM_PROBE
tmux new-session -d -s rua-fast-sim-probe-20261212 \\
 "bash '$RC_OUT/probe_fast_original_sim_v2.sh' > '$RC_OUT/fast_original_sim_probe_v2.log' 2>&1"
'''
    (project / "runs/A_robot_campaign_20261212_v1/stage_fast_original_sim_v2.sh").write_text(
        stage, encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
