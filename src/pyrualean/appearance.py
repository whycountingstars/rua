"""Blind, fallible descriptions of selected RGB pixels; no robot actions or targets."""
from __future__ import annotations

import base64
import io
import json
import time
from pathlib import Path
from typing import Any

PROMPT = (
    "Describe ONLY what these selected pixels actually show. No desired target is provided. "
    "Name visible objects/categories and read clearly legible text; report uncertainty instead of guessing. "
    "If selection mixes background or several objects, say that explicitly. "
    'Reply JSON: {"visible_content":"...","readable_text":[...],"uncertainty":"..."}. '
    "No world coordinates, orientation/holding/contact claims, code or actions."
)


def describe_sample(robo: Any, camera: str, frame: dict[str, Any], *, base_url: str,
                    model: str, deadline: float, out_dir: Path) -> dict[str, Any]:
    """The model receives pixel crops only, never the expected object/query/subgoal."""
    import httpx
    import numpy as np
    from PIL import Image

    result = {"meaning": "Blind selected-pixel description from the small model; fallible, not identity or contact proof."}
    started = time.perf_counter()
    audit: dict[str, Any] = {"camera": camera, "step": frame["step"], "sample_id": frame["sample_id"],
                             "model": model, "enable_thinking": False, "max_tokens": 384}
    try:
        if deadline - started <= 1:
            raise TimeoutError("No worker time remains for appearance evidence")
        image = Image.open(io.BytesIO(robo.artifact(robo._image_name(camera, "high"), step=frame["step"]))).convert("RGB")
        with np.load(io.BytesIO(robo.artifact(frame["mask_artifact"], step=frame["step"])), allow_pickle=False) as data:
            mask = data["array"]
        if mask.dtype != np.bool_ or mask.shape != (image.height, image.width):
            raise ValueError("Mask must align with this RGB frame")
        x0, y0, x1, y1 = frame["box"]
        bounds = (max(0, int(x0)), max(0, int(y0)), min(image.width, int(x1)+1), min(image.height, int(y1)+1))
        selected = np.asarray(image).copy(); selected[~mask] = [150, 150, 150]
        content = []
        out_dir.mkdir(parents=True, exist_ok=True)
        for label, source in (("Original RGB crop", image), ("Selected pixels only; other pixels are neutral grey", Image.fromarray(selected))):
            crop = source.crop(bounds); crop.thumbnail((640, 640))
            if max(crop.size) < 320:
                scale = 320 / max(crop.size); crop = crop.resize((max(1, int(crop.width*scale)), max(1, int(crop.height*scale))))
            png = io.BytesIO(); crop.save(png, format="PNG")
            if label.startswith("Selected"):
                (out_dir / (frame["sample_id"] + ".png")).write_bytes(png.getvalue())
            content.extend([{"type": "text", "text": label}, {"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()}}])
        content.append({"type": "text", "text": PROMPT})
        body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 384,
                "temperature": 1.0, "top_p": .95, "top_k": 20, "chat_template_kwargs": {"enable_thinking": False}}
        with httpx.Client(trust_env=False) as client:
            response = client.post(base_url.rstrip("/")+"/chat/completions", json=body,
                                   timeout=min(20.0, max(.1, deadline-time.perf_counter())))
        response.raise_for_status(); raw = response.json(); text = raw["choices"][0]["message"]["content"]
        value = json.loads(text[text.index("{"):text.rindex("}")+1])
        if not isinstance(value.get("visible_content"), str) or not isinstance(value.get("uncertainty", ""), str):
            raise ValueError("Appearance response lacks a factual description")
        words = value.get("readable_text", [])
        if not isinstance(words, list) or any(not isinstance(x, str) for x in words):
            raise ValueError("readable_text must be a list of strings")
        result.update(status="described", visible_content=value["visible_content"][:240],
                      readable_text=[x[:64] for x in words[:3]], uncertainty=value.get("uncertainty", "")[:160])
        audit.update(usage=raw.get("usage", {}), response_text=text[:2000])
    except Exception as exc:
        result.update(status="unknown", uncertainty=f"{type(exc).__name__}: {str(exc)[:120]}")
    audit.update(elapsed_s=round(time.perf_counter()-started, 3), result=result)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / (frame["sample_id"] + ".json")).write_text(json.dumps(audit, indent=2)+"\n")
    return result
