import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="207")
    parser.add_argument("--push", type=Path, nargs="*", default=[])
    parser.add_argument("--script", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    uploaded = []
    with node_connection(args.node) as client:
        if args.push:
            with client.open_sftp() as sftp:
                for source in args.push:
                    destination = REMOTE_CODE + "/" + source.name
                    sftp.put(str(source), destination)
                    uploaded.append(dict(source=str(source), destination=destination))
        receipt = run(client, "bash -s", args.script.read_text("utf-8"))
    receipt["uploaded"] = uploaded
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    raise SystemExit(receipt["returncode"])


if __name__ == "__main__":
    main()
