import math


def assess_latency(baseline, candidate, ratio_target=0.1):
    required = {
        "latency_p50_s",
        "latency_p95_s",
        "visible_hits",
        "visible_queries",
        "fresh_valid_observations",
        "observations",
        "native_successes",
        "episodes",
        "scope",
    }
    if not required.issubset(baseline) or not required.issubset(candidate):
        raise ValueError("Incomplete latency/quality/completion evidence")
    if baseline["scope"] != candidate["scope"]:
        return dict(accepted=False, reason="Different measured latency scope")
    for row in (baseline, candidate):
        for key in ("latency_p50_s", "latency_p95_s"):
            if not math.isfinite(row[key]) or row[key] <= 0:
                raise ValueError("Invalid latency")
        for num, den in (
            ("visible_hits", "visible_queries"),
            ("fresh_valid_observations", "observations"),
            ("native_successes", "episodes"),
        ):
            if not 0 <= row[num] <= row[den] or row[den] <= 0:
                raise ValueError("Invalid quality counts")
    ratios = {p: candidate[f"latency_{p}_s"] / baseline[f"latency_{p}_s"] for p in ("p50", "p95")}
    quality = {
        num: candidate[num] / candidate[den] >= baseline[num] / baseline[den]
        for num, den in (
            ("visible_hits", "visible_queries"),
            ("fresh_valid_observations", "observations"),
            ("native_successes", "episodes"),
        )
    }
    return dict(
        accepted=all(v <= ratio_target for v in ratios.values())
        and all(quality.values())
        and baseline["scope"] == "end_to_end_task",
        latency_ratios=ratios,
        quality_preserved=quality,
        scope=baseline["scope"],
        statistical_generalization_proven=False,
    )
