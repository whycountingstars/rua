from dataclasses import asdict

import numpy as np
from labels import TemporalLabeller, Thresholds


class ReviewedTemporalLabeller(TemporalLabeller):
    version = "rua.temporal.label.v2"

    def __init__(self, thresholds=None, confirmation_timeout_s=0.30):
        super().__init__(thresholds)
        self.confirmation_timeout_s = confirmation_timeout_s
        self.last_qualified_at = None
        self.lift_reported = False

    def update(self, truth):
        now = truth["simulation_time_s"]
        previous_held = self.held
        previous_reference = None if self.hold_reference is None else self.hold_reference.copy()
        result = super().update(truth)
        if "lost_grasp" in result["events"]:
            self.lift_reported = False
        if "lifted" in result["events"]:
            if self.lift_reported:
                result["events"].remove("lifted")
            self.lift_reported = True
        qualified = (
            result["evidence"]["dual_contact_sustained"]
            and result["evidence"]["unsupported_sustained"]
            and result["evidence"]["height_above_initial_body_m"] >= self.thresholds.lift_m
            and result["evidence"]["relative_jitter_m"] <= self.thresholds.relative_jitter_m
        )
        if qualified:
            self.last_qualified_at = now
        if previous_held and not qualified and "lost_grasp" not in result["events"]:
            result["state"] = "unknown"
            reference_error = float(
                np.linalg.norm(np.asarray(truth["relative_to_eef_m"]) - previous_reference)
            )
            if self.last_qualified_at is not None and (
                now - self.last_qualified_at >= self.confirmation_timeout_s - 1e-7
            ):
                self.held = False
                self.lost_since = None
                result["evidence"]["active_held"] = False
                result["evidence"]["hold_confirmation_expired"] = True
            result["evidence"]["reference_error_m"] = reference_error
        result["schema"] = self.version
        result["thresholds"] = {
            **asdict(self.thresholds),
            "confirmation_timeout_s": self.confirmation_timeout_s,
        }
        result["source"] = "causal_simulator_truth_heuristic_v2_requires_review"
        return result


def labeller_for(version, recorded_thresholds=None):
    values = recorded_thresholds or {}
    thresholds = Thresholds(
        **{key: value for key, value in values.items() if key in Thresholds.__dataclass_fields__}
    )
    if version == "v1":
        return TemporalLabeller(thresholds)
    if version == "v2":
        return ReviewedTemporalLabeller(thresholds, values.get("confirmation_timeout_s", 0.30))
    raise ValueError("Unknown temporal annotation version")
