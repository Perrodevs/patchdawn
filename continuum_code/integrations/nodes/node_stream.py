"""Bounded OpenAI-compatible responses. Tool calls are data, never executable."""

from http.client import IncompleteRead

from continuum_code.integrations.mcp.mcp_client import parse_json

MAX_BODY = 2_000_000
MAX_STREAM = 8_000_000
MAX_EVENTS = 65_536


def _require(condition):
    if not condition:
        raise ValueError("Invalid or incomplete node response.")


def _length(response, limit):
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    values = headers.get_all("Content-Length", [])
    if not values:
        return None
    _require(len(values) == 1 and not headers.get("Transfer-Encoding"))
    raw = values[0].strip()
    _require(raw.isascii() and raw.isdecimal() and len(raw) <= 12)
    length = int(raw)
    _require(0 < length <= limit)
    return length


def _lines(response, expected):
    # HTTPResponse.readline() uses peek(), which can hide a truncated
    # chunked response even when the last data event appears complete.
    pending = bytearray()
    total = 0
    while block := response.read1(16384):
        total += len(block)
        _require(total <= MAX_STREAM)
        *lines, tail = block.split(b"\n")
        for line in lines:
            pending.extend(line)
            _require(len(pending) <= MAX_BODY)
            yield bytes(pending).removesuffix(b"\r")
            pending.clear()
        pending.extend(tail)
        _require(len(pending) <= MAX_BODY)
    _require(not pending and (expected is None or total == expected))


def _frames(response, stream):
    expected = _length(response, MAX_STREAM if stream else MAX_BODY)
    if not stream:
        data = response.read(MAX_BODY + 1)
        _require(len(data) <= MAX_BODY and (expected is None or len(data) == expected))
        yield parse_json(data.decode("utf-8"))
        return

    # Consume the framed HTTP body, including the blank line after [DONE], so
    # a reused connection cannot feed trailing bytes to the next request.
    done = False
    parts = bytearray()
    for number, line in enumerate(_lines(response, expected)):
        _require(number < MAX_EVENTS * 4)
        if not line:
            if parts:
                if parts.strip() == b"[DONE]":
                    done = True
                else:
                    yield parse_json(parts.decode("utf-8"))
                parts.clear()
        elif line.startswith(b":"):
            continue
        elif line.startswith(b"data:"):
            _require(not done and len(parts) + len(line) <= MAX_BODY)
            parts.extend(line[5:].removeprefix(b" "))
            parts.append(10)
        else:
            _require(
                not done
                and (
                    line.startswith((b"id:", b"retry:"))
                    or line in (b"event: message", b"event:message")
                )
            )
    _require(done)


def _single(rows):
    _require(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict))
    index = rows[0].get("index", 0)
    _require(type(index) is int and index == 0)
    return rows[0]


def _decode(response, stream, tools):
    usage = None
    finish = None
    tool_id = None
    tool_name = []
    chunks = []
    size = 0
    for number, frame in enumerate(_frames(response, stream)):
        _require(number < MAX_EVENTS and "error" not in frame)
        if frame.get("usage") is not None:
            usage = frame["usage"]
            _require(isinstance(usage, dict))
            for key in (
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "input_tokens",
                "output_tokens",
            ):
                if key in usage:
                    _require(type(usage[key]) is int and 0 <= usage[key] < 10**10)
        choices = frame.get("choices")
        if stream and choices == [] and frame.get("usage") is not None:
            continue
        _require(finish is None)
        choice = _single(choices)
        finish = choice.get("finish_reason")
        message = choice.get("delta" if stream else "message")
        _require(
            isinstance(message, dict)
            and message.get("role", "assistant") == "assistant"
        )
        _require(not message.get("refusal") and message.get("function_call") is None)
        content = message.get("content")
        _require(content is None or isinstance(content, str))
        calls = message.get("tool_calls")
        if calls is not None and calls != []:
            _require(tools and not (content or "").strip())
            call = _single(calls)
            _require(call.get("type", "function") == "function")
            if call.get("id") is not None:
                key = call["id"]
                _require(
                    isinstance(key, str)
                    and 0 < len(key) <= 256
                    and tool_id in (None, key)
                )
                tool_id = key
            function = call.get("function")
            _require(isinstance(function, dict))
            name = function.get("name")
            if name is not None:
                _require(isinstance(name, str))
                tool_name.append(name)
            content = function.get("arguments", "")
            _require(isinstance(content, str))
        elif tools:
            _require(not (content or "").strip())
            continue
        if content:
            size += len(content.encode("utf-8"))
            _require(size <= MAX_BODY)
            chunks.append(content)

    content = "".join(chunks)
    _require(content.strip())
    if tools:
        _require(finish == "tool_calls" and "".join(tool_name) == "submit_result")
        # Validate the entire argument object before handing it to ask().
        parse_json(content)
    else:
        _require(finish == "stop")
    result = {
        "choices": [
            {
                "finish_reason": finish,
                "message": {"role": "assistant", "content": content},
            }
        ]
    }
    if usage is not None:
        result["usage"] = usage
    return result


def parse(response, stream, tools):
    """Return a complete message or reject the entire turn without exposing data."""
    try:
        return _decode(response, stream, tools)
    except (ValueError, TypeError, RecursionError, IncompleteRead):
        raise ValueError(
            "Invalid or incomplete node response. No action taken."
        ) from None
