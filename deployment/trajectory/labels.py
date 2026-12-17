from collections import deque
from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class Thresholds:
    contact_duration_s: float = 0.15
    loss_duration_s: float = 0.10
    settle_duration_s: float = 0.30
    lift_m: float = 0.02
    relative_jitter_m: float = 0.012
    loss_separation_m: float = 0.025
    loss_drop_m: float = 0.015
    settle_speed_m_s: float = 0.025
    settle_angular_rad_s: float = 0.8


class TemporalLabeller:
    def __init__(self, thresholds=None):
        self.thresholds = thresholds or Thresholds()
        self.history = deque()
        self.initial_z = None
        self.previous_time = None
        self.held = False
        self.ever_held = False
        self.hold_reference = None
        self.hold_height = None
        self.lost_since = None
        self.settled_reported = False

    def window(self, duration):
        now = self.history[-1]["simulation_time_s"]
        return [row for row in self.history if now - row["simulation_time_s"] <= duration + 1e-7]

    def sustained(self, rows, duration, predicate):
        return bool(rows) and (
            rows[-1]["simulation_time_s"] - rows[0]["simulation_time_s"] >= duration - 1e-7
            and all(predicate(row) for row in rows)
        )

    def update(self, truth):
        now = truth["simulation_time_s"]
        vectors = (
            "object_position_world_m",
            "relative_to_eef_m",
            "object_linear_velocity_m_s",
            "object_angular_velocity_rad_s",
        )
        if not np.isfinite(now) or any(
            np.asarray(truth[key]).shape != (3,) or not np.isfinite(truth[key]).all()
            for key in vectors
        ):
            raise ValueError("Nonfinite time or malformed truth vectors")
        if self.previous_time is not None and now <= self.previous_time:
            raise ValueError("Temporal labeller requires strictly increasing simulation time")
        self.previous_time = now
        self.history.append(truth)
        while now - self.history[0]["simulation_time_s"] > 1:
            self.history.popleft()
        if self.initial_z is None:
            self.initial_z = truth["object_position_world_m"][2]
        config = self.thresholds
        height = truth["object_position_world_m"][2]
        lift = height - self.initial_z
        relative = np.asarray(truth["relative_to_eef_m"])
        contact_window = self.window(config.contact_duration_s)

        def dual(row):
            return row["left_finger_contact"] and row["right_finger_contact"]

        contact_sustained = self.sustained(contact_window, config.contact_duration_s, dual)
        airborne_sustained = self.sustained(
            contact_window, config.contact_duration_s, lambda row: not row["support_contact"]
        )
        relatives = np.array([row["relative_to_eef_m"] for row in contact_window])
        relative_jitter = float(np.linalg.norm(relatives - relatives[0], axis=1).max())
        grounded = bool(truth["support_contact"])
        events = []
        qualified = (
            contact_sustained
            and airborne_sustained
            and lift >= config.lift_m
            and relative_jitter <= config.relative_jitter_m
        )
        if qualified:
            if not self.held:
                events.append("lifted")
                self.hold_reference = relative.copy()
                self.hold_height = height
            self.held = self.ever_held = True
            self.lost_since = None
        elif self.held:
            separation = float(np.linalg.norm(relative - self.hold_reference))
            moved_away = (
                separation >= config.loss_separation_m
                or self.hold_height - height >= config.loss_drop_m
                or grounded
            )
            if not dual(truth) and moved_away:
                self.lost_since = now if self.lost_since is None else self.lost_since
                if now - self.lost_since >= config.loss_duration_s - 1e-7:
                    self.held = False
                    self.settled_reported = False
                    events.append("lost_grasp")
            else:
                self.lost_since = None
        settle_window = self.window(config.settle_duration_s)
        resting = self.sustained(
            settle_window,
            config.settle_duration_s,
            lambda row: (
                row["support_contact"]
                and np.linalg.norm(row["object_linear_velocity_m_s"]) <= config.settle_speed_m_s
                and np.linalg.norm(row["object_angular_velocity_rad_s"])
                <= config.settle_angular_rad_s
            ),
        )
        if self.held:
            state = "held" if dual(truth) and not grounded else "unknown"
        elif "lost_grasp" in events:
            state = "released_or_dropped"
        elif resting:
            state = "settled" if self.ever_held else "supported"
            if self.ever_held and not self.settled_reported:
                events.append("settled")
                self.settled_reported = True
        elif grounded:
            state = "settling"
        elif dual(truth):
            state = "contact_candidate"
        elif lift > config.lift_m:
            state = "airborne"
        else:
            state = "unknown"
        return dict(
            schema="rua.temporal.label.v1",
            state=state,
            events=events,
            native_success=bool(truth["native_success"]),
            evidence=dict(
                height_above_initial_body_m=lift,
                dual_contact_sustained=contact_sustained,
                unsupported_sustained=airborne_sustained,
                relative_jitter_m=relative_jitter,
                supported=grounded,
                resting_sustained=resting,
                seen_held=self.ever_held,
                active_held=self.held,
            ),
            thresholds=asdict(config),
            source="causal_simulator_truth_heuristic_requires_review",
        )
