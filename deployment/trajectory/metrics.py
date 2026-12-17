import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from windows import STATES

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl, write_json  # noqa: E402

EVENTS = {"lifted", "lost_grasp", "settled"}


def window_fingerprint(window):
    data = window["input"]
    allowed = (
        "time_from_window_start_s",
        "eef_position_world_m",
        "eef_quaternion_xyzw",
        "gripper_qpos",
        "preceding_action",
    )
    canonical = dict(
        target_id=data["target_id"],
        frames=[
            {k: f[k] for k in ("pixel_sha256", "camera", "relative_time_s")} for f in data["frames"]
        ],
        robot_states=[{key: row[key] for key in allowed} for row in data["robot_states"]],
    )
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def parse_answer(value):
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict) or set(value) != {"target_id", "state", "events"}:
        raise ValueError("Expected exactly target_id/state/events")
    if not isinstance(value["target_id"], str) or not value["target_id"]:
        raise ValueError("Expected nonempty target identity")
    if value["state"] not in STATES:
        raise ValueError("Unknown state")
    events = value["events"]
    if not isinstance(events, list) or any(
        not isinstance(e, str) or e not in EVENTS for e in events
    ):
        raise ValueError("Unknown event")
    if len(set(events)) != len(events) or (value["state"] == "unknown" and events):
        raise ValueError("Duplicate event or unsupported event claim")
    return value


def evaluate(root, windows, predictions):
    expected = {w["sample_id"]: w for w in windows}
    supplied = {}
    for prediction in predictions:
        key = prediction["sample_id"]
        if key not in expected or key in supplied:
            raise ValueError("Unknown or duplicate window prediction")
        if prediction.get("input_sha256") != window_fingerprint(expected[key]):
            raise ValueError("Prediction input/geometry/window mismatch")
        supplied[key] = prediction
    confusion, event_counts, details = defaultdict(Counter), Counter(), []
    correct = valid = 0
    for key, window in expected.items():
        label = json.loads((root / window["annotation"]).read_text())["answer"]
        prediction = supplied.get(key)
        parsed, error = None, None
        if prediction is not None:
            try:
                parsed = parse_answer(prediction.get("answer"))
            except (ValueError, TypeError) as exc:
                error = f"{type(exc).__name__}: {exc}"
        valid += parsed is not None
        identity = parsed is not None and parsed["target_id"] == label["target_id"]
        state = parsed["state"] if identity else "invalid_or_missing"
        correct += state == label["state"]
        confusion[label["state"]][state] += 1
        predicted_events = set(parsed["events"]) if identity else set()
        truth_events = set(label["events"])
        for event in EVENTS:
            if event in predicted_events and event in truth_events:
                event_counts[(event, "tp")] += 1
            elif event in predicted_events:
                event_counts[(event, "fp")] += 1
            elif event in truth_events:
                event_counts[(event, "fn")] += 1
        details.append(
            dict(
                sample_id=key,
                truth=label,
                prediction=parsed,
                missing=prediction is None,
                error=error,
                identity_matches=identity,
                state_correct=state == label["state"],
            )
        )
    state_metrics = {}
    for state in STATES:
        tp = confusion[state][state]
        actual = sum(confusion[state].values())
        guessed = sum(row[state] for row in confusion.values())
        state_metrics[state] = dict(
            support=actual,
            precision=tp / guessed if guessed else None,
            recall=tp / actual if actual else None,
        )
    events = {}
    for event in sorted(EVENTS):
        tp, fp, fn = [event_counts[(event, kind)] for kind in ("tp", "fp", "fn")]
        events[event] = dict(
            tp=tp,
            fp=fp,
            fn=fn,
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn) if tp + fn else None,
        )
    count = len(expected)
    return dict(
        schema="rua.temporal.evaluation.v1",
        windows=count,
        requests=len(predictions),
        missing=count - len(supplied),
        format_valid_rate=valid / count if count else None,
        state_accuracy=correct / count if count else None,
        state_metrics=state_metrics,
        events=events,
        confusion={key: dict(value) for key, value in confusion.items()},
        details=details,
        limitations=[
            "window-level metrics, not event onset latency or independent task success",
            "overlapping windows are correlated; report trajectory counts separately",
            "teacher labels are simulator heuristics, not certified human truth",
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists")
    result = evaluate(args.manifest.parent, read_jsonl(args.manifest), read_jsonl(args.predictions))
    write_json(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k != "details"}, indent=2))


if __name__ == "__main__":
    main()
