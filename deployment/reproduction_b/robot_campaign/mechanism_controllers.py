import copy
import math
from dataclasses import dataclass


class ContractFailure(RuntimeError):
    pass


class UnsupportedMechanism(RuntimeError):
    pass


@dataclass(frozen=True)
class Capability:
    name: str
    version: str
    role: str
    input_type: str | None
    output_type: str | None
    reserve_steps: int
    execute: object
    ready: object
    postcondition: object


@dataclass(frozen=True)
class Step:
    identifier: str
    capability: str
    predecessor: str | None = None


@dataclass(frozen=True)
class Receipt:
    identifier: str
    output_type: str
    capability: str
    version: str
    observations: tuple
    physical_steps: int
    continuation: object


class StageController:
    scope = "SCAR_runtime_contract_reconstruction_no_refinement_or_restart"

    def __init__(self, capabilities, executor, observe, remaining_steps):
        self.registry = {cap.name: cap for cap in capabilities}
        if len(self.registry) != len(capabilities):
            raise ContractFailure("duplicate_capability")
        for cap in capabilities:
            if cap.role not in {"stage", "recovery"}:
                raise ContractFailure("unsupported_capability_role")
            if cap.role == "recovery" and cap.output_type is not None:
                raise ContractFailure("recovery_cannot_issue_receipt")
            if cap.role == "stage" and not cap.output_type:
                raise ContractFailure("stage_output_type_required")
            if type(cap.reserve_steps) is not int or cap.reserve_steps < 0:
                raise ContractFailure("invalid_physical_reservation")
        self.executor, self.observe, self.remaining = executor, observe, remaining_steps
        self.used_ids, self.receipts, self.events = set(), {}, []
        self.last_observation = -1
        self.last_tick = -1

    def admit(self, plan):
        if not plan or any(not isinstance(step, Step) for step in plan):
            raise ContractFailure("typed_nonempty_plan_required")
        identifiers = [step.identifier for step in plan]
        if any(not identifier for identifier in identifiers):
            raise ContractFailure("empty_step_identifier")
        if len(set(identifiers)) != len(identifiers) or self.used_ids.intersection(identifiers):
            raise ContractFailure("consumed_or_duplicate_identifier")
        outputs = {key: receipt.output_type for key, receipt in self.receipts.items()}
        reserved = 0
        for step in plan:
            cap = self.registry.get(step.capability)
            if cap is None:
                raise ContractFailure("unregistered_capability")
            if cap.input_type is None:
                if step.predecessor is not None:
                    raise ContractFailure("unexpected_predecessor")
            elif outputs.get(step.predecessor) != cap.input_type:
                raise ContractFailure("predecessor_type_or_order")
            reserved += cap.reserve_steps
            if cap.role == "stage":
                outputs[step.identifier] = cap.output_type
        if reserved > self.remaining():
            raise ContractFailure("insufficient_physical_budget")
        self.used_ids.update(identifiers)

    def verify(self, predicate, receipt, require_release):
        sequence = []
        for _ in range(3):
            if self.remaining() <= 0:
                raise ContractFailure("budget_during_observation")
            observation = self.observe()
            sequence.append(copy.deepcopy(observation))
            identifier, tick = observation.get("id"), observation.get("physical_tick")
            if type(identifier) is not int or type(tick) is not int:
                raise ContractFailure("executor_observation_provenance_missing")
            if identifier <= self.last_observation or tick <= self.last_tick:
                raise ContractFailure("observation_not_fresh")
            self.last_observation, self.last_tick = identifier, tick
            if require_release and (
                observation.get("empty_ownership") is not True
                or observation.get("grippers_open") is not True
            ):
                raise ContractFailure("release_unverified")
            value = predicate(observation, copy.deepcopy(receipt))
            if value is not True:
                raise ContractFailure("predicate_unknown" if value is None else "predicate_failed")
        return tuple(sequence)

    def run(self, plan):
        self.admit(plan)
        for index, step in enumerate(plan):
            cap = self.registry[step.capability]
            predecessor = self.receipts.get(step.predecessor)
            before = self.executor.physical_steps()
            self.events.append(dict(kind="start", step=step.identifier, physical_steps=before))
            try:
                if cap.input_type and (
                    predecessor is None or predecessor.output_type != cap.input_type
                ):
                    raise ContractFailure("predecessor_receipt_missing")
                self.verify(cap.ready, predecessor, require_release=cap.role == "stage")
                if self.remaining() < cap.reserve_steps:
                    raise ContractFailure("budget_after_readiness")
                result = cap.execute(self.executor, copy.deepcopy(predecessor))
                if not isinstance(result, dict) or result.get("ok") is not True:
                    raise ContractFailure("execution_failed")
                if cap.role == "stage":
                    observations = self.verify(cap.postcondition, predecessor, require_release=True)
                    cost = self.executor.physical_steps() - before
                    self.receipts[step.identifier] = Receipt(
                        step.identifier,
                        cap.output_type,
                        cap.name,
                        cap.version,
                        observations,
                        cost,
                        copy.deepcopy(result.get("continuation")),
                    )
                    self.events.append(
                        dict(kind="receipt", step=step.identifier, physical_steps=cost)
                    )
                else:
                    self.events.append(dict(kind="recovered_no_receipt", step=step.identifier))
            except Exception as error:
                self.executor.cancel_pending()
                self.events.append(
                    dict(
                        kind="cancel_tail",
                        step=step.identifier,
                        canceled=[pending.identifier for pending in plan[index + 1 :]],
                        error_type=type(error).__name__,
                        reason=str(error),
                        physical_steps_spent=self.executor.physical_steps() - before,
                    )
                )
                if isinstance(error, ContractFailure):
                    return dict(status="blocked", step=step.identifier, reason=str(error))
                raise
        return dict(status="plan_completed", receipts=list(self.receipts))


@dataclass(frozen=True)
class FutureCandidate:
    name: str
    arm: tuple
    camera: tuple
    execution_payload: object


def align(trajectory, horizon):
    if not trajectory or type(horizon) is not int or horizon <= 0:
        raise ContractFailure("nonempty_trajectory_and_positive_horizon_required")
    rows = tuple(tuple(float(value) for value in row) for row in trajectory)
    if not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        raise ContractFailure("trajectory_shape")
    if not all(math.isfinite(value) for row in rows for value in row):
        raise ContractFailure("trajectory_nonfinite")
    return (rows + (rows[-1],) * max(0, horizon - len(rows)))[:horizon]


class ForkSelector:
    scope = "ForkCast_selection_interface_only_requires_trained_future_models"

    def __init__(self, horizon, encode=None, predict=None, progress=None, provenance=None):
        if any(component is None for component in (encode, predict, progress, provenance)):
            raise UnsupportedMechanism("trained_predictor_progress_head_and_provenance_required")
        self.horizon, self.encode, self.predict, self.progress = horizon, encode, predict, progress
        self.provenance = copy.deepcopy(provenance)

    def select(self, history, candidates):
        names = [candidate.name for candidate in candidates]
        if names.count("Commit") != 1 or len(names) != len(set(names)):
            raise ContractFailure("unique_candidates_with_one_commit_required")
        if set(names) - {"Commit", "Reobserve", "Replan"}:
            raise ContractFailure("unknown_candidate")
        encoded = self.encode(history)
        scores = {}
        for candidate in candidates:
            future = self.predict(
                encoded, align(candidate.arm, self.horizon), align(candidate.camera, self.horizon)
            )
            score = self.progress(future)
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
            ):
                raise ContractFailure("nonfinite_or_invalid_future_score")
            scores[candidate.name] = score
        best = max(
            candidates, key=lambda candidate: (scores[candidate.name], candidate.name == "Commit")
        )
        return best, scores
