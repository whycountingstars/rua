import hashlib
import json
from pathlib import Path


class NoNewEvidence(RuntimeError):
    pass


def fingerprint(request, epoch):
    encoded = json.dumps(
        request, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return epoch, hashlib.sha256(encoded).hexdigest()


class EvidenceVersionGate:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory is not None else None
        self.epoch = 0
        self.unresolved_key = None
        self.events = []
        self.paid_attempts = 0
        self.blocked = 0

    def event(self, kind, **values):
        row = dict(kind=kind, epoch=self.epoch, **values)
        self.events.append(row)
        if self.directory is not None:
            self.directory.mkdir(parents=True, exist_ok=True)
            with (self.directory / "gate.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")

    def action_attempted(self, method):
        self.epoch += 1
        self.unresolved_key = None
        self.event("physical_action_attempt", method=method)

    def wrap(self, perception):
        return GatedPerception(perception, self)


class GatedClient:
    def __init__(self, client, gate):
        self.client = client
        self.gate = gate
        self.chat = self
        self.completions = self
        self.key = None
        self.valid_facts = None
        self.expected_atoms = 0

    def with_options(self, **options):
        if options != {"max_retries": 0}:
            raise ValueError("evidence_gate_requires_original_zero_retries")
        return self

    def create(self, **request):
        self.key = fingerprint(request, self.gate.epoch)
        self.valid_facts = None
        if self.key == self.gate.unresolved_key:
            self.gate.blocked += 1
            self.gate.event(
                "blocked_identical_unresolved_request",
                request_sha256=self.key[1],
                acceptance="unknown",
                created_new_evidence=False,
            )
            raise NoNewEvidence("NO_NEW_EVIDENCE_UNRESOLVED")
        self.gate.paid_attempts += 1
        self.gate.event("model_attempt", request_sha256=self.key[1])
        response = self.client.with_options(max_retries=0).chat.completions.create(**request)
        choice = response.choices[0]
        if choice.finish_reason == "stop":
            try:
                payload = json.loads(choice.message.content or "")
            except (TypeError, ValueError):
                payload = None
            values = payload.get("facts") if isinstance(payload, dict) else None
            if (
                isinstance(values, list)
                and len(values) == self.expected_atoms
                and all(value is None or type(value) is bool for value in values)
            ):
                self.valid_facts = values
        return response


class GatedPerception:
    def __init__(self, delegate, gate):
        self.delegate = delegate
        self.gate = gate
        self.client = GatedClient(delegate.client, gate)
        delegate.client = self.client

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def assess(self, observation, atoms):
        self.client.key = None
        self.client.valid_facts = None
        self.client.expected_atoms = len(atoms)
        values = self.delegate.assess(observation, atoms)
        facts = self.client.valid_facts
        self.gate.unresolved_key = (
            self.client.key if facts is not None and any(value is None for value in facts) else None
        )
        self.gate.event(
            "assessment_returned",
            atoms=len(atoms),
            unresolved_visual_reply=self.gate.unresolved_key is not None,
        )
        return values


class VersionedAPI:
    OBSERVERS = frozenset({"observe", "task_spec", "ee_pose", "gripper_state"})
    ACTIONS = frozenset({"move_pose", "gripper", "wait"})

    def __init__(self, api, gate):
        self.api = api
        self.gate = gate

    def __getattr__(self, name):
        if name in self.OBSERVERS:
            return getattr(self.api, name)
        if name not in self.ACTIONS:
            raise AttributeError("unsupported_public_api:" + name)

        def action(*args, **kwargs):
            self.gate.action_attempted(name)
            return getattr(self.api, name)(*args, **kwargs)

        return action


def candidate_runner(original):
    def run(api, skills, source, perception, planner_factory, validator_factory, frames, out):
        gate = EvidenceVersionGate(Path(out) / "evidence_version_gate")
        gated = gate.wrap(perception)
        try:
            return original(
                VersionedAPI(api, gate),
                skills,
                source,
                gated,
                planner_factory,
                validator_factory,
                frames,
                out,
            )
        except NoNewEvidence:
            gate.directory.mkdir(parents=True, exist_ok=True)
            payload = dict(
                status="failed",
                failure_code="NO_NEW_EVIDENCE_UNRESOLVED",
                completion_acceptance="unknown",
                candidate="LV_evidence_version_v1",
                model_attempts=gate.paid_attempts,
                suppressed_requests=gate.blocked,
                no_new_evidence_is_not_task_success=True,
                unobserved_controller_completion_not_inferred=True,
            )
            (Path(out) / "evidence_version_gate/termination.json").write_text(
                json.dumps(payload, indent=2), encoding="utf-8"
            )
            return payload

    return run
