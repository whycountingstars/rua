import math
from collections import Counter, defaultdict


def summarize_validation(records, evaluate_one):
    if not records:
        raise ValueError("Empty validation set")
    required = {"visible", "unknown", "absent"}
    classes = Counter(r["answer"]["visibility"] for r in records)
    if not required.issubset(classes):
        raise ValueError("Validation must cover visible, unknown and absent")
    losses = defaultdict(list)
    details = []
    for row in records:
        value = float(evaluate_one(row))
        if not math.isfinite(value):
            raise ValueError("Nonfinite validation loss")
        visibility = row["answer"]["visibility"]
        losses[visibility].append(value)
        details.append(dict(sample_id=row["sample_id"], visibility=visibility, loss=value))
    return dict(
        samples=len(details),
        class_counts=dict(classes),
        mean_example_loss=sum(r["loss"] for r in details) / len(details),
        per_class={k: sum(v) / len(v) for k, v in losses.items()},
        details=details,
        scope="All validation examples; example-mean loss, not localization accuracy",
    )
