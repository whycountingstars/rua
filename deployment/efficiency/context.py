import copy
import json


def bounded_history(body, recent_turns=2):
    if recent_turns < 1:
        raise ValueError("At least one complete recent tool turn must be preserved")
    result = copy.deepcopy(body)
    messages = result["messages"]
    if len(messages) < 4:
        return result
    image_messages = [
        i
        for i, row in enumerate(messages)
        if row.get("role") == "user"
        and isinstance(row.get("content"), list)
        and any(p.get("type") == "image_url" for p in row["content"])
    ]
    latest_image = image_messages[-1] if image_messages else None
    assistants = [i for i, r in enumerate(messages) if r.get("role") == "assistant"]
    if len(assistants) < recent_turns:
        return result
    cut = assistants[-recent_turns]
    code_history = []
    for row in messages[1:cut]:
        for call in row.get("tool_calls", []):
            fn = call.get("function", {})
            if fn.get("name") == "python":
                try:
                    code_history.append(json.loads(fn["arguments"])["code"])
                except (ValueError, KeyError, TypeError):
                    pass
        if row.get("role") == "tool":
            raw = row.get("content", "")
            try:
                payload = json.loads(raw)
            except (ValueError, TypeError):
                payload = {"unparsed_tool_result": raw}
            essential = {
                k: v
                for k, v in payload.items()
                if k not in {"primitive_calls", "images", "stderr", "elapsed_s"}
            }
            code_history.append("Recorded outcome: " + json.dumps(essential, separators=(",", ":")))
    first = messages[0]
    if latest_image != 0 and isinstance(first.get("content"), list):
        first["content"] = [p for p in first["content"] if p.get("type") != "image_url"]
    retained = [first]
    if code_history:
        retained.append(
            dict(
                role="user",
                content="Earlier Python cells already executed in order. "
                "Their variables persist if execution succeeded. Read recorded errors. "
                "Do not execute them again. "
                "Old images/measurements describe old frames.\n" + "\n\n".join(code_history),
            )
        )
    if latest_image is not None and 0 < latest_image < cut:
        retained.append(messages[latest_image])
    retained.extend(messages[cut:])
    for message in retained[1:]:
        if message.get("role") == "user" and isinstance(message.get("content"), list):
            if latest_image is None or message is not messages[latest_image]:
                message["content"] = [p for p in message["content"] if p.get("type") != "image_url"]
    result["messages"] = retained
    return result
