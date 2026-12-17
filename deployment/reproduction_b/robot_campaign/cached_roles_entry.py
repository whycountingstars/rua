import argparse
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

SOURCE_SHA = "9abe18dc27816dd8217626f0ad0c7c1980bcdeba30a03847b24808012f81ea1f"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.bridge.resolve()))
    import measured_entry
    from cached_roles import CachedRoleAssigner
    from compile_once_entry import worker

    installed = {}
    measured_entry._WORK = args.work_root.resolve()

    def install():
        measured_entry.install_timers()
        import perception_frozen

        assigner = CachedRoleAssigner(perception_frozen, SOURCE_SHA)
        installed.update(
            module=perception_frozen, original=perception_frozen.assign_roles, assigner=assigner
        )
        perception_frozen.assign_roles = assigner

    try:
        worker(
            SimpleNamespace(
                work_root=args.work_root,
                clip_path=args.clip_path,
                device_uuid=args.device_uuid,
                seed=args.seed,
                operation="episode",
                candidate="F",
                episode_hook=install,
            )
        )
    finally:
        if installed:
            installed["module"].assign_roles = installed["original"]
            report = dict(
                scope="exact_CLIP_text_output_cache_original_policy_and_image_encoder",
                seed=args.seed,
                cache=installed["assigner"].stats,
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                original_perception_sha256=SOURCE_SHA,
            )
            (args.work_root / f"text_cache_receipt_{args.seed}.json").write_text(
                json.dumps(report, indent=2), encoding="utf-8"
            )


if __name__ == "__main__":
    main()
