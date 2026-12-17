import argparse
import base64
import copy
import hashlib
import io
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

MODEL = "Haodong082399/Fast-RUA-4B-SFT"
SHA = "9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2"


def native_tool_calls(text, tools):
    schemas = {tool["function"]["name"]: tool["function"]["parameters"] for tool in tools}
    blocks = list(re.finditer(r"<tool_call>(.*?)</tool_call>", text, re.S))
    if not blocks:
        return [], "no_complete_tool_envelope"
    reserved = re.compile(r"</?(?:tool_call\b|function[=>]|parameter[=>])")
    if reserved.search(text[: blocks[0].start()]):
        return [], "stray_tool_tag_before_envelope"
    if text[blocks[-1].end() :].strip():
        return [], "suffix_after_tool_envelope"
    calls = []
    for index, block in enumerate(blocks):
        if index and text[blocks[index - 1].end() : block.start()].strip():
            return [], "unexpected_content_between_tool_envelopes"
        function = re.fullmatch(
            r"\s*<function=([^<>\s]+)>\s*(.*?)\s*</function>\s*", block[1], re.S
        )
        if function is None or function[1] not in schemas:
            return [], "unknown_or_malformed_function"
        name, body = function.groups()
        parameters = list(re.finditer(r"<parameter=([^<>\s]+)>(.*?)</parameter>", body, re.S))
        if re.sub(r"<parameter=([^<>\s]+)>(.*?)</parameter>", "", body, flags=re.S).strip():
            return [], "unparsed_parameter_content"
        values = {}
        for parameter in parameters:
            key, value = parameter.groups()
            if reserved.search(value):
                return [], "ambiguous_reserved_tool_tag_in_parameter"
            if value.startswith("\n"):
                value = value[1:]
            if value.endswith("\n"):
                value = value[:-1]
            if key in values or key not in schemas[name].get("properties", {}):
                return [], "duplicate_or_unknown_parameter"
            kind = schemas[name]["properties"][key].get("type")
            if kind != "string":
                try:
                    value = json.loads(value)
                except ValueError:
                    return [], "invalid_JSON_parameter"
            values[key] = value
        calls.append(
            dict(
                id=f"call_{index}",
                type="function",
                function=dict(name=name, arguments=json.dumps(values, ensure_ascii=False)),
            )
        )
    return calls, "native_XML_parsed_without_repair"


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=19321)
    parser.add_argument("--max-input-tokens", type=int, default=24000)
    parser.add_argument("--max-requests", type=int, default=160)
    parser.add_argument("--deadline-seconds", type=int, default=8 * 3600)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    weight = args.checkpoint / "model.safetensors"
    digest = hashlib.sha256()
    with weight.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            digest.update(block)
    if weight.stat().st_size != 10350019328 or digest.hexdigest() != SHA:
        raise ValueError("exact_official_Fast4B_weight_required")
    verified_seconds = time.perf_counter() - started
    os.environ["CUDA_VISIBLE_DEVICES"] = args.device_uuid
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

    processor = AutoProcessor.from_pretrained(args.checkpoint, local_files_only=True)
    load_started = time.perf_counter()
    model, loading = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.checkpoint,
        local_files_only=True,
        torch_dtype=torch.bfloat16,
        device_map={"": 0},
        attn_implementation="sdpa",
        output_loading_info=True,
    )
    model.eval()
    if any(
        loading.get(key)
        for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
    ):
        raise ValueError("nonexact_model_load:" + str(loading))
    identity = dict(
        model=MODEL,
        revision="80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101",
        weight_sha256=SHA,
        device_uuid=args.device_uuid,
        torch=torch.__version__,
        transformers=transformers.__version__,
        loading_info=loading,
        weight_verification_seconds=verified_seconds,
        load_seconds=time.perf_counter() - load_started,
        startup_seconds=time.perf_counter() - started,
        attention="sdpa",
        decoding="greedy_no_thinking",
        maximum_output_tokens=8192,
        generation_use_cache=model.generation_config.use_cache,
        model_use_cache=getattr(model.config, "use_cache", None),
        text_use_cache=getattr(model.config.text_config, "use_cache", None),
        processor_class=type(processor).__name__,
        image_processor_class=type(processor.image_processor).__name__,
        paper_DFlash_latency_reproduced=False,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    (args.out / "identity.json").write_text(json.dumps(identity, indent=2), encoding="utf-8")
    count = 0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self.reply(200, dict(ready=True, **identity))
            elif self.path == "/v1/models":
                self.reply(200, dict(object="list", data=[dict(id=MODEL, object="model")]))
            else:
                self.reply(404, dict(error="unknown_route"))

        def do_POST(self):
            nonlocal count
            if self.path != "/v1/chat/completions":
                self.reply(404, dict(error="unknown_route"))
                return
            count += 1
            request_started = time.perf_counter()
            prefix = args.out / f"request_{count:04d}"
            receipt = dict(index=count, completed=False)
            try:
                if count > args.max_requests:
                    raise ValueError("service_request_budget_exhausted")
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if request.get("model") != MODEL or request.get("stream", False):
                    raise ValueError("exact_model_and_nonstreaming_required")
                if request.get("temperature", 0) != 0:
                    raise ValueError("frozen_greedy_decoding_required")
                prefix.with_suffix(".request.json").write_text(
                    json.dumps(request, ensure_ascii=False), encoding="utf-8"
                )
                messages = copy.deepcopy(request["messages"])
                for message in messages:
                    if message.get("tool_calls"):
                        for call in message["tool_calls"]:
                            arguments = call["function"]["arguments"]
                            if isinstance(arguments, str):
                                call["function"]["arguments"] = json.loads(arguments)
                    if isinstance(message.get("content"), list):
                        for content in message["content"]:
                            if content.get("type") == "image_url":
                                url = content["image_url"]["url"]
                                if not url.startswith("data:image/") or ";base64," not in url:
                                    raise ValueError("embedded_image_required_no_external_fetch")
                                data = base64.b64decode(url.split(",", 1)[1], validate=True)
                                image = Image.open(io.BytesIO(data)).convert("RGB")
                                content.clear()
                                content.update(type="image", image=image)
                inputs = processor.apply_chat_template(
                    messages,
                    tools=request.get("tools", []),
                    enable_thinking=False,
                    add_generation_prompt=True,
                    tokenize=True,
                    return_dict=True,
                    return_tensors="pt",
                ).to(model.device)
                tokens = inputs["input_ids"].shape[-1]
                if tokens > args.max_input_tokens:
                    raise ValueError("input_token_guard_exceeded:" + str(tokens))
                maximum = int(request.get("max_tokens", 1024))
                if not 1 <= maximum <= 8192:
                    raise ValueError("output_token_budget_outside_1_8192")
                torch.cuda.synchronize()
                generation_started = time.perf_counter()
                with torch.inference_mode():
                    output = model.generate(**inputs, max_new_tokens=maximum, do_sample=False)
                torch.cuda.synchronize()
                ids = output[0, tokens:].tolist()
                raw = processor.tokenizer.decode(ids, skip_special_tokens=True)
                prefix.with_suffix(".raw.txt").write_text(raw, encoding="utf-8")
                prefix.with_suffix(".token_ids.json").write_text(json.dumps(ids), encoding="utf-8")
                calls, parsed = native_tool_calls(raw, request.get("tools", []))
                eos = model.generation_config.eos_token_id
                eos = eos if isinstance(eos, list) else [eos]
                truncated = len(ids) >= maximum and (not ids or ids[-1] not in eos)
                finish = "length" if truncated else ("tool_calls" if calls else "stop")
                message = dict(role="assistant", content=raw if not calls else None)
                if calls:
                    message["tool_calls"] = calls
                response = dict(
                    id=f"fast4b-{count}",
                    object="chat.completion",
                    created=int(time.time()),
                    model=MODEL,
                    choices=[dict(index=0, message=message, finish_reason=finish)],
                    usage=dict(
                        prompt_tokens=tokens,
                        completion_tokens=len(ids),
                        total_tokens=tokens + len(ids),
                    ),
                )
                receipt.update(
                    completed=True,
                    requested_maximum_output_tokens=maximum,
                    input_tokens=tokens,
                    output_tokens=len(ids),
                    generation_seconds=time.perf_counter() - generation_started,
                    parser_status=parsed,
                    truncated=truncated,
                    peak_memory_allocated=torch.cuda.max_memory_allocated(),
                )
                prefix.with_suffix(".response.json").write_text(
                    json.dumps(response, ensure_ascii=False), encoding="utf-8"
                )
                self.reply(200, response)
            except Exception as error:
                receipt.update(error_type=type(error).__name__, error=str(error))
                self.reply(500, dict(error=dict(message=str(error), type=type(error).__name__)))
            finally:
                receipt["request_seconds"] = time.perf_counter() - request_started
                prefix.with_suffix(".receipt.json").write_text(
                    json.dumps(receipt, indent=2), encoding="utf-8"
                )

    server = HTTPServer(("127.0.0.1", args.port), Handler)
    server.timeout = 1
    print("EXACT_FAST4B_SERVICE_READY " + json.dumps(identity), flush=True)
    try:
        while time.perf_counter() - started < args.deadline_seconds:
            if (args.out / "stop").exists() or count >= args.max_requests:
                break
            server.handle_request()
    finally:
        server.server_close()
        (args.out / "finished.json").write_text(
            json.dumps(dict(requests=count, total_seconds=time.perf_counter() - started)),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
