import hashlib
from collections import OrderedDict
from pathlib import Path


class CachedRoleAssigner:
    def __init__(self, perception, expected_source_sha256, max_entries=16):
        path = Path(perception.__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected_source_sha256:
            raise ValueError("only_exact_audited_perception_source_supported")
        if type(max_entries) is not int or max_entries <= 0:
            raise ValueError("positive_cache_limit_required")
        self.module, self.original = perception, perception.assign_roles
        self.clip_model = perception.clip_model
        self.limit, self.cache = max_entries, OrderedDict()
        self.stats = dict(hits=0, misses=0, bypasses=0, evictions=0)
        self.active = False
        self.model = None

    def __call__(self, crops, role_names):
        import clip
        import torch

        if self.active:
            raise RuntimeError("role_cache_requires_serial_assignment")
        model, preprocess, device = self.clip_model()
        if self.model is not model:
            self.cache.clear()
            self.model = model
        if (
            getattr(model, "training", True)
            or torch.is_autocast_enabled("cuda")
            or torch.is_autocast_enabled("cpu")
            or not all(
                isinstance(key, str) and isinstance(value, str) for key, value in role_names.items()
            )
        ):
            self.stats["bypasses"] += 1
            return self.original(crops, role_names)
        try:
            signature = tuple(
                (
                    name,
                    id(value),
                    value._version,
                    str(value.dtype),
                    str(value.device),
                    tuple(value.shape),
                )
                for name, value in list(model.named_parameters()) + list(model.named_buffers())
            )
        except (RuntimeError, AttributeError):
            self.stats["bypasses"] += 1
            return self.original(crops, role_names)
        prompts = tuple(f"a photo of a {role_names[role]}" for role in sorted(role_names))
        key = (id(model), signature, str(device), id(clip.tokenize), prompts)
        owner = self

        class Proxy:
            def encode_image(self, images):
                return model.encode_image(images)

            def encode_text(self, tokens):
                if torch.is_grad_enabled():
                    owner.stats["bypasses"] += 1
                    return model.encode_text(tokens)
                token_key = (
                    tuple(tokens.shape),
                    str(tokens.dtype),
                    str(tokens.device),
                    tokens.detach().cpu().contiguous().numpy().tobytes(),
                )
                exact_key = (key, token_key)
                if exact_key in owner.cache:
                    owner.stats["hits"] += 1
                    owner.cache.move_to_end(exact_key)
                    return owner.cache[exact_key].clone()
                owner.stats["misses"] += 1
                features = model.encode_text(tokens)
                owner.cache[exact_key] = features.detach().clone()
                if len(owner.cache) > owner.limit:
                    owner.cache.popitem(last=False)
                    owner.stats["evictions"] += 1
                return features

        saved = self.module.clip_model
        self.module.clip_model = lambda: (Proxy(), preprocess, device)
        self.active = True
        try:
            return self.original(crops, role_names)
        finally:
            self.module.clip_model = saved
            self.active = False
