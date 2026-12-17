import hashlib
import importlib.util
import json
import re
import runpy
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"
PACKAGE = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
MAP = PACKAGE / "benchmark/libero_suite_task_map.py"


def expressions(text):
    tokens = re.findall(r"\(|\)|[^\s()]+", re.sub(r";[^\n]*", "", text))
    cursor = 0

    def parse():
        nonlocal cursor
        token = tokens[cursor]
        cursor += 1
        if token != "(":
            return token
        result = []
        while tokens[cursor] != ")":
            result.append(parse())
        cursor += 1
        return result

    result = parse()
    if cursor != len(tokens):
        raise ValueError("Unparsed BDDL tokens")
    return result


def flatten_goals(value):
    if not value:
        return []
    if isinstance(value[0], str) and value[0].lower() in {"and", ":goal", ":init"}:
        return [goal for node in value[1:] for goal in flatten_goals(node)]
    return [value]


def inspect_task(suite, index, name):
    path = PACKAGE / "bddl_files" / suite / (name + ".bddl")
    state = PACKAGE / "init_files" / suite / (name + ".pruned_init")
    common = dict(
        suite=suite,
        task=index,
        name=name,
        bddl=str(path.relative_to(ROOT)),
        init_exists=state.exists(),
        bddl_exists=path.exists(),
    )
    if not path.exists():
        return common
    raw = path.read_bytes()
    try:
        tree = expressions(raw.decode("utf-8-sig"))
    except Exception as exc:
        return dict(
            **common,
            parse_error=f"{type(exc).__name__}: {exc}",
            bddl_sha256=hashlib.sha256(raw).hexdigest(),
        )
    tags = {node[0].lower(): node for node in tree if isinstance(node, list) and node}
    language_match = re.search(r"\(:language\s+([^\n]+)", raw.decode("utf-8-sig"))
    language = language_match.group(1).rstrip(" )\r") if language_match else ""
    goals = flatten_goals(tags.get(":goal", []))
    initial = flatten_goals(tags.get(":init", []))
    normalized_initial = {json.dumps(row).lower() for row in initial}
    unchanged = [g for g in goals if json.dumps(g).lower() in normalized_initial]
    nouns = " ".join(
        str(v)
        for node in tags.get(":objects", [])[1:]
        for v in (node if isinstance(node, list) else [node])
    )
    flags = {
        "articulation": any(
            k in language.lower() for k in ["open", "close", "turn on", "turn off"]
        ),
        "narrow_placement": any(
            k in language.lower() for k in ["compartment", "rack", "stack", "shelf"]
        ),
        "multiple_actions_language": " and " in language.lower(),
        "current_mug_or_bottle_present": bool(re.search(r"mug|bottle", nouns)),
        "true_current_part_action_required": False,
        "language_truncated": suite == "libero_study_table",
    }
    return dict(
        **common,
        language=language,
        goals=goals,
        goal_count=len(goals),
        initial_satisfied_syntactic_goals=len(unchanged),
        changed_goal_count=len(goals) - len(unchanged),
        initial=initial,
        objects=nouns,
        flags=flags,
        bddl_sha256=hashlib.sha256(raw).hexdigest(),
        init_bytes=state.stat().st_size if state.exists() else None,
    )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mapping = runpy.run_path(str(MAP))["libero_task_map"]
    suites = [
        "libero_spatial",
        "libero_object",
        "libero_goal",
        "libero_90",
        "libero_10",
        "libero_study_table",
    ]
    suites += [
        f"{base}_{variant}"
        for base in ["libero_spatial", "libero_object", "libero_goal", "libero_10"]
        for variant in ["swap", "task", "lan", "object"]
    ]
    tasks = [
        inspect_task(suite, i, name) for suite in suites for i, name in enumerate(mapping[suite])
    ]
    source = OUT / "source"
    source.mkdir(exist_ok=True)
    (source / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    catalog = dict(
        schema="task-fit-audit-v1",
        map_sha256=hashlib.sha256(MAP.read_bytes()).hexdigest(),
        suites=suites,
        tasks=tasks,
        packages={
            k: importlib.util.find_spec(k) is not None
            for k in ["robosuite", "rlbench", "mani_skill", "robocasa", "calvin_env", "sapien"]
        },
        scope="Static instruction/predicate/assets audit; no success or duration inference",
    )
    (OUT / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "tasks": len(tasks),
                "suites": len(suites),
                "bddl_missing": sum(not r["bddl_exists"] for r in tasks),
                "init_missing": sum(not r["init_exists"] for r in tasks),
                "by_suite": dict(Counter(r["suite"] for r in tasks)),
                "study": [
                    {
                        k: r[k]
                        for k in [
                            "task",
                            "language",
                            "goal_count",
                            "changed_goal_count",
                            "init_exists",
                        ]
                        if k in r
                    }
                    for r in tasks
                    if r["suite"] == "libero_study_table"
                ],
                "parse_errors": [
                    {k: r[k] for k in ["suite", "task", "parse_error"]}
                    for r in tasks
                    if "parse_error" in r
                ],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
