# Copyright 2026 PyRUA-Lean Contributors.
# SPDX-License-Identifier: Apache-2.0
"""Delegate one LIBERO subgoal to the local Coder on the live episode."""

from __future__ import annotations

from collections import Counter
import hashlib
import io
import json
import math
import shutil
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlparse

from ._backend import EpisodeFinished, ToolError
from .arms import ArmResult, ArmToolkit
from .evidence import EvidenceBook, measurement_preview, overlapping_samples, region_statistics
from .handoff import compact_receipt, compact_size
from .libero import LiberoRobot, Move, Segment, State, _xyz
from .openai_runtime import run_openai_agent
from .prompt import api_reference, knowledge_text

_OBSERVATION_METHODS = frozenset({
    "artifact", "back_project", "camera_meta", "image", "region_center",
    "segment", "show", "state", "world_map",
})
CODER_MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"
DEFAULT_CODER_MAX_CELLS = 4
DEFAULT_CODER_BUDGET_S = 120.0
CODER_TOOL = {
    "name": "coder_4b",
    "description": (
        "Delegate routine visual grounding or a complete safe approach/carry stage "
        "to the local 4B Coder in the current scene. "
        "Coordinates may be unknown. Returns a fallible worker report and a separate "
        "host-observed final robot state for your judgment."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "subgoal": {
                "type": "string",
                "description": (
                    "Local request, e.g. locate the bowl and plate, measure their geometry, "
                    "or move to a clear pre-contact pose."
                ),
                "minLength": 1,
            },
            "success_condition": {
                "type": "string",
                "description": (
                    "Optional requested measurements or stopping point for this local request."
                ),
                "minLength": 1,
            },
            "target_xyz": {
                "type": ["array", "null"],
                "items": {"type": "number"},
                "minItems": 3,
                "maxItems": 3,
                "description": "Optional verified endpoint [x, y, z] in world metres. Omit when coordinates are unknown. Supply measured values only.",
            },
        },
        "required": ["subgoal"],
        "additionalProperties": False,
    },
}
PLANNER_NOTE = """\
# Planner role and the Coder tool

You are the top-level planner and contact decision-maker. `coder_4b` is your live
robot tool for routine grounding and complete safe movement stages. Its actions
persist, and its reports are fallible evidence for your judgment.

Begin by delegating routine grounding. For an unambiguous target, combine finding
its position and moving to a clear pre-contact hover in one request. Choose the
clearance, grip state and stopping point; the Coder can obtain coordinates and
write the movement code. You choose semantic identity from the current image.
Whenever possible, give an approximate interior high-resolution pixel, its camera
and a visual description as an identity hint, not measured 3D data. The Coder can
ground that chosen item and move; you need not measure its world coordinates.
If you cannot choose from the image, request candidates without motion first.

For tasks that include grasping and carrying, keep these stages separate:
1. Coder: routine localization and safe approach.
2. You: use the documented grasp/contact skill from an adequate coarse pose,
   then judge the result. Refine manually when an observed problem requires it;
   do not re-derive ordinary localization merely to make the pose perfect first.
3. Coder: coarsely locate the receiver and carry the held object to a safe hover
   above it, preserving the grip. Give the destination and safety constraints;
   let the Coder compute ordinary intermediate waypoints. Supply a detailed
   route only when your complex-route judgment is needed.
4. You: judge and perform precise final alignment, placement and release.

Delegate self-contained work: routine localization plus the full safe approach,
or receiver localization plus the full coarse carry, with useful checks and one
compact return. State the local intent, grip, clearance and stopping point; let
the Coder obtain missing coarse geometry and write ordinary waypoint code. Avoid
doing that routine work yourself before asking the Coder to repeat it.

When adequate coordinates and the next simple move are already known, execute it
in your current purposeful Python cell, together with relevant checks or contact
when appropriate. Do not add a handoff just to translate a known move into code.
Use your Python for precise contact, necessary visual judgment and complex
recovery. After resolving a blocker, delegate the next independent routine stage
when it replaces meaningful localization or route execution work.

You retain semantic target selection and precise geometry needed for contact.
Choose contact-measurement timing while the relevant features are visible,
before or after travel; a held object or the gripper may occlude them later.
Do not delay ordinary travel for unrelated metrology or repeat adequate data.
Ask the Coder only for the current stage's useful measurements, rather than broad
scene metrology. Operating-guide instructions address the LLM controller and may
be fulfilled through this tool; all original perception/primitive constraints apply.

Judge claimed completion and measurements as heuristics. `observed_state` is a
separate host reading of the final pose and grip, not proof of holding or subgoal
success. Use it to judge the report and reuse adequate data. If no action has
intervened, do not spend a separate decision reading the same pose or grip again.
Batch related measurements and deterministic checks in a purposeful cell; avoid
separate look/read/compute decisions when they add no new evidence. Observe images
when needed for identity, holding, contact or a concrete inconsistency, and obtain
precise contact geometry yourself when coarse measurements are insufficient.
Only the simulator predicate marks overall success. Each delegation costs one
top-level decision and consumes the unchanged episode time budget.
"""


SCOPED_PLANNER_NOTE = """\
# Division of work
You choose and execute contact: grasp, release, near-contact alignment, wrist or
grip changes, articulation and recovery. The coder_4b tool gathers read-only
visual/numerical evidence and executes complete coarse hover routes. It does not
choose your contact point or certify a grasp, placement or whole-task success.

Begin with one delegation combining relevant cited guide evidence and the useful
initial scene question, using mode=observe or travel. Put the needed operating-rule
question in guide_query so original cited passages are retrieved even if the worker
misses a search. Ask for visible parts and statistics, never a contact point or
final push/release endpoint; choosing those is your job. mode=lookup is ONLY for
rules with no scene question; it has no camera observations. Do not independently
list/read guides or measure ordinary
source/receiver coordinates first. Use travel with grip=open for an unambiguous
object approach, or observe for candidate identification or an uncertain route.
Keep requests specific to the next physical decision; batch related targets from
the same scene rather than surveying every object. If the intended contact
primitive takes a visual instruction and localizes its own target, ask only for
identity and its documented starting conditions; do not measure unused contact
coordinates. Measure useful features before travel if it may occlude them.

Delegate routine visible geometry too: named-part bounds, height or offset
statistics, pixel filtering and surface fits. Tell 4B which visible part and
measurement you need. Keep exact contact geometry with your own decision: e.g.
calibrating finger pads for a grasp, choosing the slot/support to release onto,
or estimating a contact axis when the relevant surfaces are occluded. 4B can
report visible candidates and uncertainty; do not ask it to resolve hidden support
or perform a controller calibration. It can use measure_regions with
same-frame RGB/world-z filters and fit_plane, or Python for other calculations.
You judge whether the selected samples support a contact decision. For part geometry
that will inform contact, request evidence_images=true (also supported with observe_after).
Inspect the actual selected pixels/counts, then reuse adequate calculations rather than
rebuilding them. A whole-object rectangle does not isolate its top, base or interior. If the part is missing or
mixed with background, request at most one focused clarification/calculation;
if still inadequate, use one purposeful direct measurement batch. The host allows
at most two scene delegations per unchanged frame, shared by observe and travel;
a timeout or error uses an attempt too. On escalation_required, stop delegating
that frame and use existing evidence plus one direct batch. This limit prevents
an untrusted report from causing repeated worker/planner exchanges. Avoid a series
of exploratory pixel grids or repeating the same adequate measurement yourself.

After the approach, compare the actual pose and measured object with the contact
primitive's documented starting conditions. Correct a known pre-pose and perform
the contact together in your Python cell. When holding is established, delegate
receiver localization and the full coarse carry with grip=hold, stopping above
the receiver. For travel set destination_sample_id if you verified the destination in
the current frame; otherwise set destination to a short visual description of
the place to move toward, including any distinguishing relation. Name the
receiver, not the held item. If identity is ambiguous, first ask for read-only
candidate evidence and do not request motion until you can verify a candidate.
You perform final alignment, descent and release. When coordinates
and a single next move are already adequate, batch it into your current purposeful
cell; do not add a delegation only to transcribe that known move. The scoped
interface accepts intent rather than target_xyz; do not supply guessed coordinates.

Keep read-only evidence gathering delegated during recovery too. A failed grasp
changes your contact plan, not this division of work. When the next decision needs
new part geometry or several object-state measurements, put that one useful batch
in observe_after on the contact Python call, or use coder_4b if the need became
clear afterward. Ask for the named visible parts, actual numerical fields and
unresolved identity. Do not first build a pixel grid, segment several targets or
load world maps yourself and then ask the worker to repeat the same analysis.
You may inspect an image directly for identity/contact judgment. If one focused
worker clarification still leaves the needed geometry unknown, gather it in one
direct batch; do not cycle between repeated worker calls and repeated self-checks.
Reuse adequate current evidence instead of requesting automatic observations
that cannot change your next decision.

Ask what visibly changed, whether the intended instance left its original support,
and what evidence is needed for the next decision. The worker receives the actual
code output and available before/current views. Jaw opening, a primitive success
flag or one surface height is not proof of holding or settling. Missing segmentation
is not evidence of absence. Before undoing/repeating contact because of an uncertain
worker claim, check one targeted image or concrete raw contradiction. A visible
surface above a support does not prove a gap under the object's base.

numeric_coverage counts measurements at this observation's scene step. Historical
coordinates are useful only while that object's relevant geometry has not changed;
do not use a before-action position as the current position of a moved object.
Reuse valid frame-tagged readings until the relevant scene changes. Sample IDs
bind camera/frame/bounds, not semantic identity; confirm the same instance across
frames. Overlapping descriptions may be aliases or competing instances, so judge
that ambiguity before contact. numeric_evidence contains canonical tool calculations;
python_outputs contains bounded original stdout. Both still depend on the selected
pixels and computation. grounded_report lists unknown or unresolved selected samples. worker_notes and
query names remain fallible interpretations of selected pixels. When present,
appearance_evidence is an independent blind description of selected RGB pixels,
still fallible. If it contradicts the requested identity, resolve that specific
conflict rather than acting on coordinates alone. Do not repeat adequate consistent
measurements. Missing numerical
evidence does not mean the physical action failed. numeric_coverage explicitly
states whether numerical samples belong to this observation's scene step. Do not
substitute old object coordinates after that object moved; historical fixture
measurements may remain useful when their geometry did not change. Reuse adequate valid fields; clarify only missing information that can
change your next decision. Inspect a
specific image when needed for identity, a concrete conflict or contact judgment.
observed_state is the host's final robot reading, not subgoal ground truth; do not
spend another decision reading the same pose/grip when no action has intervened.

Retrieve missing guide rules with the next useful scene delegation, or lookup if
rules alone are missing. Use actual cited excerpts with their applicability
conditions; free worker advice is not a documented contact rule. If necessary,
directly consult one specific required section the tool could not supply.

route_status reports only whether the coarse route ran and reached its selected
coordinate. not_executed means no route ran; it says nothing about the grasp.
Worker prose and a returned pose do not establish that a route was executed.
Travel preserves the requested grip, performs one bounded coarse route and yields
when a waypoint fails. Never use it for pushing, pulling, insertion, grasp or
release. Keep those actions and orientation changes in your contact cell. Each
standalone delegation consumes one top-level decision and the unchanged episode
time budget. Only the environment predicate determines overall completion.
"""


ROUTED_PLANNER_NOTE = """
Numerical observation routing is active. Direct image viewing, robot state and
contact actions remain available. Gather current object/part geometry through
coder_4b or observe_after first. After a physical action changes the frame, ask
for a new useful batch only when the next decision needs fresh geometry. Reuse
unchanged-fixture evidence. Do not perform a large pixel-sampling loop yourself.
If the worker's evidence is missing or inconsistent, you may use one purposeful
Python measurement batch with measurement_reason explaining that specific gap.
Supply the reason once per unchanged frame; the fallback remains available until
the scene step changes. Do not repeat a worker call merely to authorize a read.
Routine raw geometry requires a scene delegation at this frame. For the exact
geometry of your next contact action, you may set contact_geometry=true on one
focused Python cell and give measurement_reason identifying that decision. Do
not delegate merely to unlock that read. This exception applies only to that
cell. Images and contact judgment remain available.
Never move merely to unlock another observation; never repeat actions that ran
before a blocked read. Worker reports remain fallible, not physical truth.
Compact receipts can omit extra rows; ask only for missing facts needed next.
"""


@dataclass(frozen=True)
class CoderConfig:
    base_url: str
    max_cells: int
    budget_s: float
    scoped: bool = False
    thinking: bool = True
    appearance_evidence: bool = False
    route_observations: bool = False

    def __post_init__(self) -> None:
        if self.route_observations and not self.scoped:
            raise ValueError("Observation routing requires scoped 4B delegation")
        url = urlparse(self.base_url)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
        ):
            raise ValueError("Coder requires an HTTP(S) base URL without embedded credentials")
        if self.max_cells <= 0 or not math.isfinite(self.budget_s) or self.budget_s <= 0:
            raise ValueError("Coder cell and wall-clock limits must be positive")


def add_coder_args(parser: Any) -> None:
    parser.add_argument("--coder-route-observations", action="store_true", help="route numerical geometry through 4B before an explicit planner fallback")
    parser.add_argument("--coder-scoped", action="store_true", help="delegate read-only observations and scoped coarse travel")
    parser.add_argument("--coder-appearance-evidence", action="store_true", help="add blind selected-pixel descriptions to scoped observation evidence")
    parser.add_argument("--coder-no-thinking", action="store_true", help="disable worker reasoning generation for a measured decoder comparison")
    parser.add_argument("--coder-base-url", help="enable 4B delegation, e.g. http://127.0.0.1:18629/v1")
    parser.add_argument(
        "--coder-max-cells", type=int, help=f"Python cells per delegation ({DEFAULT_CODER_MAX_CELLS})"
    )
    parser.add_argument(
        "--coder-budget-s", type=float, help=f"seconds per delegation ({DEFAULT_CODER_BUDGET_S:g})"
    )


def coder_config(parser: Any, args: Any) -> CoderConfig | None:
    if args.coder_base_url is None:
        if args.coder_max_cells is not None or args.coder_budget_s is not None or args.coder_scoped or args.coder_no_thinking or args.coder_appearance_evidence or args.coder_route_observations:
            parser.error("provide --coder-base-url to configure a Coder")
        return None
    if args.coder_appearance_evidence and not args.coder_scoped:
        parser.error("--coder-appearance-evidence requires --coder-scoped")
    try:
        return CoderConfig(
            args.coder_base_url,
            args.coder_max_cells if args.coder_max_cells is not None else DEFAULT_CODER_MAX_CELLS,
            args.coder_budget_s if args.coder_budget_s is not None else DEFAULT_CODER_BUDGET_S,
            scoped=args.coder_scoped,
            thinking=not args.coder_no_thinking,
            appearance_evidence=args.coder_appearance_evidence,
            route_observations=args.coder_route_observations,
        )
    except ValueError as exc:
        parser.error(str(exc))


class ScopeConflict(ValueError):
    """The worker needs the planner to resolve a fixed delegation constraint."""


class _SubgoalRobot(LiberoRobot):
    """A fresh public robot view with the same backend and a scoped instruction."""

    def __init__(
        self, parent: LiberoRobot, subgoal: str, deadline: float, *,
        mode: str | None = None, grip: str | None = None,
        target: list[float] | None = None, evidence: EvidenceBook | None = None,
        destination_sample_id: str | None = None, destination: str | None = None,
    ) -> None:
        super().__init__(parent._backend, ledger=parent._ledger, primitives=parent._primitives)
        self._parent = parent
        self._subgoal = subgoal
        self._deadline = deadline
        self._mode = mode
        self._grip = grip
        self._target = target
        self._destination_sample_id = destination_sample_id
        self._destination = destination
        self._travelling = False
        self._travel_receipt: dict[str, Any] | None = None
        self._post_travel_observation_pending = False
        self._evidence_frames: tuple[int, int | None] = (-1, None)
        self._segment_cache: dict[tuple[Any, ...], Segment] = {}
        self._appearance_evidence: dict[str, dict[str, Any]] = {}
        self._evidence = evidence if evidence is not None else EvidenceBook()

    def _batch_segment(
        self, prompt: str | None = None, *, camera: str = "agentview",
        point: tuple[int, int] | None = None, min_score: float = 0.2, step: int = -1,
    ) -> Segment:
        """Segment a recorded frame and retain its measured evidence."""
        self._guard()
        step = self._evidence_frames[0] if step == -1 else step
        key = (prompt, tuple(point) if point is not None else None, camera, step, min_score)
        result = self._evidence.segments.get(key)
        if result is None:
            result = self.segment(prompt, point=point, camera=camera, min_score=min_score, step=step)
            if not result.error:
                self._evidence.segments[key] = result
        if step in self._evidence_frames:
            self._segment_cache[key] = result
            self._evidence.record(key, result)
        return result

    def _reuse_read_sample(self, sample_id: str) -> None:
        """Restore an exact saved source only for this delegation's recorded frames."""
        for key, row in self._evidence.samples.items():
            if row["sample_id"] == sample_id and key[3] in self._evidence_frames:
                if key in self._evidence.segments:
                    self._segment_cache.setdefault(key, self._evidence.segments[key])
                return

    def _evidence_receipt(self, *, limit: int | None = 6) -> list[dict[str, Any]]:
        rows: dict[tuple[str, str], dict[str, Any]] = {}
        for key, segment in self._segment_cache.items():
            prompt, point, _, step, _ = key
            query = prompt or f"point {point}"
            row = rows.setdefault((query, segment.camera), {"query": query[:160], "camera": segment.camera})
            frame = "current" if step == self._evidence_frames[0] else "before"
            row[frame] = {
                "step": segment.step,
                "surface_xyz": [round(v, 4) for v in segment.world_xyz] if segment.world_xyz else None,
                "box": segment.box,
                "pixel_rows": segment.pixel_rows,
                "pixel_cols": segment.pixel_cols,
                "sample_id": self._evidence.samples[key]["sample_id"],
                "found": segment.found,
            }
            if segment.mask_artifact:
                row[frame]["mask_artifact"] = segment.mask_artifact
            if row[frame]["sample_id"] in self._appearance_evidence:
                row[frame]["appearance_evidence"] = self._appearance_evidence[row[frame]["sample_id"]]
            row["identity_check"] = "Confirm the same instance visually across samples."
        for row in rows.values():
            if self._evidence_frames[1] is not None:
                row["both_frames_measured"] = all(row.get(frame, {}).get("found", False)
                                                  for frame in ("before", "current"))
        values = list(rows.values())
        if limit is None:
            return values
        selected = (self._travel_receipt or {}).get("source_sample_id")
        selected_row = next((row for row in values if selected is not None and any(
            row.get(tag, {}).get("sample_id") == selected for tag in ("current", "before"))), None)
        recent = values[-limit:]
        if selected_row is not None and selected_row not in recent:
            recent = recent[-(limit - 1):] + [selected_row] if limit > 1 else [selected_row]
        return recent

    def _stateful(self, tool: str, kwargs: dict[str, Any], build: Any) -> Any:
        if self._mode is not None and not (self._travelling and tool == "move_to"):
            raise ValueError("Scope permits observation and only the approved travel_to motion.")
        return super()._stateful(tool, kwargs, build)

    def _travel_sample(self, sample_id: str) -> Segment | None:
        return next((segment for key, segment in self._segment_cache.items()
                     if self._evidence.samples[key]["sample_id"] == sample_id
                     and key[3] == self._evidence_frames[0]
                     and (self._destination is None or key[0] == self._destination)), None)

    def travel_to(self, source_sample_id: str, height_above_source_m: float, *, travel_z: float | None = None, gripper: float | None = None) -> Move:
        """Coarse hover over a visually checked current measured source.

        The source ID fixes world x/y. height_above_source_m is the positive
        vertical clearance above that source's measured surface, not an EEF
        displacement or an absolute world height. The host computes the endpoint.
        travel_z optionally sets an absolute cruise height; normally omit it.
        Grip stays fixed. Neither the source ID nor a reached route proves
        identity, obstacle clearance, holding or contact success.
        """
        self._guard()
        if self._mode != "travel" or self._travel_receipt is not None:
            raise ValueError("Only one travel_to route is permitted in a travel delegation.")
        if gripper is not None and gripper != (1.0 if self._grip == "hold" else -1.0):
            raise ScopeConflict("travel_to cannot change the planner-selected grip.")
        if not isinstance(source_sample_id, str) or not source_sample_id:
            raise ValueError("Use an actual current source_sample_id.")
        if type(height_above_source_m) not in (int, float) or not math.isfinite(height_above_source_m) or height_above_source_m <= 0:
            raise ValueError("height_above_source_m must be a positive finite distance above the measured source surface.")
        if self._destination_sample_id is not None and source_sample_id != self._destination_sample_id:
            raise ScopeConflict("Use the planner's verified destination sample, or return uncertainty without moving.")
        source = self._travel_sample(source_sample_id)
        if source is None:
            if self._destination is not None:
                raise ScopeConflict("Use a current sample grounded with the exact planner destination description, or return uncertainty without moving.")
            raise ValueError("Use an actual current-delegation source_sample_id from measurement feedback.")
        if not source.found or source.world_xyz is None:
            raise ScopeConflict("The selected source was not found; return the evidence and uncertainty.")
        x, y, z = _xyz(source.world_xyz)
        target = (x, y, z + height_above_source_m)
        if self._target is not None and math.dist(target, self._target) > 1e-6:
            raise ScopeConflict("travel_to must end at the planner's verified target_xyz.")
        start = self.state().eef_pos
        height = max(start[2], target[2]) if travel_z is None else float(travel_z)
        if not math.isfinite(height) or height < max(start[2], target[2]):
            raise ValueError(
                f"travel_z is an absolute world z, not a relative offset: start_z={start[2]:.4f}, "
                f"hover_z={target[2]:.4f}. Omit travel_z to use their maximum, "
                "or choose a measured clear corridor at least as high as both."
            )
        planar = math.dist(start[:2], target[:2])
        # Leave margin below move_to's 0.30 m planar limit for servo residuals.
        if planar > 1.0:
            raise ValueError("The goal is outside the bounded coarse travel range.")
        legs = max(1, math.ceil(planar / 0.25))
        route = [(start[0], start[1], height)]
        route += [
            (start[0] + (target[0] - start[0]) * i / legs,
             start[1] + (target[1] - start[1]) * i / legs, height)
            for i in range(1, legs + 1)
        ]
        route.append(target)
        hold = self._grip == "hold"
        current = start
        reached = terminated = truncated = False
        steps_used = max_steps = 0
        self._travelling = True
        try:
            for waypoint in route:
                if math.dist(current, waypoint) <= 0.012:
                    continue
                move = super().move_to(list(waypoint), gripper=1.0 if hold else -1.0,
                                       step_clip=0.015 if hold else 0.025)
                current = self.state().eef_pos
                steps_used += move.steps_used
                max_steps += move.max_steps
                terminated, truncated = move.terminated, move.truncated
                if not move.reached or terminated or truncated:
                    break
            else:
                reached = math.dist(current, target) <= 0.012
        finally:
            self._travelling = False
            outcome = Move(target, current, math.dist(current, target), reached,
                           steps_used, max_steps, terminated, truncated)
            self._travel_receipt = {**asdict(outcome), "grip": self._grip}
            self._travel_receipt["source_sample_id"] = source_sample_id
            if self._destination is not None:
                self._travel_receipt["destination_query"] = self._destination
            final_step = self._current_state().step
            if final_step != self._evidence_frames[0]:
                self._evidence_frames = (final_step, self._evidence_frames[0])
                self._post_travel_observation_pending = True
        return outcome

    def _state_from_envelope(self, envelope: dict[str, Any]) -> State:
        return replace(super()._state_from_envelope(envelope), task=self._subgoal)

    def _guard(self) -> None:
        self._parent._guard()
        super()._guard()
        if time.perf_counter() >= self._deadline:
            raise EpisodeFinished("subgoal_timeout")

    def _reported_success(self) -> bool:
        # The upstream openai runtime expects this hook on its robot.
        return self.done


class _ScopedRobotView(SimpleNamespace):
    """Expose scoped methods and the documented read-only episode flag."""

    @property
    def done(self) -> bool:
        return self._robot.done


class _PlannerRobotView:
    """Keep geometry routing local to the collaborating planner's Python view."""

    def __init__(self, planner: Any) -> None:
        self._planner = planner

    def __getattr__(self, name: str) -> Any:
        owner = self._planner
        if name in {"segment", "back_project", "region_center", "world_map", "camera_meta", "artifact"}:
            return lambda *args, **kwargs: owner._planner_geometry(name, *args, **kwargs)
        return getattr(owner.robo, name)


class _CoderCells(ArmToolkit):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.last_result: dict[str, Any] = {}
        self.appearance_inspector: Any = None
        self._error_counts: dict[str, int] = {}
        self._read_requests: Counter[tuple[Any, ...]] = Counter()
        self.read_repeat_stop: dict[str, Any] | None = None
        self.useful_outputs: list[str] = []
        self._previewed_samples: set[str] = set()
        self._previews_left = 4
        self.grounded_report: dict[str, Any] | None = None
        self._deferred_finish_once = False
        self._review_notice = False
        self.numeric_evidence: dict[str, dict[str, Any]] = {}
        self._world_maps: dict[tuple[str, int], Any] = {}
        self._globals["finish"] = self._finish_in_cell
        if self.robo._mode is not None:
            allowed = _OBSERVATION_METHODS
            if self.robo._mode == "travel":
                allowed |= {"travel_to"}
            methods = {name: getattr(self.robo, name) for name in allowed}
            if self.robo._mode in {"observe", "travel"}:
                methods["segment"] = self.robo._batch_segment
            self._globals["robo"] = _ScopedRobotView(
                **methods, _robot=self.robo, task=self.robo._subgoal, finish=self._finish_in_cell,
                OPEN=self.robo.OPEN, CLOSE=self.robo.CLOSE, CAMERAS=self.robo.CAMERAS,
            )
            guarded_import = self._builtins["__import__"]

            def import_scoped_robot(name, global_ns=None, local_ns=None, fromlist=(), level=0):
                if name == "robo" and level == 0:
                    return self._globals["robo"]
                return guarded_import(name, global_ns, local_ns, fromlist, level)

            self._builtins["__import__"] = import_scoped_robot

    def _describe_new_samples(self) -> None:
        if self.appearance_inspector is None or self.finish is not None or self.robo.done:
            return
        for row in self.robo._evidence_receipt(limit=None):
            for tag in ("current", "before"):
                frame = row.get(tag, {})
                sid = frame.get("sample_id")
                if (frame.get("found") and frame.get("mask_artifact") and sid not in self.robo._appearance_evidence
                        and len(self.robo._appearance_evidence) < 12):
                    self.robo._appearance_evidence[sid] = self.appearance_inspector(row["camera"], frame)

    def _finish(self, args: dict[str, Any]) -> ArmResult:
        if self.robo._post_travel_observation_pending and not self._deferred_finish_once:
            self._deferred_finish_once = self._review_notice = True
            return ArmResult({"review_required": "Inspect the actual post-travel images before describing new object geometry. Read-only tools now use this return frame; the entry frame remains available as before. Report unknown for unseen parts."})
        pending = any(frame.get("box") is not None and frame["sample_id"] not in self._previewed_samples
                      for row in self.robo._evidence_receipt()
                      if (frame := row.get("current")))
        pending = pending or any(k not in self._previewed_samples for k in self.numeric_evidence)
        if (self.robo._mode in {"observe", "travel"} and args.get("status") in {"success", "failure"}
                and pending and self._previews_left and not self._deferred_finish_once and not self.robo.done):
            self._deferred_finish_once = self._review_notice = True
            return ArmResult({"review_required": "Inspect the measured boxes before ending; correct the point or report uncertainty."})
        if (self.robo._mode == "travel" and args.get("status") == "success"
                and self.robo._travel_receipt is None and not self._deferred_finish_once):
            self._deferred_finish_once = True
            return ArmResult({"review_required": "No coarse route executed. If the requested destination and route are clear, use travel_to with its measured destination sample and relative hover offset. If uncertain, finish stuck with the specific blocker. Do not repeat a grasp or change grip."})
        if self.robo._mode in {"observe", "travel"}:
            try:
                self.grounded_report = self._compile_report(args)
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                return ArmResult({"error": f"Report needs correction: {exc}. Use measurement references for numbers; qualitative summary only."})
        return super()._finish(args)

    def _compile_report(self, args: dict[str, Any]) -> dict[str, Any] | None:
        samples = args.get("samples")
        if samples is None:
            return None  # Existing finish(status, summary) remains supported.
        if not isinstance(samples, list) or len(samples) > 6 or any(not isinstance(x, str) for x in samples):
            raise ValueError("samples must contain at most six actual tool sample IDs")
        unknowns = args.get("unknowns", [])
        if not isinstance(unknowns, list) or len(unknowns) > 6 or any(not isinstance(x, str) or len(x) > 200 for x in unknowns):
            raise ValueError("unknowns must be at most six short explanations")
        values, unavailable = [], []
        for sid in dict.fromkeys(samples):
            try:
                if sid in self.numeric_evidence:
                    value = self.numeric_evidence[sid]
                else:
                    value = next((row for row in self.numeric_evidence.values()
                                  if row.get("source_sample_id") == sid and not row.get("selection") and "plane_fit" not in row), None)
                    if value is None:
                        measured = self._measure_regions({"regions": [{"sample_id": sid}]})
                        if measured.result["unresolved"]:
                            raise ValueError(measured.result["unresolved"][0]["error"])
                        value = next(row for row in self.numeric_evidence.values()
                                     if row.get("source_sample_id") == sid and not row.get("selection") and "plane_fit" not in row)
                values.append(value)
            except (ValueError, TypeError, KeyError, IndexError, StopIteration) as exc:
                unavailable.append({"sample_id": sid[:160], "error": str(exc)[:200]})
        return {"numeric_evidence": values, "unknowns": unknowns, "unresolved_samples": unavailable}

    def _finish_in_cell(self, status: str, summary: str, **report: Any) -> None:
        result = self._finish({"status": status, "summary": summary, **report})
        if result.result.get("error"):
            raise ValueError(result.result["error"])

    def _dispatch(self, name: str, args: dict[str, Any]) -> ArmResult:
        schema = next((t["input_schema"] for t in self.get_tools_spec() if t["name"] == name), {})
        unknown = set(args) - set(schema.get("properties", {})) if schema.get("additionalProperties") is False else set()
        missing = set(schema.get("required", ())) - set(args)
        if schema and not unknown and not missing and name in {"search_guides", "measure_objects", "measure_regions"}:
            frame = None if name == "search_guides" else self.robo._evidence_frames
            key = (name, frame, json.dumps(args, sort_keys=True))
            self._read_requests[key] += 1
            if self._read_requests[key] >= 3:
                self.read_repeat_stop = {"tool": name, "identical_requests": self._read_requests[key], "frame_steps": frame}
                result = self._finish({"status": "stuck", "summary": "Repeated identical read request supplies no new evidence. Return the available observations or original citations; the remaining question is unresolved.",
                    "samples": list(self.numeric_evidence)[-6:], "unknowns": ["Repeated unchanged query; missing information remains uncertain."]})
                result.result["read_repeat_stop"] = self.read_repeat_stop
                self.last_result = result.result
                return result
        if unknown or missing:
            result = ArmResult({"error": f"Tool arguments need correction: unknown={sorted(unknown)}, missing={sorted(missing)}. Use the declared schema."})
        elif name == "search_guides":
            result = ArmResult({"excerpts": self.robo._evidence.search(args["query"])})
        elif name == "measure_objects":
            result = self._measure_objects(args)
        elif name == "measure_regions":
            result = self._measure_regions(args)
        elif name == "travel_to":
            try:
                move = self.robo.travel_to(**args)
            except (ValueError, TypeError) as exc:
                result = ArmResult({"error": f"{type(exc).__name__}: {exc}"})
            else:
                result = ArmResult({"travel": asdict(move)})
        else:
            result = super()._dispatch(name, args)
        if self.robo._post_travel_observation_pending:
            result.result["observation_frames"] = {"current": self.robo._evidence_frames[0], "before": self.robo._evidence_frames[1]}
            result.result["post_travel_images"] = []
            for camera in self.robo.CAMERAS:
                try:
                    result.images.append(self.robo.artifact(self.robo._image_name(camera, "high"), step=self.robo._evidence_frames[0]))
                    result.result["post_travel_images"].append({"feedback_image_number": len(result.images), "camera": camera, "step": self.robo._evidence_frames[0]})
                except (ToolError, OSError, EpisodeFinished) as exc:
                    result.result["post_travel_image_error"] = type(exc).__name__
            self.robo._post_travel_observation_pending = False
        if name == "python" and self.robo._segment_cache:
            self._describe_new_samples()
            rows = self.robo._evidence_receipt()
            result.result.update(scene_evidence=rows, overlapping_descriptions=overlapping_samples(rows))
        if name in {"python", "measure_objects", "measure_regions"} or self._review_notice:
            self._attach_measurement_previews(result)
        if self._review_notice:
            result.result.setdefault("review_required", "Inspect the actual observation/measurement pixels returned here, correct the selection or report uncertainty before ending.")
            self._review_notice = False
        if name not in ("finish", "python"):
            self.last_result = result.result
        error = result.result.get("exception") or result.result.get("error")
        unresolved = result.result.get("unresolved", [])
        if not error and unresolved and all(isinstance(row, dict) and row.get("error") and "frame_step" not in row for row in unresolved):
            requested = args.get("regions", args.get("targets", []))
            if requested and len(unresolved) == len(requested):
                error = unresolved[0]["error"]
        signature = str(error).splitlines()[-1] if error else None
        output = str(result.result.get("stdout", "")).strip()
        if output:
            self.useful_outputs = [*self.useful_outputs, output[-700:]][-3:]
        if signature:
            self._error_counts[signature] = self._error_counts.get(signature, 0) + 1
            if "ScopeConflict:" in signature or self._error_counts[signature] >= 2:
                self._finish({"status": "stuck", "summary": "Tool constraint or repeated error. Assess the returned partial evidence."})
        if name == "python" and self.turn_budget_exhausted:
            result.result["error"] = "Coder cell budget exhausted: call finish to return to the planner"
            if self.robo._mode is not None:
                self._finish({"status": "stuck", "summary": "Python cell budget exhausted. Judge the returned partial evidence."})
        elif name == "python":
            self.last_result = result.result
        return result


    def numeric_preview(self, records: list[dict[str, Any]]) -> bytes:
        from .selection_preview import evidence_montage
        def load(row):
            import numpy as np
            camera, step = row["camera"], row["step"]
            key = (camera, step)
            if key not in self._world_maps:
                self._world_maps[key] = self.robo.world_map(camera, resolution="high", step=step)
            rgb = self.robo.image(camera, resolution="high", step=step)
            mask = None
            if row.get("mask_artifact"):
                with np.load(io.BytesIO(self.robo.artifact(row["mask_artifact"], step=step)), allow_pickle=False) as data:
                    mask = data["array"]
            return rgb, self._world_maps[key], mask
        return evidence_montage(records, load)

    def _attach_measurement_previews(self, result: ArmResult) -> None:
        # These images go only to the worker; the planner keeps its compact receipt.
        if self.robo._mode not in {"observe", "travel"} or self.finish is not None:
            return
        numeric = [row for key, row in self.numeric_evidence.items() if key not in self._previewed_samples][-6:]
        if numeric and self._previews_left:
            try:
                result.images.append(self.numeric_preview(numeric))
            except (ToolError, OSError, ValueError, KeyError, EpisodeFinished) as exc:
                result.result["selection_preview_error"] = type(exc).__name__
            else:
                self._previews_left -= 1
                self._previewed_samples.update(row["sample_id"] for row in numeric)
                result.result["selected_pixel_previews"] = [row["sample_id"] for row in numeric]
        groups: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for row in self.robo._evidence_receipt():
            for tag in ("current", "before"):
                frame = row.get(tag, {})
                if frame.get("box") is not None:
                    groups.setdefault((row["camera"], frame["step"]), []).append(frame)
        for row in self.numeric_evidence.values():
            r0,r1=row["pixel_rows"];c0,c1=row["pixel_cols"]
            groups.setdefault((row["camera"],row["step"]),[]).append({
                "sample_id":row["sample_id"],"box":[c0,r0,c1,r1],"found":False})
        previews=[]
        for (camera, step), samples in groups.items():
            if self._previews_left <= 0:
                break
            if all(s["sample_id"] in self._previewed_samples for s in samples):
                continue
            try:
                png = self.robo.artifact(self.robo._image_name(camera, "high"), step=step)
                preview = measurement_preview(png, samples)
            except (ToolError, OSError, ValueError, EpisodeFinished) as exc:
                result.result["preview_error"] = type(exc).__name__
                continue
            result.images.append(preview)
            self._previews_left -= 1
            self._previewed_samples.update(s["sample_id"] for s in samples)
            previews.append({"camera":camera,"step":step,"sample_ids":[s["sample_id"] for s in samples]})
        if previews:
            result.result["measurement_previews"] = previews

    def _measure_objects(self, args: dict[str, Any]) -> ArmResult:
        if "compare_before" in args and not isinstance(args["compare_before"], bool):
            return ArmResult({"error": "compare_before must be boolean; frames come from the current delegation."})
        targets = args.get("targets", [])
        if not isinstance(targets, list) or not 1 <= len(targets) <= 6:
            return ArmResult({"error": "Provide between one and six target descriptions or pixels."})
        compare = args.get("compare_before", self.robo._evidence_frames[1] is not None)
        frames = self.robo._evidence_frames if compare else self.robo._evidence_frames[:1]
        unresolved = []
        selections = []
        for target in targets:
            try:
                if not isinstance(target, dict):
                    raise ValueError("Each target must be an object description or pixel.")
                unknown = set(target) - {"description", "point", "camera", "selector", "frame"}
                if unknown:
                    raise ValueError("Unsupported target fields: " + ", ".join(sorted(unknown)) + ". Use compare_before for the saved frame; current pixels are frame-local.")
                selector = target.get("selector", "text" if target.get("description") else "point")
                if selector not in {"text", "point"}:
                    raise ValueError("selector must be text or point.")
                point = target.get("point") if selector == "point" else None
                description = target.get("description") if selector == "text" else None
                if (selector == "text" and not description) or (selector == "point" and point is None):
                    raise ValueError("Provide the selected text description or current-image point.")
                selections.append({"selector":selector,"description":target.get("description"),
                                   "point_hint_unused":selector=="text" and target.get("point") is not None})
                requested_frame = target.get("frame")
                if requested_frame not in {None, "current", "before"}:
                    raise ValueError("frame must be current or before.")
                if requested_frame is not None:
                    selected_step = self.robo._evidence_frames[requested_frame == "before"]
                    if selected_step is None:
                        raise ValueError("No saved before frame is available.")
                    target_frames = (selected_step,)
                else:
                    target_frames = frames if selector == "text" else frames[:1]
                if requested_frame is None and point is not None and len(frames) > 1 and frames[1] is not None:
                    unresolved.append({"target": target, "frame_step": frames[1],
                                       "error": "A current-image pixel cannot identify the before-frame instance. Locate it separately."})
                for step in target_frames:
                    if step is not None:
                        self.robo._batch_segment(description, point=point,
                                                 camera=target.get("camera", "agentview"), step=step)
            except (ValueError, TypeError, ToolError) as exc:
                unresolved.append({"target": target, "error": str(exc)[:200]})
        self._describe_new_samples()
        rows = self.robo._evidence_receipt()
        result = {"scene_evidence": rows, "unresolved": unresolved, "selections":selections,
                  "overlapping_descriptions": overlapping_samples(rows)}
        # Give the worker actual numbers before it interprets them or chooses a part filter.
        candidates = [frame["sample_id"] for tag in ("current", "before") for row in rows
                      if (frame := row.get(tag)) and frame.get("found")][:6]
        if candidates:
            stats = self._compile_report({"samples": candidates})
            if stats["numeric_evidence"]:
                result["numeric_evidence"] = stats["numeric_evidence"]
            if stats["unresolved_samples"]:
                result["unresolved_statistics"] = stats["unresolved_samples"]
        return ArmResult(result)

    def _measure_regions(self, args: dict[str, Any]) -> ArmResult:
        regions=args.get("regions")
        if isinstance(regions, list):
            regions = list({json.dumps(region, sort_keys=True): region for region in regions}.values())
        if set(args)-{"regions"} or not isinstance(regions,list) or not 1<=len(regions)<=6:
            return ArmResult({"error":"Provide one to six distinct regions, using sample_id or explicit rows/cols."})
        unresolved=[]
        for region in regions:
            try:
                if not isinstance(region,dict) or set(region)-{"label","camera","frame","rows","cols","sample_id","filters","fit_plane"}:
                    raise ValueError("Use a sample_id, or an explicit frame/camera/rows/cols region.")
                source = prior = None
                filters = region.get("filters")
                fit_plane = region.get("fit_plane", False)
                if "sample_id" in region:
                    if set(region)-{"sample_id","label","filters","fit_plane"}:
                        raise ValueError("sample_id already fixes frame, camera and bounds; do not override them.")
                    sample_id = region["sample_id"]
                    prior = self.numeric_evidence.get(sample_id)
                    if prior is not None:
                        camera, step = prior["camera"], prior["step"]
                        if step not in self.robo._evidence_frames:
                            raise ValueError("The measured region is outside the saved current/before frames.")
                        rows, cols = prior["pixel_rows"], prior["pixel_cols"]
                        selected = prior.get("selection")
                        if selected and "filters" in region and filters != selected:
                            raise ValueError("This region ID keeps its filters. Use the original segmentation ID or explicit rows/cols to choose different pixels.")
                        filters = selected or filters
                        fit_plane = region.get("fit_plane", "plane_fit" in prior)
                    else:
                        self.robo._reuse_read_sample(sample_id)
                        source = next(((row, frame) for row in self.robo._evidence_receipt(limit=None)
                                       for tag in ("current", "before")
                                       if (frame := row.get(tag)) and frame["sample_id"] == sample_id), None)
                        if source is None or not source[1].get("found") or source[1].get("pixel_rows") is None:
                            raise ValueError("Use a saved sample from this delegation's current or before frame with valid bounds, or report uncertainty.")
                        row, frame = source
                        camera, step = row["camera"], frame["step"]
                        rows, cols = frame["pixel_rows"], frame["pixel_cols"]
                else:
                    frame=region.get("frame","current");camera=region.get("camera","agentview")
                    if frame not in {"current","before"} or camera not in self.robo.CAMERAS:
                        raise ValueError("Choose current/before and agentview/wrist.")
                    step=self.robo._evidence_frames[0 if frame=="current" else 1]
                    if step is None:raise ValueError("No saved before frame is available.")
                    rows,cols=region.get("rows"),region.get("cols")
                key=(camera,step)
                if key not in self._world_maps:
                    self._world_maps[key]=self.robo.world_map(camera,resolution="high",step=step)
                rgb=self.robo.image(camera,resolution="high",step=step) if isinstance(filters,dict) and ({"rgb_min","rgb_max"} & set(filters)) else None
                mask_name = (prior or {}).get("mask_artifact") if source is None else source[1].get("mask_artifact")
                mask=None
                if mask_name:
                    import numpy as np
                    with np.load(io.BytesIO(self.robo.artifact(mask_name,step=step)),allow_pickle=False) as data:
                        mask=data["array"]
                stats=region_statistics(self._world_maps[key],rows,cols,self.robo.state(step=step).eef_pos,
                                        rgb=rgb,filters=filters,fit_plane=fit_plane,mask=mask)
                if mask_name:stats["mask_artifact"]=mask_name
                if source:
                    stats.update(source_sample_id=source[1]["sample_id"],source_query=source[0]["query"])
                elif prior is not None:
                    stats.update({k: prior[k] for k in ("source_sample_id", "source_query") if k in prior})
                    stats["clipped"] |= prior.get("clipped", False)
                sid=f"g{step}:{camera}:{stats['pixel_rows']}:{stats['pixel_cols']}"
                if filters or fit_plane or mask_name:
                    options=json.dumps({"filters":filters or {},"fit_plane":fit_plane,"mask_artifact":mask_name},sort_keys=True)
                    sid+="/"+hashlib.sha256(options.encode()).hexdigest()[:12]
                labels=self.numeric_evidence.get(sid,{}).get("requested_labels",[])
                label=str(region.get("label",source[0]["query"] if source else "unlabeled"))[:160]
                if label not in labels:labels=[*labels,label][-6:]
                self.numeric_evidence[sid]={"sample_id":sid,"camera":camera,"step":step,"requested_labels":labels,**stats}
            except (ValueError,TypeError,ToolError,KeyError) as exc:
                unresolved.append({"region":region,"error":str(exc)[:200]})
        return ArmResult({"numeric_evidence":list(self.numeric_evidence.values())[-6:],"unresolved":unresolved})

    def _budget_left(self, used: int) -> bool:
        if used < self.max_turns:
            return True
        self.turn_budget_exhausted = True
        return False

    def get_tools_spec(self) -> list[dict[str, Any]]:
        python, finish = super().get_tools_spec()
        python["description"] = (
            "Run Python in your persistent session with robo, np, math and time. "
            "Returns Python output, exceptions and explicitly requested images. "
            "A cell may execute the complete routine waypoint route; print each Move result "
            "and check reached before advancing. Preserve move_to API defaults unless "
            "the planner specifies otherwise, especially max_steps; short cells do not "
            "require short robot moves. finish(status, summary) returns your report."
        )
        if self.robo._mode is not None:
            python["description"] = (
                "Run Python with robo, np, math and time. Read observations with the documented "
                "robot methods. In travel mode only, call robo.travel_to(source_sample_id=..., height_above_source_m=clearance) "
                "once using a current segmentation sample. "
                "No other robot motion is available. "
                "Report measured facts and any ambiguity with finish."
            )
        finish["description"] = (
            "Return control with the requested measurements and actual execution results. "
            "Include unknowns and blockers. Completion claims alone are insufficient."
        )
        finish["input_schema"]["properties"]["summary"]["description"] = (
            "Compact factual report retaining every requested number, the actual final "
            "EEF pose and reached/remaining-distance results when moved. Distinguish "
            "object measurements from EEF pose. State unknown if unmeasured; do not "
            "replace the data with a claim that the object was found or moved."
        )
        if self.robo._mode == "observe":
            finish["input_schema"]["properties"]["summary"]["description"] = (
                "Use one short line per requested visible fact. Mark uncertain identities or missing evidence. "
                "The host includes measurements from robo.segment."
            )
        if self.robo._mode in {"observe", "travel"}:
            finish["input_schema"]["properties"].update({
                "samples": {"type": "array", "maxItems": 6, "items": {"type": "string"},
                            "description": "Actual tool sample IDs to return. Use a segment ID for standard visible-surface statistics; the host computes them. Use a numeric region ID after filtering. Do not rename a quantile as a centre, rim, edge or contact point."},
                "unknowns": {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 200}}})
            finish["input_schema"]["properties"]["summary"]["description"] = (
                "Short visible facts, uncertainty and which selected region belongs to the requested instance. "
                "The host returns canonical calculations for samples; do not recopy numbers or prescribe contact. "
                "Use samples=[] and unknowns when localization fails.")
        search = {
            "name": "search_guides",
            "description": "Retrieve cited passages from the operating guides using a short query.",
            "input_schema": {"type": "object", "properties": {"query": {"type": "string"}},
                             "required": ["query"], "additionalProperties": False},
        }
        measure = {
            "name": "measure_objects",
            "description": "Measure up to six named objects in the same recorded scene. Retain distinguishing relations. Returns canonical visible-surface statistics and RGB/selected-pixel witnesses before interpretation; these do not certify parts or contact. Returns actual frame-tagged surface samples and explicit pixel row/column ranges. Default to text segmentation when description is supplied. A point is used only with selector=point, or when description is absent. Points apply only to the selected frame (current by default).",
            "input_schema": {
                "type": "object",
                "properties": {
                    "targets": {"type": "array", "minItems": 1, "maxItems": 6, "items": {
                        "type": "object", "properties": {
                            "description": {"type": "string", "description": "Default visual segmentation query. With explicit selector=point it is only an unverified requested label."},
                            "selector": {"type":"string","enum":["text","point"],"description":"Defaults to text when a description is present; select point explicitly only for a visually chosen current-image pixel."},
                            "point": {"type": "array", "description": "Selected-frame high-resolution [row, column], not [x,y]. Defaults to CURRENT. With frame=before choose a separate pixel in that before image; never reuse a current pixel.", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
                            "frame": {"type":"string","enum":["current","before"],"description":"Optional one-frame selection. Otherwise text queries include the available before frame, current points never do."},
                            "camera": {"type": "string", "enum": ["agentview", "wrist"]}},
                        "additionalProperties": False}},
                    "compare_before": {"type": "boolean", "description": "Defaults to including an available before frame for text queries. Current-image point targets are never reused in the before frame. This does not assert instance identity."}},
                "required": ["targets"], "additionalProperties": False},
        }
        numeric = {
            "name":"measure_regions",
            "description":"Compute raw visible-surface statistics, optional RGB/world-z filters and plane fits. Prefer regions=[{sample_id:...}] referencing a visually checked segmentation sample; no coordinate copying needed. Explicit high-resolution rows/cols remain available for a verified subregion. Numbers have frame/ROI witnesses; labels remain unverified, not contact actions.",
            "input_schema":{"type":"object","properties":{"regions":{"type":"array","minItems":1,"maxItems":6,"items":{
                "type":"object","properties":{"sample_id":{"type":"string","description":"Reference a segmentation sample from a saved current/before frame or a numeric region ID from this delegation. A numeric ID preserves its bounds, mask and existing filters; set fit_plane=true to fit on the same pixels."},"label":{"type":"string"},"camera":{"type":"string","enum":["agentview","wrist"]},
                "frame":{"type":"string","enum":["current","before"]},
                "rows":{"type":"array","items":{"type":"integer"},"minItems":2,"maxItems":2,"description":"Row [start,end), in the chosen recorded high-resolution image."},
                "cols":{"type":"array","items":{"type":"integer"},"minItems":2,"maxItems":2,"description":"Column [start,end), same image. Background/occluders are included."}},
                "oneOf":[{"required":["sample_id"]},{"required":["rows","cols"]}],"additionalProperties":False}}},"required":["regions"],"additionalProperties":False}}
        region_schema=numeric["input_schema"]["properties"]["regions"]["items"]["properties"]
        region_schema.update(
            filters={"type":["object","null"],"properties":{
                "z_range":{"type":"array","items":{"type":["number","null"]},"minItems":2,"maxItems":2,"description":"Inclusive world-z [minimum,maximum] in metres, null for an open bound. This filters observed visible pixels only."},
                "rgb_min":{"type":"array","items":{"type":"number","minimum":0,"maximum":255},"minItems":3,"maxItems":3},
                "rgb_max":{"type":"array","items":{"type":"number","minimum":0,"maximum":255},"minItems":3,"maxItems":3}},"additionalProperties":False,
                "description":"Optional visible-sample filters; RGB uses0..255. Returned counts/ranges remain unverified part selection."},
            fit_plane={"type":"boolean","description":"Return a least-squares 3D plane and residuals of selected samples. A fit does not certify semantic identity or a contact surface."})
        if self.robo._mode == "lookup":
            finish["description"] = "Finish after search_guides has retrieved the relevant rules. The planner receives actual cited passages and their section conditions."
            return [search, finish]
        if self.robo._mode == "travel":
            travel = {
                "name": "travel_to",
                "description": "Hover over the measured DESTINATION with fixed grip. For a carry, select the receiver, not the held item. The ID fixes target x/y; specify only vertical clearance above its surface. If destination identity is unresolved, return evidence without motion.",
                "input_schema": {
                    "type": "object", "properties": {
                        "source_sample_id": {"type":"string","description":"Current sample ID of the destination you are moving to. For a carry this is the receiver, not the payload."},
                        "height_above_source_m": {"type":"number","exclusiveMinimum":0,
                                       "description":"Positive vertical distance above the measured source surface in metres; not displacement from EEF and not absolute world z. The host keeps target x/y at the measured source."},
                        "travel_z": {"type":"number",
                                     "description":"Optional ABSOLUTE world z for the cruise corridor, not clearance or lift distance. Omit to use max(start EEF z, final hover z). Must clear both."}},
                    "required": ["source_sample_id", "height_above_source_m"], "additionalProperties": False},
            }
            return [measure, numeric, search, travel, python, finish]
        if self.robo._mode is not None:
            return [measure, numeric, search, python, finish]
        return [python, finish]

    def _python(self, code: str) -> ArmResult:
        # Interrupt Python loops at a line boundary. An in-flight primitive is
        # allowed to return before the caller can issue another robot command.
        deadline = self.robo._deadline

        def trace(frame: Any, event: str, arg: Any) -> Any:
            if event == "call":
                if not frame.f_code.co_filename.startswith("<cell "):
                    return None
                # CPython can emit no repeated line event for a single-line loop.
                frame.f_trace_opcodes = True
                return trace
            if event in {"opcode", "return"} and (
                time.perf_counter() >= deadline or self.robo._parent._stop_reason is not None
            ):
                raise EpisodeFinished("subgoal_timeout")
            return trace

        previous = sys.gettrace()
        sys.settrace(trace)
        try:
            return super()._python(code)
        finally:
            sys.settrace(previous)


class CoderPlannerToolkit(ArmToolkit):
    """Top-level tools, including one budgeted, synchronous delegation."""

    def __init__(self, robo: LiberoRobot, *, coder: CoderConfig, out_dir: Path, **kwargs: Any):
        super().__init__(robo, **kwargs)
        if coder.route_observations and self.arm != "cells":
            raise ValueError("Observation routing requires the cells arm")
        self.coder = coder
        self.out_dir = out_dir / "delegations"
        self.delegations: list[dict[str, Any]] = []
        self._standalone_delegations = 0
        self._frame_delegations: Counter[int] = Counter()
        self.policy_deadline = 0.0
        self._evidence = EvidenceBook(self.workspace / "guides")
        self._last_action_before: int | None = None
        self._last_action_feedback: dict[str, Any] | None = None
        self._observed_frames: set[int] = set()
        self._measurement_reason = ""
        self._contact_geometry = False
        self._fallback_reasons: dict[int, str] = {}
        self._measurement_frame: int | None = None
        self._blocked_geometry: dict[str, Any] | None = None
        self._measurement_methods: Counter[str] = Counter()
        if coder.route_observations:
            self._globals["robo"] = _PlannerRobotView(self)
            original_import = self._builtins["__import__"]
            def planner_import(name, global_ns=None, local_ns=None, fromlist=(), level=0):
                if name == "robo" and level == 0:
                    return self._globals["robo"]
                return original_import(name, global_ns, local_ns, fromlist, level)
            self._builtins["__import__"] = planner_import


    def get_tools_spec(self) -> list[dict[str, Any]]:
        tools = super().get_tools_spec()
        if not self.coder.scoped:
            return [*tools, CODER_TOOL]
        python = tools[0]
        python["description"] = (
            "Execute Python for precise contact or escalation. Variables persist. "
            "Print needed values. Put routine post-action scene questions together in one observe_after "
            "report. Use robo.show for precision contact or when resolving a concrete conflict."
        )
        python["description"] += (
            " Delegate routine numerical/visual data gathering to coder_4b, including object and reference "
            "geometry and repeated visible observations during recovery. Keep exact contact geometry and controller "
            "calibration with your own contact decision. Put one batched local "
            "question in observe_after when new read-only evidence is needed after your action. Do not first "
            "write an exploratory measurement script yourself. A direct numerical batch is a fallback after "
            "one focused worker clarification remains inadequate. An existing reliable single move can stay here.")
        python["input_schema"]["properties"]["observe_after"] = {
            "type": "string", "minLength": 1,
            "description": "Batch the routine visible object/state measurements needed after your contact or recovery action. The worker sees before/current images and actual execution output; you retain contact judgment. Omit if existing evidence is sufficient."
        }
        python["input_schema"]["properties"]["evidence_images"] = {
            "type": "boolean", "description": "With observe_after, request one compact RGB/actual-selected-pixel witness image. Use for part geometry that informs contact; omit for routine coarse facts."
        }
        if self.coder.route_observations:
            python["input_schema"]["properties"]["measurement_reason"] = {
                "type": "string", "minLength": 1,
                "description": "For direct numerical fallback, explain the gap in current 4B evidence. With contact_geometry=true, identify the exact next contact decision that needs this measurement."
            }
            python["input_schema"]["properties"]["contact_geometry"] = {
                "type": "boolean",
                "description": "Direct one-cell measurement for the exact next contact decision, such as gripper calibration or final alignment. Requires measurement_reason. Leave routine visible observations with coder_4b."
            }
        schema = CODER_TOOL["input_schema"]
        scoped = {
            **CODER_TOOL,
            "description": "Delegate guide lookup, semantic identification, batch observation, or a coarse hover route. For travel always supply grip=open or hold.",
            "input_schema": {
                **schema,
                "required": ["subgoal", "mode"],
                "properties": {
                    **{k: v for k, v in schema["properties"].items() if k != "target_xyz"},
                    "evidence_images": {"type":"boolean", "description":"Request one compact image of the exact RGB pixels used in the numerical evidence. Useful for judging named parts, occlusion or sparse data before contact; omit routine coarse facts."},
                    "guide_query": {"type":"string","description":"Optional concise operating-rule question. The tool retrieves cited original passages before worker reasoning, alongside scene evidence; no need for a separate guide call."},
                    "mode": {"type": "string", "enum": ["observe", "travel", "lookup"],
                             "description": "observe: read-only scene measurements AND guide retrieval. travel: coarse motion AND useful scene/guide evidence. lookup: guide text ONLY, no images or scene measurements. For combined rules+scene requests choose observe or travel."},
                    "grip": {"type": "string", "enum": ["open", "hold"],
                             "description": "Required fixed grip command for travel."},
                    "destination": {"type": "string", "minLength": 1, "maxLength": 160,
                             "description": "Travel only. Short visible description of the destination (the receiver during a carry, not the held object). Use this or destination_sample_id. Travel can only use a current sample grounded with this exact description."},
                    "destination_sample_id": {"type": "string", "minLength": 1,
                             "description": "Travel only. Optional segmentation ID you verified as the destination in the unchanged current frame. Prevents substituting another instance. Do not pass a historical or numeric region ID."},
                },
            },
        }
        return [*tools, scoped]

    def _budget_left(self, used: int) -> bool:
        return super()._budget_left(used + self._standalone_delegations)

    def _planner_geometry(self, name: str, *args: Any, **kwargs: Any) -> Any:
        step = self.robo._current_state().step
        reason = self._measurement_reason or self._fallback_reasons.get(step, "")
        if not self._contact_geometry and (step not in self._observed_frames or not reason):
            next_step = ("Ask coder_4b for the needed current-frame evidence first." if step not in self._observed_frames else
                         "4B already observed this frame. Reuse its data, or explain the concrete gap with measurement_reason; do not repeat the worker merely to authorize a read.")
            self._blocked_geometry = {"frame_step": step, "method": name,
                "next_step": next_step + " Images remain available. Do not repeat any preceding physical actions."}
            raise ValueError(next_step)
        if not self._contact_geometry:
            self._fallback_reasons[step] = reason
        self._measurement_frame = step
        self._measurement_methods[name] += 1
        return getattr(self.robo, name)(*args, **kwargs)

    def _dispatch(self, name: str, args: dict[str, Any]) -> ArmResult:
        if name != "python" or not self.coder.route_observations:
            return self._dispatch_action(name, args)
        reason = args.get("measurement_reason", "")
        if not isinstance(reason, str) or ("measurement_reason" in args and not reason.strip()):
            return ArmResult({"error": "measurement_reason must explain a concrete evidence gap"})
        contact_geometry = args.get("contact_geometry", False)
        if type(contact_geometry) is not bool or (contact_geometry and not reason.strip()):
            return ArmResult({"error": "contact_geometry must be a boolean and requires a specific measurement_reason"})
        self._measurement_reason = reason.strip()
        self._contact_geometry = contact_geometry
        self._blocked_geometry = None
        self._measurement_methods.clear()
        self._measurement_frame = None
        before = self.robo._current_state().step
        ledger_start = len(self.robo._ledger)
        try:
            result = self._dispatch_action(name, args)
            if self.robo._current_state().step != before:
                self._last_action_before = before
                self._last_action_feedback = self._action_feedback(result, ledger_start)
            if self._blocked_geometry:
                result.result["observation_required"] = self._blocked_geometry
            if self._measurement_methods:
                result.result["measurement_fallback"] = {
                    "frame_step": self._measurement_frame,
                    "scope": "contact_geometry" if contact_geometry else "worker_evidence_gap",
                    "methods": dict(self._measurement_methods),
                }
            return result
        finally:
            self._measurement_reason = ""
            self._contact_geometry = False

    def _action_feedback(self, result: ArmResult, ledger_start: int) -> dict[str, Any]:
        return {"stateful_tools": dict(Counter(r.tool for r in self.robo._ledger.records[ledger_start:] if r.stateful)),
                **{key: str(result.result[key])[-1600:] for key in ("stdout", "exception", "error", "value") if result.result.get(key)}}

    def _dispatch_action(self, name: str, args: dict[str, Any]) -> ArmResult:
        if name == CODER_TOOL["name"]:
            if not self._budget_left(self._cell_index):
                return ArmResult({"error": "call budget exhausted: call finish"})
            return self._delegate(args, embedded=False)
        if name == "python" and self.coder.scoped and "evidence_images" in args:
            if type(args["evidence_images"]) is not bool or (args["evidence_images"] and "observe_after" not in args):
                return ArmResult({"error": "evidence_images is a boolean used with observe_after"})
        if name != "python" or not self.coder.scoped or "observe_after" not in args:
            return super()._dispatch(name, args)
        question = args["observe_after"]
        if not isinstance(question, str) or not question.strip():
            return ArmResult({"error": "observe_after must be a nonempty observation request"})
        index = self._cell_index
        try:
            before_step = self.robo._current_state().step
        except Exception:
            before_step = None
        ledger_start = len(self.robo._ledger)
        result = super()._dispatch(name, args)
        if self._cell_index > index and not self.robo.done and not self.robo._truncated:
            report = self._delegate(
                {"mode": "observe", "subgoal": question, "evidence_images": args.get("evidence_images", False)}, embedded=True, before_step=before_step,
                action_feedback=self._action_feedback(result, ledger_start),
            )
            if report.compact:
                limit = min(8_000, max(3_000, 10_500 - compact_size(result.result)))
                result.result = {"observation": compact_receipt(report.result, limit), **result.result}
                result.compact = True
            else:
                result.result["observation"] = report.result
            result.images.extend(report.images)
        return result

    def _delegate(
        self, args: dict[str, Any], *, embedded: bool, before_step: int | None = None,
        action_feedback: dict[str, Any] | None = None,
    ) -> ArmResult:
        if self.robo.done:
            return ArmResult({"status": "episode_finished", "environment_terminated": True})

        started = time.perf_counter()
        deadline = min(started + self.coder.budget_s, self.policy_deadline)
        if deadline <= started or self.robo._stop_reason is not None:
            return ArmResult({"error": "episode budget exhausted"})
        run_dir = self.out_dir / f"{len(self.delegations) + 1:03d}"
        record: dict[str, Any] = {"tool": CODER_TOOL["name"], "run": run_dir.name, "status": "invalid_request"}
        self.delegations.append(record)
        if not embedded:
            self._standalone_delegations += 1
        if self.coder.scoped:
            record["embedded"] = embedded
            record["mode"] = args.get("mode")
        try:
            fields = self._subgoal_args(args)
            if isinstance(fields, str):
                return ArmResult({"error": fields})
            if self.coder.route_observations and fields.get("mode") in {"observe", "travel"}:
                if before_step is None:
                    before_step = self._last_action_before
                if action_feedback is None:
                    action_feedback = self._last_action_feedback
            if before_step is not None:
                fields["before_step"] = before_step
            if action_feedback is not None:
                fields["action_feedback"] = action_feedback
            attempt = None
            if fields.get("mode") in {"observe", "travel"}:
                state = self.robo._current_state()
                attempt = self._frame_delegations[state.step]
                if attempt >= 2:
                    payload = {
                        "status": "escalation_required", "frame_step": state.step,
                        "summary": "Two scene delegations already used this unchanged frame. Reuse their evidence; resolve the remaining uncertainty with one direct observation batch before further contact. Do not repeat this delegation.",
                        "environment_terminated": False,
                        "observed_state": {"step": state.step, "eef_pos": list(state.eef_pos),
                                           "eef_quat": list(state.eef_quat), "gripper_opening": state.gripper_opening},
                    }
                    record.update(payload, python_cells=0, host_only=True)
                    return ArmResult(payload)
                self._frame_delegations[state.step] += 1
            try:
                payload = self._run_coder(run_dir, fields, deadline, record)
            except Exception as exc:  # Keep the planner able to recover after a worker error.
                payload = {
                    "status": "coder_error",
                    "error_type": type(exc).__name__,
                    "summary": "Coder did not finish; judge the current state before acting.",
                    "environment_terminated": bool(self.robo.done),
                }
            if attempt is not None:
                payload["same_frame_attempt"] = attempt + 1
                payload["same_frame_attempts_left"] = 1 - attempt
            # A tool receipt, not a subgoal judge: claims may disagree with the live pose.
            try:
                state = self.robo.state()
            except Exception as exc:
                payload["observation_error"] = type(exc).__name__
            else:
                payload["observed_state"] = {
                    "step": state.step,
                    "eef_pos": list(state.eef_pos),
                    "eef_quat": list(state.eef_quat),
                    "gripper_opening": state.gripper_opening,
                }
            if attempt is not None and "observed_state" in payload:
                self._observed_frames.add(payload["observed_state"]["step"])
                if self.coder.route_observations and fields.get("mode") == "travel" and payload.get("entry_frame_step") is not None:
                    self._last_action_before = payload["entry_frame_step"]
                    self._last_action_feedback = {"coarse_route": payload.get("travel", {})}
            images = []
            if fields.get("evidence_images") and payload.get("evidence_preview"):
                try:
                    images.append((run_dir / "evidence-preview.png").read_bytes())
                except OSError as exc:
                    payload["evidence_preview_error"] = type(exc).__name__
            record.update(payload)
            if self.coder.route_observations:
                return ArmResult(compact_receipt(payload), images=images, compact=True)
            return ArmResult(payload, images=images)
        finally:
            record["elapsed_s"] = round(time.perf_counter() - started, 3)

    def _subgoal_args(self, args: dict[str, Any]) -> dict[str, Any] | str:
        fields: dict[str, Any] = {}
        for key in ("subgoal", "success_condition", "guide_query"):
            value = args.get(key, "")
            if not isinstance(value, str):
                return f"{key} must be a string"
            fields[key] = value.strip()
        if not fields["subgoal"]:
            return "provide a nonempty subgoal"

        if self.coder.scoped:
            if type(args.get("evidence_images", False)) is not bool:
                return "evidence_images must be a boolean"
            fields["evidence_images"] = args.get("evidence_images", False)
            if "target_xyz" in args:
                return "Scoped travel measures its own target; execute an already known move in your contact cell."
            mode, grip = args.get("mode"), args.get("grip")
            if mode not in ("observe", "travel", "lookup"):
                return "mode must be observe, travel or lookup"
            if mode == "travel" and grip not in ("open", "hold"):
                return "travel requires grip=open or grip=hold"
            if "destination_sample_id" in args:
                anchor = args["destination_sample_id"]
                if mode != "travel" or not isinstance(anchor, str) or not anchor.strip():
                    return "destination_sample_id is a nonempty current segmentation ID used only for travel"
                fields["destination_sample_id"] = anchor.strip()
            if "destination" in args:
                destination = args["destination"]
                if mode != "travel" or not isinstance(destination, str) or not 0 < len(destination.strip()) <= 160:
                    return "destination is a short visual description used only for travel"
                if "destination_sample_id" in fields:
                    return "Provide either destination or destination_sample_id, not both"
                fields["destination"] = destination.strip()
            if mode == "travel" and self.coder.route_observations and not (
                    fields.get("destination") or fields.get("destination_sample_id")):
                return "Travel requires destination (the receiver to move toward) or a verified current destination_sample_id"
            fields.update(mode=mode, grip=grip)
        target = args.get("target_xyz")
        if target is not None:
            if (
                not isinstance(target, list)
                or len(target) != 3
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in target)
            ):
                return "target_xyz must be three finite coordinates in world metres"
            fields["target_xyz"] = target
        return fields

    def _run_coder(
        self, run_dir: Path, fields: dict[str, Any], deadline: float, record: dict[str, Any],
    ) -> dict[str, Any]:
        import httpx

        batch_observation = fields.get("mode") == "observe"
        self._evidence.excerpts = []
        if fields.get("guide_query"):
            self._evidence.search(fields["guide_query"])
        anchor = fields.get("destination_sample_id")
        destination = fields.get("destination")
        robo = _SubgoalRobot(self.robo, fields["subgoal"], deadline, mode=fields.get("mode"),
                            grip=fields.get("grip"), target=fields.get("target_xyz"), evidence=self._evidence,
                            destination_sample_id=anchor, destination=destination)
        worker = _CoderCells(
            robo,
            arm="cells",
            workspace=run_dir / "workspace",
            images="on-demand",
            feedback="pure",
            max_turns=self.coder.max_cells,
        )
        try:
            state = robo.state()
            if anchor is not None:
                robo._evidence_frames = (state.step, None)
                robo._reuse_read_sample(anchor)
                sample = robo._travel_sample(anchor)
                if sample is None or not sample.found or sample.world_xyz is None:
                    record.update(host_only=True, python_cells=0)
                    return {"status": "destination_unavailable", "route_status": "not_executed",
                            "frame_step": state.step, "destination_sample_id": anchor,
                            "summary": "The destination reference is unavailable in the current frame. Observe a current candidate or resolve it directly before moving."}
            images = []
            for camera in (() if fields.get("mode") == "lookup" else robo.CAMERAS):
                path = run_dir / f"{camera}.png"
                path.write_bytes(robo.artifact(robo._image_name(camera, "high")))
                images.append(path)
            before_step = fields.get("before_step")
            has_before = False
            if before_step is not None and 0 <= before_step < state.step:
                before = run_dir / "before-agentview.png"
                try:
                    data = robo.artifact(robo._image_name("agentview", "high"), step=before_step)
                except (FileNotFoundError, ToolError):
                    pass
                else:
                    before.write_bytes(data)
                    images.append(before)
                    has_before = True
            robo._evidence_frames = (state.step, before_step if has_before else None)
            guides = self.workspace / "guides"
            guide_note = ""
            if not batch_observation and guides.is_dir():
                shutil.copytree(guides, worker.workspace / "guides")
                guide_note = (
                    "\nOperating guides are available through Python open() under workspace guides/."
                )
            requested_output = fields["success_condition"] or "(use the local request)"
            state_context = (f"Current robot state: eef_pos={state.eef_pos} (world metres), "
                             f"eef_quat={state.eef_quat}, gripper_opening={state.gripper_opening} m.")
            api = api_reference(LiberoRobot, primitives=robo._primitives)
            if self.coder.scoped:
                allowed = _OBSERVATION_METHODS | {"task"}
                if fields["mode"] == "travel":
                    allowed |= {"travel_to"}
                api = api_reference(_SubgoalRobot, allowed=allowed)
            prompt = (
                "You control the live LIBERO robot for one subgoal from the top-level planner. "
                "Execute the local request and return concise measurements, observations "
                "or a blocker. Use short purposeful Python cells with the documented robo "
                "methods, persistent variables, and images requested through robo.show(). "
                "robo is the predefined live robot object; use it directly. np, math, time "
                "and finish are also predefined. Report actual move results and final "
                "coordinates, including any remaining distance. "
                "For perception requests leave the robot where it is. For coarse moves "
                "preserve the requested grip and stop before contact. The first two attached images "
                f"(in order: {', '.join(robo.CAMERAS)}) are from the current scene. "
                + (f"The third image is the fixed agentview BEFORE the action at step {before_step}. "
                   if has_before else "")
                + f"You have at most {self.coder.max_cells} Python cells. "
                "Return your report with the finish tool or finish(status, summary) "
                "inside Python as your final statement. Other robot operations use robo "
                "methods. Print useful measurements as soon as they are available. For a simple "
                "request, gather and return the result in one cell when possible. Avoid "
                "repeated searches after adequate evidence. Never invent unmeasured values; "
                "report them as unknown. Report useful numbers and uncertainty. Your report is a heuristic "
                "for the planner to judge. If blocked, report what changed. robo.done is "
                "the simulator's overall episode flag.\n"
                "\n\n# Robot API\n"
                + api
                + "\n\n"
                + knowledge_text("libero", primitives=robo._primitives)
                + "\n\n# Current delegation\n"
                f"Subgoal from planner: {fields['subgoal']}\n"
                f"Requested output or stopping point: {requested_output}\n"
                f"Verified target world position (if supplied): {fields.get('target_xyz')}\n"
                f"Current robot state: {state!r}{guide_note}\n"
                "\nAPI reminders: use robo.segment('visual description', camera='agentview'); "
                "segment has no resolution argument. When the planner gives an interior "
                "pixel in the high-resolution image, use "
                "robo.segment(point=(row, col), camera=the_supplied_camera) with no prompt "
                "to ground the chosen object. Retain that camera/pixel or segment box "
                "with the measured world position so the planner can check identity. "
                "Do not silently substitute a different candidate if grounding fails. "
                "Its .world_xyz is ALREADY a world [x,y,z] "
                "in metres; use it directly after checking found. Its box is "
                "[xmin,ymin,xmax,ymax]; pixel row comes from y, column from x. "
                "back_project(row, col, camera='agentview', resolution='high') "
                "takes TWO pixel coordinates and returns .world_xyz. Never pass "
                "three world coordinates to back_project. For many pixels, load "
                "wm = robo.world_map(camera='agentview', resolution='high') once "
                "and use NumPy indexing, e.g. wm[rows, cols], for local calculations. "
                "Do not loop over back_project calls for an image region; each is "
                "a separate robot query. Use back_project only for a few anchors. "
                "A mask median is a "
                "visible surface point, not necessarily a container opening centre. "
                "Preserve the planner's parameters and otherwise use API defaults; "
                "do not shorten max_steps or relax tol just to finish early. "
                "For move_to, copy .reached, .final_eef_pos and .final_dist_m "
                "unchanged into your report. If not reached, report incomplete "
                "and the remaining distance instead of claiming completion. "
                "Gripper opening alone cannot confirm a held object; inspect the "
                "requested camera image and report uncertainty when unclear. "
                "On a code error, fix the "
                "failing expression using the API instead of repeating it. "
                "Print the useful result immediately and finish your report in "
                "the same cell when sufficient. Your final report must retain the "
                "requested numerical data, not just a completion claim."
            )
            if batch_observation or (self.coder.scoped and fields.get("mode") == "travel"):
                before_view = f"Image 3 is agentview BEFORE the action at step {before_step}." if has_before else ""
                role = "OBSERVE: read only." if batch_observation else "TRAVEL: coarse hover only with the planner-selected fixed grip."
                prompt = (
                    f"{role} Images 1 and 2 are agentview and wrist at step {state.step}. "
                    f"{before_view} Use the predefined robo object directly.\n"
                    f"Question: {fields['subgoal']}\n"
                    f"Requested output or stopping point: {requested_output}\n"
                    f"{state_context}\n"
                    "Begin with measure_objects using short visual descriptions and selector=text; do not guess pixel coordinates before inspecting the text-grounded result. Use selector=point only to correct a concrete wrong region, and check its returned box. A nearly whole-view region is not a localized object merely because its score is high. Return uncertainty if it cannot be isolated. "
                    "Keep the complete requested identity in mind. For measure_objects choose a compact visual noun phrase "
                    "in the camera where the object is clearest; use visible category, colour/shape and necessary spatial relations. "
                    "Do not pack time, intended actions, exclusions or desired results into a segmentation query. "
                    "Judge identity from the actual selected pixels/appearance evidence rather than assuming the query succeeded. "
                    "Batch the relevant targets. Read the supplied pixel_rows and pixel_cols. "
                    "Python and the predefined robo object remain available for additional calculations. "
                    "Use the default resolution. For movement compare the same instance and camera, "
                    "passing step for the before frame. measure_objects includes the available before "
                    "frame by default. Paired coordinates are visible surface samples. "
                    "Use both frames to judge identity and movement. With finish(status, summary), give "
                    "one short line per requested visible fact. Mark uncertainty and missing evidence. "
                    "Leave fine reachability judgments to the planner. Include useful findings from other "
                    "tools. The host forwards segmentation results, so omit repeated coordinates. "
                    "Track the requested instance across supplied views: preserve distinctive appearance and location, including when it moves or becomes occluded. A segmentation label or score is not identity proof; another similar object remaining at its old position must not silently replace it. "
                    "Same query text alone does not establish the same instance. Return unknown when "
                    "a held/settled conclusion lacks visible evidence.\n"
                    "Recent samples: reuse saved source IDs for read-only statistics only when their step is current/before; older entries are context, not current geometry. " + json.dumps(self._evidence.recent()) + "\n\n" + api
                )
                if fields.get("mode") == "travel":
                    prompt += (
                        "\nUse the travel_to TOOL after checking the destination, not the object being carried. "
                        "Supply its ID in source_sample_id and height_above_source_m=the_requested_clearance. "
                        "The destination fixes x/y; do not pass a displacement. Omit travel_z unless a different "
                        "clear corridor is needed: travel_z is ABSOLUTE world z, while height_above_source_m is relative "
                        "to the source. The default corridor clears both the actual start and hover target. "
                        "No other motion, gripper or orientation change is allowed. If identity or route "
                        "clearance is uncertain, return the measurements and a specific unknown without motion. "
                        "Do not write Python to recopy existing statistics, compute report formatting or wrap "
                        "this ordinary route. Python remains available for calculations outside the tools. "
                        "A returned route is final for this delegation; finish with the actual result and "
                        "one sample for each useful observed target. The host attaches the route result. "
                        "After travel_to, its feedback includes actual new camera views and observation_frames. "
                        "Read-only tools then use that new current frame; entry images are before. "
                        "You may measure useful post-travel facts without a second route. Never substitute gripper coordinates for an unmeasured object part.\n"
                    )
            if anchor is not None:
                prompt += (f"\nPlanner verified destination {anchor} at this frame: {sample.world_xyz} "
                           "world metres. Use exactly this ID for travel_to; do not reselect the receiver. "
                           "If the approach or requested clearance is uncertain, return evidence without motion.\n")
            elif destination is not None:
                prompt += ("\nThe only allowed travel destination is " + json.dumps(destination) +
                           ". First use this exact text as description in measure_objects "
                           "(selector=text, frame=current). Inspect the returned destination pixels. "
                           "Use that sample for travel, never a payload or background sample. "
                           "If destination identity or clearance remains uncertain, finish without moving.\n")
            if fields.get("guide_query"):
                prompt += "\nRequested operating rules and initial cited passages: " + json.dumps(self._evidence.excerpts) + "\n"
            if fields.get("mode") != "lookup":
                prompt += ("\nIf the planner asks operating-guide questions in this same request, "
                           "use search_guides and retain the source conditions. The host returns "
                           "those actual excerpts alongside your scene measurements.\n")
            if fields.get("mode") == "lookup":
                excerpts = self._evidence.search(fields["subgoal"])
                prompt = (
                    "Retrieve operating-guide evidence for the planner's local question. "
                    "Summarize the relevant rules with source and line references. Keep the scene/frame "
                    "applicability condition with every numerical example. If that condition is "
                    "unknown for the current scene, report the example with its condition. "
                    "Use search_guides to refine the query if needed. Finish with a short report. "
                    "The planner chooses robot actions.\nQuestion: " + fields["subgoal"]
                    + "\nRequested output: " + requested_output
                    + "\n" + state_context
                    + "\nInitial excerpts: " + json.dumps(excerpts)
                )
            if fields.get("mode") in {"observe", "travel"}:
                prompt += ("\nMeasurement tools can show the actual selected image regions with sample-ID boxes. "
                           "Green means the segment passed its score threshold, not that identity is correct; "
                           "orange is an unverified region or low-confidence candidate. Coordinates remain those of the original image. "
                           "Use one short grounding-only call first, inspect the returned boxes, then move or finish. "
                           "Do not finish inside the first measurement cell before seeing its feedback. "
                           "If the box is the wrong instance, select an interior point of the requested object "
                           "using point=[row,col], or return a specific uncertainty. Choose frame=before only with a separately inspected before-image pixel; no automatic pixel correspondence.\n")
            if fields.get("mode") in {"observe", "travel"}:
                prompt += ("\nFor requested numerical statistics prefer measure_regions with sample_id from measure_objects, after inspecting that instance's box. Do not guess or recopy pixel ranges when a sample ID exists. Default to text descriptions in measure_objects; use selector=point explicitly only to correct a concrete wrong instance. "
                           "For a sample_id it uses the aligned segmentation mask when available, excluding pixels outside that mask; explicit rectangles remain unverified selections. A correct mask can still include several parts or miss occluded surfaces. It computes visible-depth bounds, quantiles and median-to-EEF offsets. For selected visible parts, use its filters (world-z in metres and RGB bounds in0..255) and fit_plane for deterministic plane normals/residuals. "
                           "These operations bind RGB and depth to the same recorded camera/frame and avoid manual array indexing. Use Python for calculations outside these operations. "
                           "A whole-object rectangle does not isolate a named part; inspect the selected bounds/counts and return unknown when a requested part cannot be separated. "
                           "A plane fit describes selected pixels, not object identity, support contact or an action. Inspect the region; background and occluders count. "
                           "Do not invent dimensions or convert surface medians into object centres. The host forwards these numbers; omit them from your narrative.\n")
            if fields.get("mode") in {"observe", "travel"}:
                prompt += ("\nFinish with samples=[actual_tool_sample_id,...] and a short qualitative summary. "
                           "For each segment ID the host computes canonical visible-surface statistics automatically, "
                           "so another measure_regions call is needed only for a filtered selection or plane fit. "
                           "Return that numeric region ID after filtering. Never copy numbers or construct field paths. "
                           "Do not rename a whole-mask median as an interior centre or front edge, or its minimum as a rim. "
                           "If the requested part is not isolated or visible, mark it unknown. Selected-pixel statistics "
                           "are not contact points, safe action targets or proof of holding/support. The planner chooses contact.\n")
            if fields.get("action_feedback") is not None:
                prompt += ("\nActual preceding Python execution (tool calls are not object-state proof): "
                           + json.dumps(fields["action_feedback"]) + "\n"
                           "The question may describe an intended action that was skipped or failed. "
                           "Use the actual execution output and images. Primitive success is not proof "
                           "of object identity, holding or settling.\n")
            if self.coder.appearance_evidence:
                from .appearance import describe_sample
                worker.appearance_inspector = lambda camera, frame: describe_sample(
                    robo, camera, frame, base_url=self.coder.base_url, model=CODER_MODEL,
                    deadline=deadline, out_dir=run_dir / "appearance")
                prompt += ("\nMeasured frames may include appearance_evidence: a separate blind description of actual selected RGB pixels, "
                           "without the requested target name. This is fallible evidence, not a verified identity. Compare its visible content "
                           "and readable text with the local request. A different object/background or uncertainty requires one focused "
                           "correction with an appropriate camera/point, or an explicit unknown. Do not repeatedly rephrase an already wrong "
                           "selection. Never infer holding/contact from a caption.\n")
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return {"status": "subgoal_timeout", "environment_terminated": bool(robo.done)}
            with httpx.Client(trust_env=False) as client:
                def post(url: str, body: dict[str, Any], timeout_s: float) -> tuple[int, Any]:
                    response = client.post(url, json=body, timeout=timeout_s)
                    try:
                        return response.status_code, response.json()
                    except ValueError:
                        return response.status_code, response.text

                request_settings = {"model": CODER_MODEL, "max_tokens": 8192,
                                    "temperature": 1.0, "top_p": 0.95, "top_k": 20,
                                    "enable_thinking": self.coder.thinking}
                (run_dir / "request_settings.json").write_text(json.dumps(request_settings, indent=2) + "\n")
                generation = run_openai_agent(
                    prompt,
                    images,
                    worker,
                    model=CODER_MODEL,
                    base_url=self.coder.base_url,
                    api_key=None,
                    max_turns=self.coder.max_cells,
                    budget_s=remaining,
                    out_dir=run_dir,
                    max_tokens=8192,
                    tool_choice="required",
                    temperature=1.0,
                    extra_body={
                        "top_p": 0.95, "top_k": 20, "parallel_tool_calls": False,
                        "chat_template_kwargs": {"enable_thinking": self.coder.thinking},
                    },
                    retries=1,
                    transport=post,
                    should_stop=lambda: (
                        robo.done or robo._truncated or self.robo._stop_reason is not None
                    ),
                )
            finished = worker.finish or {}
            summary = str(finished.get("summary", "")).strip()
            if batch_observation and len(summary) > 1200:
                summary = summary[:1200].rpartition("\n")[0] or "Observation text exceeded the report limit."
                summary += "\nAdditional observations omitted."
            elif not batch_observation:
                summary = summary[:600]
            if robo.done:
                status = "episode_finished"
            elif time.perf_counter() >= deadline or generation["status"] == "timeout":
                status = "subgoal_timeout"
            elif worker.turn_budget_exhausted:
                status = "subgoal_cell_limit"
            elif finished.get("status") in {"success", "failure", "stuck"}:
                status = "reported_" + finished["status"]
            elif generation["status"] == "error":
                status = "coder_error"
            else:
                status = "incomplete"
            payload: dict[str, Any] = {"status": status, "environment_terminated": bool(robo.done)}
            if worker.read_repeat_stop:
                payload["read_repeat_stop"] = worker.read_repeat_stop
            if self.coder.scoped:
                payload["frame_step"] = robo._evidence_frames[0]
                if state.step != robo._evidence_frames[0]:
                    payload["entry_frame_step"] = state.step
                if robo._evidence_frames[1] is not None:
                    payload["before_step"] = robo._evidence_frames[1]
                if fields.get("mode") == "travel":
                    route = robo._travel_receipt
                    payload["route_status"] = "not_executed" if route is None else "reached" if route["reached"] else "stopped_short"
                if robo._travel_receipt is not None:
                    payload["travel"] = robo._travel_receipt
            if robo._segment_cache:
                payload["scene_evidence"] = robo._evidence_receipt()
                payload["overlapping_descriptions"] = overlapping_samples(payload["scene_evidence"])
            if worker.numeric_evidence:
                payload["numeric_evidence"] = list(worker.numeric_evidence.values())[-6:]
            if worker.grounded_report is not None:
                report = worker.grounded_report
                payload["grounded_report"] = {k: report[k] for k in ("unknowns", "unresolved_samples")}
                (run_dir / "numeric_evidence.json").write_text(json.dumps(list(worker.numeric_evidence.values()), indent=2) + "\n")
                if report["numeric_evidence"]:
                    payload["numeric_evidence"] = report["numeric_evidence"]
                    selected = {x.get("source_sample_id", x["sample_id"]) for x in report["numeric_evidence"]}
                    raw_scene = robo._evidence_receipt(limit=None)
                    (run_dir / "scene_evidence.json").write_text(json.dumps(raw_scene, indent=2) + "\n")
                    payload["scene_evidence"] = [row for row in raw_scene if any(
                        row.get(tag, {}).get("sample_id") in selected for tag in ("current", "before"))]
                    payload["overlapping_descriptions"] = overlapping_samples(payload["scene_evidence"])
                else:
                    payload.pop("numeric_evidence", None)
            if fields.get("evidence_images") and payload.get("numeric_evidence"):
                numeric = payload["numeric_evidence"][:6]
                try:
                    (run_dir / "evidence-preview.png").write_bytes(worker.numeric_preview(numeric))
                except (ToolError, OSError, ValueError, KeyError, EpisodeFinished) as exc:
                    payload["evidence_preview_error"] = type(exc).__name__
                else:
                    payload["evidence_preview"] = {
                        "meaning": "E1, E2, ... follow numeric_evidence order: actual recorded RGB and selected pixels used in the calculations. Requested part labels remain unverified; this is not contact or holding proof."
                    }
            if fields.get("mode") in {"observe", "travel"}:
                numeric = payload.get("numeric_evidence", [])
                current_step = robo.state().step
                payload["numeric_coverage"] = {
                    "scene_step": current_step,
                    "samples_at_scene_step": sum(row["step"] == current_step for row in numeric),
                    "other_sample_steps": sorted({row["step"] for row in numeric if row["step"] != current_step}),
                }
            if fields.get("mode") == "lookup" or self._evidence.excerpts:
                payload["guide_excerpts"] = self._evidence.excerpts
            if fields.get("mode") == "lookup":
                if payload["status"] == "reported_success":
                    payload["status"] = "lookup_returned"
            if (batch_observation or payload.get("route_status") == "not_executed") and payload["status"] == "reported_success":
                payload["status"] = "observation_returned"
            if worker.useful_outputs and status in {"reported_stuck", "subgoal_timeout", "coder_error", "subgoal_cell_limit"}:
                payload["partial_outputs"] = worker.useful_outputs
            elif self.coder.scoped and worker.useful_outputs:
                payload["python_outputs"] = worker.useful_outputs
            if summary and fields.get("mode") != "lookup":
                payload["worker_notes" if batch_observation else "summary"] = summary
            elif fields.get("mode") != "lookup":
                last_output = "\n".join(
                    str(worker.last_result[key])
                    for key in ("stdout", "value") if worker.last_result.get(key)
                ).strip()
                if last_output:
                    payload["last_output"] = last_output[-1000:]
            error = worker.last_result.get("exception") or worker.last_result.get("error")
            if error:
                payload["last_error"] = str(error).splitlines()[-1][:200]
            return payload
        finally:
            record["python_cells"] = worker._cell_index
            self.robo._last_state = None
            self.robo._done = self.robo._done or robo._done
            self.robo._truncated = self.robo._truncated or robo._truncated
            (run_dir / "tool_turns.json").write_text(
                json.dumps(worker.turns, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
