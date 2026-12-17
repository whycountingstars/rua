import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402

SCRIPT = """
import json,sys
from transformers import AutoTokenizer
text=sys.stdin.read()
t=AutoTokenizer.from_pretrained('/home/wangxiaoyu/rua/checkpoints/coder4b',local_files_only=True)
print(json.dumps(dict(raw_text_tokens=len(t.encode(text)),images_counted=False,generation_attempted=False,configured_guard=2048)))
"""


def main():
    path = ROOT / "runs/coder_delegate_20261202_154034/delegations/001/messages.json"
    text = json.loads(path.read_text(encoding="utf-8"))[0]["content"][0]["text"]
    with node_connection("207") as node:
        stdin, stdout, stderr = node.exec_command(
            "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -c " + shlex.quote(SCRIPT), timeout=60
        )
        stdin.write(text)
        stdin.flush()
        stdin.channel.shutdown_write()
        response = stdout.read().decode()
        error = stderr.read().decode()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error)
    result = json.loads(response)
    with (ROOT / "runs/B_plan_20261203/original_prompt_tokens.json").open(
        "x", encoding="utf-8"
    ) as stream:
        stream.write(json.dumps(result, indent=2))
    print(response)


if __name__ == "__main__":
    main()
