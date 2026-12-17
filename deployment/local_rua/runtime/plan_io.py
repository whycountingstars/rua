import json
from pathlib import Path

from stage_engine import Stage


def load_plan(path, supported_subjects, supported_effects):
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if document.get("schema") != "rua.stage_plan.v1":
        raise ValueError("Unsupported plan schema")
    rows = document.get("stages")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Plan requires a nonempty stage list")
    stages, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "subject", "effects", "requires"}:
            raise ValueError("Unexpected stage fields")
        if not isinstance(row["effects"], list) or not isinstance(row["requires"], list):
            raise ValueError("Effects and dependencies must be lists")
        stage = Stage(row["id"], row["subject"], tuple(row["effects"]), tuple(row["requires"]))
        if stage.subject not in supported_subjects:
            raise ValueError(f"Unsupported manipulation subject: {stage.subject}")
        if unsupported := set(stage.effects) - set(supported_effects):
            raise ValueError(f"Unsupported effects: {sorted(unsupported)}")
        if stage.id in seen or set(stage.requires) - seen:
            raise ValueError("Duplicate stage or invalid dependency order")
        seen.add(stage.id)
        stages.append(stage)
    return tuple(stages), document
