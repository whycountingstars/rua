from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

CheckStatus = Literal["pass", "fail", "unknown"]


def _validate_names(names: tuple[str, ...], field_name: str) -> None:
    if not isinstance(names, tuple) or any(
        not isinstance(name, str) or not name.strip() for name in names
    ):
        raise ValueError(f"{field_name} must be a tuple of nonempty strings")
    if len(set(names)) != len(names):
        raise ValueError(f"{field_name} must contain unique names")


@dataclass(frozen=True)
class Stage:
    id: str
    subject: str
    effects: tuple[str, ...]
    requires: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _validate_names((self.id,), "stage id")
        _validate_names((self.subject,), "stage subject")
        _validate_names(self.effects, "stage effects")
        _validate_names(self.requires, "stage dependencies")
        if not self.effects:
            raise ValueError("A stage must declare an effect to verify")


@dataclass(frozen=True)
class Check:
    status: CheckStatus
    evidence: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in ("pass", "fail", "unknown"):
            raise ValueError(f"Invalid check status: {self.status!r}")
        if not isinstance(self.evidence, Mapping):
            raise TypeError("Check evidence must be a mapping")


@dataclass(frozen=True)
class PlanResult:
    status: Literal["completed", "blocked"]
    completed: tuple[str, ...]
    blocked_stage: str | None
    reason: str | None
    events: tuple[dict[str, object], ...]


def run_plan(
    stages: Iterable[Stage],
    execute: Callable[[Stage], None],
    check: Callable[[Stage, str], Check],
    recover: Callable[[Stage, Mapping[str, Check]], None],
    *,
    max_recoveries: int = 1,
    on_event: Callable[[dict[str, object]], None] | None = None,
) -> PlanResult:
    """Run an ordered plan with persistent effects and a recovery limit per stage.

    Action callbacks run synchronously. A recovery and each normal execution are
    followed by a fresh check of the active stage and all previously completed stages.
    """
    ordered = tuple(stages)
    if not ordered:
        raise ValueError("A plan must contain at least one stage")
    if type(max_recoveries) is not int or max_recoveries < 0:
        raise ValueError("max_recoveries must be a nonnegative integer")
    seen: set[str] = set()
    for stage in ordered:
        if stage.id in seen:
            raise ValueError(f"Duplicate stage id: {stage.id}")
        if missing := set(stage.requires) - seen:
            raise ValueError(f"Stage {stage.id} requires earlier stages: {sorted(missing)}")
        seen.add(stage.id)

    events: list[dict[str, object]] = []
    committed: list[Stage] = []
    verified: set[str] = set()
    recoveries: Counter[str] = Counter()

    def emit(event: str, stage: Stage, **fields: object) -> None:
        row = {"event": event, "stage_id": stage.id, "subject": stage.subject, **fields}
        events.append(row)
        if on_event is not None:
            on_event(row.copy())

    def blocked(stage: Stage, reason: str, **fields: object) -> PlanResult:
        emit("plan_blocked", stage, reason=reason, **fields)
        return PlanResult(
            "blocked",
            tuple(item.id for item in committed if item.id in verified),
            stage.id,
            reason,
            tuple(events),
        )

    for active in ordered:
        emit("stage_started", active, requires=list(active.requires))
        verified.clear()
        try:
            execute(active)
        except Exception as exc:
            return blocked(active, "execution_error", error=f"{type(exc).__name__}: {exc}")
        emit("stage_executed", active)
        while True:
            verified.clear()
            failed: list[tuple[Stage, dict[str, Check]]] = []
            unknown: list[tuple[Stage, str]] = []
            for stage in (*committed, active):
                failures: dict[str, Check] = {}
                has_unknown = False
                for effect in stage.effects:
                    try:
                        finding = check(stage, effect)
                        if not isinstance(finding, Check):
                            raise TypeError("The check callback must return Check")
                    except Exception as exc:
                        return blocked(
                            stage,
                            "check_error",
                            effect=effect,
                            active_stage_id=active.id,
                            error=f"{type(exc).__name__}: {exc}",
                        )
                    emit(
                        "effect_checked",
                        stage,
                        active_stage_id=active.id,
                        effect=effect,
                        status=finding.status,
                        evidence=dict(finding.evidence),
                    )
                    if finding.status == "unknown":
                        has_unknown = True
                        unknown.append((stage, effect))
                    if finding.status == "fail":
                        failures[effect] = finding
                if failures:
                    failed.append((stage, failures))
                if not failures and not has_unknown:
                    verified.add(stage.id)
            if unknown:
                stage, effect = unknown[0]
                return blocked(stage, "effect_unknown", effect=effect, active_stage_id=active.id)
            if not failed:
                break
            stage, failures = failed[0]
            if recoveries[stage.id] >= max_recoveries:
                return blocked(stage, "recovery_limit", active_stage_id=active.id)
            recoveries[stage.id] += 1
            context = {
                "active_stage_id": active.id,
                "attempt": recoveries[stage.id],
                "effects": list(failures),
            }
            emit("recovery_started", stage, **context)
            verified.clear()
            try:
                recover(stage, failures)
            except Exception as exc:
                return blocked(
                    stage, "recovery_error", **context, error=f"{type(exc).__name__}: {exc}"
                )
            emit("recovery_finished", stage, **context)
        committed.append(active)
        emit("stage_completed", active)

    emit("plan_completed", ordered[-1], completed=[stage.id for stage in committed])
    return PlanResult(
        "completed", tuple(stage.id for stage in committed), None, None, tuple(events)
    )
