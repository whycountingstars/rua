import hashlib
import math
from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class RoutingConfig:
    observation_ttl_s: float = 0.75
    last_position_ttl_s: float = 0.75
    min_confidence: float = 0.35
    confirmations: int = 2
    max_surface_change_m: float = 0.06
    max_observation_gap_s: float = 0.75
    pregrasp_height_m: float = 0.15
    handoff_xy_m: float = 0.055
    handoff_min_height_m: float = 0.035
    handoff_max_height_m: float = 0.24
    max_waypoint_distance_m: float = 0.08

    def __post_init__(self):
        for name, value in asdict(self).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Invalid config field: {name}")
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid config field: {name}")
        if not isinstance(self.confirmations, int) or self.min_confidence > 1:
            raise ValueError("Invalid confidence/confirmation count")
        if self.handoff_min_height_m >= self.handoff_max_height_m:
            raise ValueError("Invalid vertical handoff interval")


@dataclass(frozen=True)
class Observation:
    episode_id: str
    frame_id: int
    target_id: str
    captured_s: float
    now_s: float
    eef_world_m: tuple
    surface_world_m: tuple | None = None
    confidence: float = 0.0
    visible: bool = False
    unique_category: bool = False
    camera: str = "agentview"
    pixel_sha256: str = ""
    arm_overlap: bool = False
    occlusion_evidence: str = "none"


def _point(value):
    point = np.asarray(value, dtype=float)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected finite xyz")
    return point


class HandoffRouter:
    def __init__(self, episode_id, target_id, config=None):
        if not episode_id or not target_id:
            raise ValueError("Episode and target required")
        self.episode_id, self.target_id = episode_id, target_id
        self.config = config or RoutingConfig()
        self.stage = "SEARCH"
        self.previous_frame = -1
        self.last_seen = None
        self.confirmations = 0
        self.pending = None
        self.active = None
        self.request_sequence = 0

    def _decision(self, observation, owner, reason, **extra):
        return dict(
            schema="rua.hybrid.decision.v1",
            episode_id=self.episode_id,
            target_id=self.target_id,
            frame_id=observation.frame_id,
            stage=self.stage,
            owner=owner,
            reason=reason,
            request_vla=False,
            request_id=None,
            actionable=False,
            identity_verified=False,
            grasp_status="unassessed",
            observation_age_s=observation.now_s - observation.captured_s,
            **extra,
        )

    def _handoff(self, obs, reason, point, evidence):
        self.request_sequence += 1
        content = f"{self.episode_id}:{self.target_id}:{self.request_sequence}:{obs.frame_id}"
        request_id = hashlib.sha256(content.encode()).hexdigest()[:24]
        self.stage = "HANDOFF_PENDING"
        decision = self._decision(
            obs,
            "agent",
            reason,
            surface_world_m=point.tolist(),
            event="target_ready_for_vla",
            agent_action="call_vla",
            occlusion_evidence=evidence,
            event_created_s=obs.now_s,
            event_expires_s=obs.now_s + self.config.observation_ttl_s,
        )
        decision.update(request_vla=True, request_id=request_id)
        self.pending = decision.copy()
        return decision

    def update(self, obs):
        if (obs.episode_id, obs.target_id) != (self.episode_id, self.target_id):
            raise ValueError("Router belongs to a different episode/target")
        if not isinstance(obs.frame_id, int) or isinstance(obs.frame_id, bool):
            raise ValueError("Integer control frame required")
        if obs.frame_id <= self.previous_frame:
            raise ValueError("Duplicate or reversed input frame")
        self.previous_frame = obs.frame_id
        eef = _point(obs.eef_world_m)
        age = obs.now_s - obs.captured_s
        if not all(math.isfinite(v) for v in [obs.now_s, obs.captured_s]):
            raise ValueError("Finite observation times required")
        if self.stage == "FINISHED":
            return self._decision(obs, "none", "native_success")
        if self.stage == "VLA_ACTIVE":
            return self._decision(obs, "vla", "vla_owns_fine_control")
        if self.pending is not None:
            if obs.now_s <= self.pending["event_expires_s"]:
                return self._decision(
                    obs,
                    "agent",
                    "awaiting_agent_dispatch",
                    pending_request_id=self.pending["request_id"],
                )
            self.pending = None
            self.stage = "REACQUIRE"
            self.last_seen, self.confirmations = None, 0
            return self._decision(obs, "planner", "handoff_event_expired")
        if not 0 <= age <= self.config.observation_ttl_s:
            self.last_seen, self.confirmations = None, 0
            self.stage = "REACQUIRE"
            return self._decision(obs, "planner", "stale_observation")
        usable = (
            obs.visible
            and obs.unique_category
            and obs.surface_world_m is not None
            and math.isfinite(obs.confidence)
            and self.config.min_confidence <= obs.confidence <= 1
        )
        was_approaching = self.stage == "APPROACH"
        if usable:
            point = _point(obs.surface_world_m)
            if self.last_seen is not None:
                gap = obs.captured_s - self.last_seen.captured_s
                continuous = (
                    obs.camera == self.last_seen.camera
                    and 0 < gap <= self.config.max_observation_gap_s
                    and np.linalg.norm(point - _point(self.last_seen.surface_world_m))
                    <= self.config.max_surface_change_m
                )
                self.confirmations = self.confirmations + 1 if continuous else 1
            else:
                self.confirmations = 1
            self.last_seen = obs
            if self.confirmations < self.config.confirmations:
                self.stage = "SEARCH"
                return self._decision(obs, "perception", "confirm_target")
            self.stage = "APPROACH"
            relative = eef - point
            near = (
                np.linalg.norm(relative[:2]) <= self.config.handoff_xy_m
                and self.config.handoff_min_height_m
                <= relative[2]
                <= self.config.handoff_max_height_m
            )
            if near:
                return self._handoff(
                    obs, "pregrasp_region_reached", point, "fresh_visible_target_and_eef"
                )
            pregrasp = point + [0, 0, self.config.pregrasp_height_m]
            delta = pregrasp - eef
            distance = np.linalg.norm(delta)
            waypoint = eef + delta * min(
                1, self.config.max_waypoint_distance_m / max(distance, 1e-12)
            )
            decision = self._decision(
                obs,
                "perception",
                "bounded_visual_approach",
                surface_world_m=point.tolist(),
                pregrasp_world_m=pregrasp.tolist(),
                waypoint_world_m=waypoint.tolist(),
            )
            decision["actionable"] = True
            return decision
        if was_approaching and self.last_seen is not None:
            point = _point(self.last_seen.surface_world_m)
            elapsed = obs.now_s - self.last_seen.captured_s
            relative = eef - point
            near = (
                np.linalg.norm(relative[:2]) <= self.config.handoff_xy_m
                and self.config.handoff_min_height_m
                <= relative[2]
                <= self.config.handoff_max_height_m
            )
            evidence = obs.occlusion_evidence in {
                "kinematic_projection_overlap",
                "visual_arm_mask_overlap",
            }
            if (
                0 <= elapsed <= self.config.last_position_ttl_s
                and near
                and obs.arm_overlap
                and evidence
            ):
                return self._handoff(
                    obs, "possible_arm_occlusion_near_target", point, obs.occlusion_evidence
                )
        self.stage = "REACQUIRE"
        self.last_seen, self.confirmations = None, 0
        return self._decision(obs, "planner", "target_lost_or_ambiguous")

    def agent_started_vla(self, request_id, now_s):
        if (
            self.pending is None
            or self.pending["request_id"] != request_id
            or not self.pending["event_created_s"] <= now_s <= self.pending["event_expires_s"]
        ):
            raise ValueError("Unknown, stale or duplicate handoff")
        self.pending = None
        self.active = request_id
        self.stage = "VLA_ACTIVE"

    def agent_finished_vla(self, request_id, native_success):
        if self.stage != "VLA_ACTIVE" or request_id != self.active:
            raise ValueError("Mismatched VLA completion")
        if not isinstance(native_success, bool):
            raise ValueError("Native success must be a boolean")
        self.active = None
        self.last_seen, self.confirmations = None, 0
        self.stage = "FINISHED" if native_success else "REACQUIRE"
