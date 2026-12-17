"""Summarize large rollout logs without printing images or credentials."""

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    runs = sorted((ROOT / "runs").glob("planner_*")) + sorted((ROOT / "runs").glob("episode_*"))
    if runs:
        run = max(runs, key=lambda p: p.stat().st_mtime)
        print("RUN", run.name)
        for name in (
            "result.json",
            "codex_events.jsonl",
            "codex_stderr.txt",
            "env_server.log",
            "tool_turns.json",
        ):
            path = run / name
            if not path.is_file():
                continue
            print(name, "bytes", path.stat().st_size)
            if name == "result.json":
                result = json.loads(path.read_text(encoding="utf-8"))
                print(
                    json.dumps(
                        {
                            k: result.get(k)
                            for k in (
                                "status",
                                "error",
                                "calls",
                                "env_steps",
                                "finish",
                                "environment_success",
                                "generation",
                            )
                        },
                        ensure_ascii=False,
                    )
                )
            elif name.endswith(".jsonl"):
                for raw in path.read_bytes().splitlines()[-12:]:
                    try:
                        event = json.loads(raw)
                    except ValueError:
                        continue
                    item = event.get("item") or {}
                    print(
                        {
                            k: v
                            for k, v in {
                                "type": event.get("type"),
                                "item_type": item.get("type"),
                                "tool": item.get("tool"),
                                "status": item.get("status"),
                                "message": event.get("message"),
                            }.items()
                            if v is not None
                        }
                    )
            elif name.endswith(".txt") or name.endswith(".log"):
                print(path.read_bytes()[-2200:].decode("utf-8", errors="replace"))
    db = ROOT / "deployment/codex/logs_2.sqlite"
    if db.is_file():
        connection = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        print("DB_SCHEMA", connection.execute("pragma table_info(logs)").fetchall())


if __name__ == "__main__":
    main()
