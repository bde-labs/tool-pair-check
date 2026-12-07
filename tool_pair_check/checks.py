from typing import Any, Dict, List, NamedTuple, Set

from . import rules
from .model import Event, blocks, events, show


class Finding(NamedTuple):
    severity: str
    check: str
    msg: int
    message: str


def severity_for(fmt: str) -> str:
    return "error" if fmt == "anthropic" else "warning"


def check_pairs(fmt: str, evs: List[Event]) -> List[Finding]:
    sev = severity_for(fmt)
    out: List[Finding] = []
    calls = [e for e in evs if e.kind == "call"]
    results = [e for e in evs if e.kind == "result"]
    for kind, group in (("call", calls), ("result", results)):
        seen: Set[str] = set()
        for e in group:
            if e.ident in seen:
                out.append(Finding(sev, "duplicate-id", e.msg, "tool %s id %s is used more than once" % (kind, show(e.ident))))
            seen.add(e.ident)
    for c in calls:
        if not any(r.ident == c.ident and (r.msg, r.pos) > (c.msg, c.pos) for r in results):
            out.append(Finding(sev, "unanswered-call", c.msg, "tool call %s has no result later in the file" % show(c.ident)))
    for r in results:
        if not any(c.ident == r.ident and (c.msg, c.pos) < (r.msg, r.pos) for c in calls):
            out.append(Finding(sev, "orphan-result", r.msg, "tool result %s matches no earlier tool call" % show(r.ident)))
    return out


def check_placement(messages: List[Dict[str, Any]], evs: List[Event]) -> List[Finding]:
    out: List[Finding] = []
    for r in evs:
        later = [c for c in evs if c.kind == "call" and c.ident == r.ident and (c.msg, c.pos) > (r.msg, r.pos)]
        earlier = [c for c in evs if c.kind == "call" and c.ident == r.ident and (c.msg, c.pos) < (r.msg, r.pos)]
        if r.kind == "result" and later and not earlier:
            out.append(Finding("error", "result-placement", r.msg, "tool result %s comes before its call in message %d" % (show(r.ident), later[0].msg)))
    for i, msg in enumerate(messages):
        ids = [e.ident for e in evs if e.kind == "call" and e.msg == i]
        if msg.get("role") != "assistant" or not ids:
            continue
        if i + 1 >= len(messages):
            out.append(Finding("error", "result-placement", i, "message %d has tool_use blocks but no message follows" % i))
            continue
        nxt = messages[i + 1]
        if nxt.get("role") != "user":
            out.append(Finding("error", "result-placement", i + 1, "an intervening message: message %d has role %s, but the results must be in the next message, from the user" % (i + 1, show(str(nxt.get("role"))))))
            continue
        have = [e for e in evs if e.kind == "result" and e.msg == i + 1]
        for ident in ids:
            if not any(h.ident == ident for h in have):
                where = [e.msg for e in evs if e.kind == "result" and e.ident == ident and e.msg > i + 1]
                extra = " (its result is in message %d)" % where[0] if where else ""
                out.append(Finding("error", "result-placement", i + 1, "message %d has no tool_result for tool_use %s%s" % (i + 1, show(ident), extra)))
        if have:
            last = max(h.pos for h in have)
            texts = [j for j, b in enumerate(blocks(nxt)) if b.get("type") == "text" and j < last]
            if texts:
                out.append(Finding("error", "result-placement", i + 1, "text block %d comes before tool_result block %d; every tool_result must come first" % (texts[0], last)))
    return out


def run_checks(fmt: str, messages: List[Dict[str, Any]]) -> List[Finding]:
    evs = events(fmt, messages)
    found = check_pairs(fmt, evs)
    if fmt == "anthropic":
        found += check_placement(messages, evs)
    order = {c: n for n, c in enumerate(rules.CHECK_IDS)}
    return sorted(found, key=lambda f: (f.msg, order[f.check]))


def render(fmt: str, found: List[Finding]) -> str:
    lines = ["format: " + fmt]
    lines += ["%s %s message %d: %s" % (f.severity, f.check, f.msg, f.message) for f in found]
    errors = len([f for f in found if f.severity == "error"])
    counts = ", ".join("%s %d" % (c, len([f for f in found if f.check == c])) for c in rules.CHECK_IDS)
    lines.append("findings: %d errors, %d warnings (%s)" % (errors, len(found) - errors, counts))
    return chr(10).join(lines) + chr(10)
