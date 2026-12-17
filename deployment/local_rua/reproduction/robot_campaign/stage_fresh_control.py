import argparse
from pathlib import Path

from campaign_stage import stage_job
from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    args = parser.parse_args()
    delivery = args.delivery.resolve()
    stage_job(
        delivery, "fresh_control", 1, all_files=False, remote_code=REMOTE_CODE,
        connect=node_connection, execute=run,
    )


if __name__ == "__main__":
    main()
