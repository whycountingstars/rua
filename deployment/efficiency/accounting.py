import math
from collections import Counter


def normalize_usage(usage):
    if not isinstance(usage, dict):
        return None
    aliases = (
        ("input_tokens", "prompt_tokens", "prompt"),
        ("output_tokens", "completion_tokens", "completion"),
    )
    values = [next((usage[k] for k in keys if k in usage), None) for keys in aliases]
    if any(type(v) is not int or v < 0 for v in values):
        return None
    incoming, outgoing = values
    cached = usage.get("cached_input_tokens", usage.get("cached"))
    if cached is None:
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
    if type(cached) is not int or not 0 <= cached <= incoming:
        return None
    total = usage.get("total_tokens", incoming + outgoing)
    if type(total) is not int or total < incoming + outgoing:
        return None
    return dict(
        input_tokens=incoming,
        output_tokens=outgoing,
        cached_input_tokens=cached,
        total_tokens=total,
        provider_extra_tokens=total - incoming - outgoing,
        uncached_input_tokens=incoming - cached,
    )


def summarize_attempts(attempts):
    ids = [r["attempt_id"] for r in attempts]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate request attempt; do not double count aggregate and events")
    totals = Counter()
    unknown, models = [], {}
    for row in attempts:
        usage = normalize_usage(row.get("usage"))
        if usage is None:
            unknown.append(row["attempt_id"])
            continue
        totals.update(usage)
        group = models.setdefault(row["model"], Counter())
        group.update(usage)
        group.update(attempts=1)
    return dict(
        attempts=len(attempts),
        usage_complete=not unknown and bool(attempts),
        unknown_usage_attempts=unknown,
        known_tokens=dict(totals),
        models={key: dict(value) for key, value in models.items()},
        total_tokens=None if unknown or not attempts else totals["total_tokens"],
    )


def paired_acceptance(baseline, candidate, ratio_target=0.1):
    if not 0 < ratio_target <= 1:
        raise ValueError("Invalid token ratio target")

    def index(rows):
        result = {}
        for row in rows:
            key = tuple(row[k] for k in ("suite", "task", "seed", "max_episode_steps"))
            if key in result:
                raise ValueError("Duplicate paired task")
            result[key] = row
        return result

    left, right = index(baseline), index(candidate)
    matched = set(left) == set(right) and bool(left)
    if not matched:
        return dict(accepted=False, paired=False, reason="Unmatched task/seed/action budgets")
    complete = all(r["accounting"]["usage_complete"] for r in baseline + candidate)
    successes_known = all(type(r.get("environment_success")) is bool for r in baseline + candidate)
    tokens = (
        [sum(r["accounting"]["total_tokens"] for r in rows) for rows in (baseline, candidate)]
        if complete
        else None
    )
    ratio = tokens[1] / tokens[0] if tokens and tokens[0] else None
    rates = [
        sum(r.get("environment_success") is True for r in rows) / len(rows)
        for rows in (baseline, candidate)
    ]
    regressions = sum(
        left[k].get("environment_success") is True
        and right[k].get("environment_success") is not True
        for k in left
    )
    token_pass = ratio is not None and math.isfinite(ratio) and ratio <= ratio_target
    success_pass = successes_known and rates[1] > rates[0] and regressions == 0
    request_audit_complete = all(
        r.get("internal_retry_audit_complete") is True for r in baseline + candidate
    )
    image_pairs_match = all(
        bool(left[k].get("initial_images"))
        and left[k].get("initial_images") == right[k].get("initial_images")
        for k in left
    )
    decision_budgets_match = all(
        left[k].get("max_turns") == right[k].get("max_turns") for k in left
    )
    return dict(
        accepted=(
            token_pass
            and success_pass
            and request_audit_complete
            and image_pairs_match
            and decision_budgets_match
        ),
        request_audit_complete=request_audit_complete,
        initial_images_match=image_pairs_match,
        decision_budgets_match=decision_budgets_match,
        paired=True,
        pairs=len(left),
        usage_complete=complete,
        token_ratio=ratio,
        ratio_target=ratio_target,
        token_target_met=token_pass,
        baseline_success_rate=rates[0],
        candidate_success_rate=rates[1],
        successful_pairs_regressed=regressions,
        success_improved_without_pair_regression=success_pass,
        stage1_tokens_and_observed_success_preserved=(
            token_pass
            and successes_known
            and regressions == 0
            and rates[1] >= rates[0]
            and request_audit_complete
            and image_pairs_match
            and decision_budgets_match
        ),
        statistical_generalization_established=False,
    )
