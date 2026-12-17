import copy
import hashlib
import json
import re
from collections import OrderedDict

from entity_plan import ENTITY_ALIASES, ENTITY_SYSTEM, agent_route, parse_entities

SEMANTIC_CONTRACT_SHA256 = hashlib.sha256(
    json.dumps(
        dict(
            system=ENTITY_SYSTEM,
            aliases=ENTITY_ALIASES,
            route_policy_version="package9.v1",
        ),
        sort_keys=True,
    ).encode()
).hexdigest()


class InstructionEntityCache:
    def __init__(self, model_sha256, capacity=64, contract_sha256=SEMANTIC_CONTRACT_SHA256):
        if (
            re.fullmatch(r"[0-9a-f]{64}", model_sha256) is None
            or capacity < 1
            or re.fullmatch(r"[0-9a-f]{64}", contract_sha256) is None
        ):
            raise ValueError("Model SHA256 and positive capacity required")
        self.model_sha256, self.capacity = model_sha256, capacity
        self.contract_sha256 = contract_sha256
        self.entries = OrderedDict()

    def key(self, instruction, supported):
        if not isinstance(instruction, str) or not instruction.strip():
            raise ValueError("Instruction text required")
        contract = dict(
            instruction=instruction,
            model_sha256=self.model_sha256,
            contract_sha256=self.contract_sha256,
            supported_categories=sorted(set(supported)),
            schema="rua.entity.shadow.v1",
        )
        return hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()

    def lookup(self, instruction, supported):
        key = self.key(instruction, supported)
        if key not in self.entries:
            return None
        self.entries.move_to_end(key)
        return copy.deepcopy(self.entries[key])

    def record(self, instruction, supported, raw, response_instruction, response_model_sha256):
        if instruction != response_instruction or response_model_sha256 != self.model_sha256:
            raise ValueError("Response is bound to another instruction or model")
        targets = parse_entities(raw)
        route = agent_route(instruction, targets, supported)
        if route is None:
            raise ValueError("No route policy for this response")
        key = self.key(instruction, supported)
        value = dict(
            instruction=instruction,
            targets=targets,
            proposed_route=route,
            model_sha256=self.model_sha256,
            contract_sha256=self.contract_sha256,
            cache_key=key,
            semantic_source="model_entities_plus_rule_agent",
            actionable=False,
            requires_current_visual_identity=True,
            completion_state="unknown",
            scope="Instruction-only shadow advice; no robot control authorization",
        )
        self.entries[key] = value
        self.entries.move_to_end(key)
        while len(self.entries) > self.capacity:
            self.entries.popitem(last=False)
        return copy.deepcopy(value)
