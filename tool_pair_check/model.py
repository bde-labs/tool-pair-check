import json
from typing import Any, Dict, List, NamedTuple, Optional, Set, Tuple

from . import rules


class Problem(Exception):
    pass


class Event(NamedTuple):
    kind: str
    ident: str
    msg: int
    pos: int


def show(text: str, limit: int = 40) -> str:
    out = "".join(c if " " <= c <= "~" else "?" for c in text)
    if out == "":
        return "(empty)"
    return out if len(out) <= limit else out[:limit] + "..."


def load_messages(blob: bytes) -> List[Dict[str, Any]]:
    if len(blob) > rules.MAX_BYTES:
        raise Problem("input is too large (limit is %d bytes)" % rules.MAX_BYTES)
    try:
        doc = json.loads(blob.decode("utf-8"))
    except (ValueError, RecursionError):
        raise Problem("not JSON")
    items = doc
    if isinstance(doc, dict):
        items = doc.get("messages") if "messages" in doc else doc.get("input")
    if not isinstance(items, list):
        raise Problem("expected a list of messages, or an object with a messages list or an input list")
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise Problem("message %d is not an object" % i)
    return items


def tool_like(node: Any) -> bool:
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if any(k in cur for k in rules.TOOL_KEYS):
                return True
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return False


def blocks(msg: Dict[str, Any]) -> List[Dict[str, Any]]:
    content = msg.get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def detect(messages: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[str]]:
    """Return (format, None), (None, None) when there is nothing tool-like, or (None, reason)."""
    seen: Set[str] = set()
    for msg in messages:
        if any(b.get("type") in rules.ANTHROPIC_TYPES for b in blocks(msg)):
            seen.add("anthropic")
        if (msg.get("role") == "assistant" and "tool_calls" in msg) or msg.get("role") == "tool":
            seen.add("openai-chat")
        if msg.get("type") in rules.RESPONSES_TYPES:
            seen.add("openai-responses")
    if len(seen) > 1:
        return None, "the file matches more than one format (%s); pick one with --format" % ", ".join(sorted(seen))
    if seen:
        return sorted(seen)[0], None
    if tool_like(messages):
        return None, "tool-like keys were found but no known format matches; pick one with --format"
    return None, None


def ident_of(value: Any, index: int) -> str:
    if not isinstance(value, str) or value == "":
        raise Problem("message %d: a tool call or result has no text id" % index)
    return value


def events(fmt: str, messages: List[Dict[str, Any]]) -> List[Event]:
    out: List[Event] = []
    for i, msg in enumerate(messages):
        if fmt == "anthropic":
            for j, block in enumerate(blocks(msg)):
                if block.get("type") == "tool_use":
                    out.append(Event("call", ident_of(block.get("id"), i), i, j))
                elif block.get("type") == "tool_result":
                    out.append(Event("result", ident_of(block.get("tool_use_id"), i), i, j))
        elif fmt == "openai-chat":
            if msg.get("role") == "assistant" and "tool_calls" in msg:
                calls = msg["tool_calls"]
                if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
                    raise Problem("message %d: tool_calls must be a list of objects" % i)
                for j, call in enumerate(calls):
                    out.append(Event("call", ident_of(call.get("id"), i), i, j))
            elif msg.get("role") == "tool":
                out.append(Event("result", ident_of(msg.get("tool_call_id"), i), i, 0))
        elif msg.get("type") == "function_call":
            out.append(Event("call", ident_of(msg.get("call_id"), i), i, 0))
        elif msg.get("type") == "function_call_output":
            out.append(Event("result", ident_of(msg.get("call_id"), i), i, 0))
    return out
