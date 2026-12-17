import argparse
import json
import math
import threading
import uuid
from collections import Counter
from pathlib import Path

COMPONENTS = ("planner", "vision", "semantic", "vla")
TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cached_input_tokens",
    "reasoning_tokens",
    "total_tokens",
)
SCHEMA = "rua.model_wait.v1"


def _seconds(value, name):
    if value is not None and (
        type(value) not in (int, float) or not math.isfinite(value) or value < 0
    ):
        raise ValueError(f"{name} must be finite and nonnegative")
    return value


def _union_seconds(intervals):
    total = end = 0.0
    for left, right in sorted(intervals):
        total += max(0.0, right - max(left, end))
        end = max(end, right)
    return total


class ModelWaitLedger:
    def __init__(self, path, *, episode_id):
        if not isinstance(episode_id, str) or not episode_id.strip():
            raise ValueError("An episode ID is required")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.episode_id = episode_id
        self._lock = threading.Lock()
        self.path.touch()

    def record_call(
        self,
        component,
        *,
        submitted_s,
        finished_s,
        blocking_intervals_s=None,
        usage=None,
        status="ok",
        model=None,
        started_s=None,
        consumed_s=None,
        server_inference_s=None,
        usage_applicable=True,
        request_id=None,
    ):
        if component not in COMPONENTS:
            raise ValueError(f"Unknown model component: {component}")
        if not isinstance(status, str) or not status.strip():
            raise ValueError("A call status is required")
        if type(usage_applicable) is not bool:
            raise ValueError("usage_applicable must be boolean")
        if request_id is not None and (not isinstance(request_id, str) or not request_id.strip()):
            raise ValueError("A supplied request ID must be a nonempty string")
        if usage is not None and not isinstance(usage, dict):
            raise ValueError("Usage must be a normalized token mapping")
        submitted_s = _seconds(submitted_s, "submitted_s")
        finished_s = _seconds(finished_s, "finished_s")
        started_s = _seconds(started_s, "started_s")
        consumed_s = _seconds(consumed_s, "consumed_s")
        server_inference_s = _seconds(server_inference_s, "server_inference_s")
        if submitted_s is None or finished_s is None or submitted_s > finished_s:
            raise ValueError("Call requires ordered submit and finish times")
        if started_s is not None and not submitted_s <= started_s <= finished_s:
            raise ValueError("Client-observed start must lie within the call interval")
        if consumed_s is not None and consumed_s < finished_s:
            raise ValueError("Consumption must follow request completion")
        intervals = None
        if blocking_intervals_s is not None:
            intervals = []
            for left, right in blocking_intervals_s:
                _seconds(left, "blocking interval start")
                _seconds(right, "blocking interval end")
                if left is None or right is None or not submitted_s <= left <= right <= finished_s:
                    raise ValueError("Blocking intervals must lie within the request interval")
                intervals.append([left, right])
        token_usage = None
        if usage is not None:
            if not usage_applicable:
                raise ValueError("Token usage supplied for an inapplicable call")
            token_usage = {}
            for key in TOKEN_FIELDS:
                count = usage.get(key)
                if count is not None and (type(count) is not int or count < 0):
                    raise ValueError(f"Invalid token count for {key}")
                token_usage[key] = count
            if token_usage["total_tokens"] is None:
                input_tokens = token_usage["input_tokens"]
                output_tokens = token_usage["output_tokens"]
                if input_tokens is not None and output_tokens is not None:
                    token_usage["total_tokens"] = input_tokens + output_tokens
                    token_usage["total_source"] = "input_plus_output"
            else:
                token_usage["total_source"] = "reported"

        row = dict(
            schema=SCHEMA,
            episode_id=self.episode_id,
            request_id=request_id or uuid.uuid4().hex,
            component=component,
            model=model,
            status=status,
            submitted_s=submitted_s,
            started_s=started_s,
            finished_s=finished_s,
            consumed_s=consumed_s,
            blocking_intervals_s=intervals,
            server_inference_s=server_inference_s,
            usage_applicable=bool(usage_applicable),
            usage=token_usage,
        )
        line = json.dumps(row, allow_nan=False, ensure_ascii=False) + "\n"
        with self._lock:
            previous = load_calls(self.path)
            if any(
                item["episode_id"] == self.episode_id and item["request_id"] == row["request_id"]
                for item in previous
            ):
                raise ValueError("Duplicate request ID inside an episode")
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        return row

    def summary(self):
        with self._lock:
            rows = load_calls(self.path)
        return summarize_calls(row for row in rows if row["episode_id"] == self.episode_id)


def load_calls(path):
    with Path(path).open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    if any(row.get("schema") != SCHEMA for row in rows):
        raise ValueError("Unexpected call record schema")
    return rows


def _summary(rows):
    rpc_seconds = sum(row["finished_s"] - row["submitted_s"] for row in rows)
    server_times = [row["server_inference_s"] for row in rows]
    wait_intervals = [interval for row in rows for interval in (row["blocking_intervals_s"] or [])]
    wait_seconds = _union_seconds(wait_intervals)
    unknown_wait = sum(row["blocking_intervals_s"] is None for row in rows)
    token_rows = [(row["usage"] or {}) for row in rows if row["usage_applicable"]]
    known_token_sums = {
        field: sum(usage.get(field) or 0 for usage in token_rows) for field in TOKEN_FIELDS
    }
    unknown_token_calls = {
        field: sum(usage.get(field) is None for usage in token_rows) for field in TOKEN_FIELDS
    }
    return dict(
        calls=len(rows),
        status_counts=dict(Counter(row["status"] for row in rows)),
        client_call_sum_s=rpc_seconds,
        client_call_union_s=_union_seconds((row["submitted_s"], row["finished_s"]) for row in rows),
        model_wait_s=wait_seconds if not unknown_wait else None,
        known_model_wait_s=wait_seconds,
        unknown_model_wait_calls=unknown_wait,
        known_server_inference_sum_s=sum(value for value in server_times if value is not None),
        unknown_server_inference_calls=server_times.count(None),
        token_usage_calls=len(token_rows),
        token_usage_not_applicable_calls=len(rows) - len(token_rows),
        tokens={
            field: known_token_sums[field] if not unknown_token_calls[field] else None
            for field in TOKEN_FIELDS
        },
        known_token_sums=known_token_sums,
        unknown_token_calls=unknown_token_calls,
    )


def summarize_calls(rows):
    rows = list(rows)
    if len({row["episode_id"] for row in rows}) > 1:
        raise ValueError("Summarize one episode at a time")
    identities = [row["request_id"] for row in rows]
    if len(set(identities)) != len(identities):
        raise ValueError("Duplicate request IDs inside an episode")
    summary = _summary(rows)
    summary["components"] = {
        component: _summary([row for row in rows if row["component"] == component])
        for component in COMPONENTS
    }
    return summary


def main():
    parser = argparse.ArgumentParser(description="Summarize per-episode model wait and token usage")
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    rows = load_calls(args.ledger)
    episodes = sorted({row["episode_id"] for row in rows})
    print(
        json.dumps(
            {
                episode: summarize_calls(row for row in rows if row["episode_id"] == episode)
                for episode in episodes
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
