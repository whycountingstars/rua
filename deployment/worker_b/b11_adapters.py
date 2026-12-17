import math

import torch
from torch import nn
from torch.nn import functional as F


class LowRankLinear(nn.Module):
    def __init__(self, base, rank=8, alpha=16):
        super().__init__()
        self.base = base
        self.rank, self.alpha = rank, alpha
        self.enabled = True
        self.lora_A = nn.Parameter(
            torch.empty(rank, base.in_features, device=base.weight.device, dtype=torch.float32)
        )
        self.lora_B = nn.Parameter(
            torch.zeros(base.out_features, rank, device=base.weight.device, dtype=torch.float32)
        )
        nn.init.kaiming_uniform_(self.lora_A, a=math.sqrt(5))
        for parameter in base.parameters():
            parameter.requires_grad_(False)

    @property
    def weight(self):
        return self.base.weight

    @property
    def bias(self):
        return self.base.bias

    def forward(self, values):
        result = self.base(values)
        if not self.enabled:
            return result
        update = F.linear(F.linear(values.to(self.lora_A.dtype), self.lora_A), self.lora_B)
        return result + (update * (self.alpha / self.rank)).to(result.dtype)


def attach(model, rank=8, alpha=16, last_layers=8):
    import re

    for parameter in model.parameters():
        parameter.requires_grad_(False)
    layers = [
        int(match.group(1))
        for name, _ in model.named_modules()
        if (match := re.search(r"language_model\.layers\.(\d+)", name))
    ]
    if not layers:
        raise ValueError("Expected Qwen language_model.layers")
    first = max(layers) + 1 - last_layers
    leaves = {
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "in_proj_qkv",
        "in_proj_z",
        "out_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    }
    targets = []
    for name, module in list(model.named_modules()):
        match = re.search(r"language_model\.layers\.(\d+)", name)
        if isinstance(module, nn.Linear) and match and int(match.group(1)) >= first:
            if name.rsplit(".", 1)[-1] in leaves:
                parent, _, attribute = name.rpartition(".")
                setattr(model.get_submodule(parent), attribute, LowRankLinear(module, rank, alpha))
                targets.append(name)
    if not targets:
        raise ValueError("No supported LoRA targets")
    return targets


def enable(model, value):
    for module in model.modules():
        if isinstance(module, LowRankLinear):
            module.enabled = value


def adapter_state(model):
    return {
        name + "." + key: getattr(module, key).detach().cpu().clone()
        for name, module in model.named_modules()
        if isinstance(module, LowRankLinear)
        for key in ("lora_A", "lora_B")
    }


def restore(model, state):
    expected = {
        name + "." + key: getattr(module, key)
        for name, module in model.named_modules()
        if isinstance(module, LowRankLinear)
        for key in ("lora_A", "lora_B")
    }
    if set(expected) != set(state):
        raise ValueError("Adapter keys differ from attached architecture")
    for name, tensor in state.items():
        parent, _, key = name.rpartition(".")
        parameter = getattr(model.get_submodule(parent), key)
        if tensor.shape != parameter.shape:
            raise ValueError("Adapter shape mismatch")
        with torch.no_grad():
            parameter.copy_(tensor.to(parameter.device, parameter.dtype))
