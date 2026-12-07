import contextlib
import io
import json
import os
import sys
import unittest
from typing import Any, Dict, List, Optional, Union

from tool_pair_check import rules
from tool_pair_check.checks import render, run_checks
from tool_pair_check.cli import main
from tool_pair_check.model import Problem, detect, load_messages

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def use(ident: str) -> Dict[str, Any]:
    return {"type": "tool_use", "id": ident, "name": "get_weather", "input": {"city": "Paris"}}


def res(ident: str, **kw: Any) -> Dict[str, Any]:
    block: Dict[str, Any] = {"type": "tool_result", "tool_use_id": ident, "content": "sunny"}
    block.update(kw)
    return block


def text(words: str) -> Dict[str, Any]:
    return {"type": "text", "text": words}


def asst(*blocks: Dict[str, Any]) -> Dict[str, Any]:
    return {"role": "assistant", "content": list(blocks)}


def user(*blocks: Dict[str, Any]) -> Dict[str, Any]:
    return {"role": "user", "content": list(blocks)}


def anthropic_clean() -> List[Dict[str, Any]]:
    return [{"role": "user", "content": "Weather in three cities?"}, asst(text("Checking."), use("toolu_01"), use("toolu_02"), use("toolu_03")), user(res("toolu_01"), res("toolu_02"), res("toolu_03")), asst(text("Sunny, sunny, sunny."))]


def chat_call(ident: str) -> Dict[str, Any]:
    return {"id": ident, "type": "function", "function": {"name": "get_weather", "arguments": "{}"}}


def chat_clean() -> List[Dict[str, Any]]:
    return [{"role": "user", "content": "Weather?"}, {"role": "assistant", "content": None, "tool_calls": [chat_call("call_1"), chat_call("call_2")]}, {"role": "tool", "tool_call_id": "call_1", "content": "sunny"}, {"role": "tool", "tool_call_id": "call_2", "content": "rain"}, {"role": "assistant", "content": "Done."}]


def resp_clean() -> List[Dict[str, Any]]:
    return [{"role": "user", "content": "Weather?"}, {"type": "function_call", "call_id": "call_1", "name": "get_weather", "arguments": "{}"}, {"type": "function_call_output", "call_id": "call_1", "output": "sunny"}]


def found(fmt: str, msgs: List[Dict[str, Any]]) -> List[str]:
    return ["%s %s %d" % (f.severity, f.check, f.msg) for f in run_checks(fmt, msgs)]


def run(argv: List[str], stdin: Optional[Union[str, bytes]] = None) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    saved = sys.stdin
    if stdin is not None:
        raw = stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")
        sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    finally:
        sys.stdin = saved
    return [code, out.getvalue(), err.getvalue()]


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


class ToolPairTests(unittest.TestCase):
    def test_clean_anthropic_with_three_parallel_calls(self) -> None:
        code, out, err = run([sample("anthropic_clean.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "format: anthropic" + chr(10) + "findings: 0 errors, 0 warnings (unanswered-call 0, orphan-result 0, result-placement 0, duplicate-id 0)" + chr(10))

    def test_missing_result_reports_unanswered_call_and_placement(self) -> None:
        code, out, err = run([sample("anthropic_missing_result.json")])
        self.assertEqual(code, 1)
        self.assertIn("error unanswered-call message 1: tool call toolu_03 has no result later in the file", out)
        self.assertIn("error result-placement message 2: message 2 has no tool_result for tool_use toolu_03", out)
        self.assertIn("findings: 2 errors, 0 warnings (unanswered-call 1, orphan-result 0, result-placement 1, duplicate-id 0)", out)

    def test_text_before_first_result(self) -> None:
        code, out, err = run([sample("anthropic_text_first.json")])
        self.assertEqual(code, 1)
        self.assertIn("error result-placement message 2: text block 0 comes before tool_result block 3; every tool_result must come first", out)

    def test_extra_message_between_call_and_result(self) -> None:
        code, out, err = run([sample("anthropic_intervening.json")])
        self.assertEqual(code, 1)
        self.assertIn("result-placement message 2: an intervening message: message 2 has role assistant", out)

    def test_user_text_between_call_and_result(self) -> None:
        msgs = [asst(use("a")), user(text("wait")), user(res("a"))]
        self.assertEqual(found("anthropic", msgs), ["error result-placement 1"])
        self.assertIn("(its result is in message 2)", run_checks("anthropic", msgs)[0].message)

    def test_skipped_call_answered_with_error_passes(self) -> None:
        code, out, err = run([sample("anthropic_skipped_error.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(found("anthropic", [asst(use("a")), user(res("a", is_error=True, content="skipped"))]), [])

    def test_anthropic_duplicate_id_is_an_error(self) -> None:
        code, out, err = run([sample("anthropic_duplicate.json")])
        self.assertEqual(code, 1)
        self.assertIn("error duplicate-id message 3: tool call id toolu_01 is used more than once", out)

    def test_anthropic_duplicate_result(self) -> None:
        msgs = [asst(use("a")), user(res("a"), res("a"))]
        self.assertEqual(found("anthropic", msgs), ["error duplicate-id 1"])

    def test_anthropic_orphan_result(self) -> None:
        msgs = [user(res("zz")), asst(text("hi"))]
        self.assertEqual(found("anthropic", msgs), ["error orphan-result 0"])

    def test_anthropic_result_before_its_call(self) -> None:
        msgs = [user(res("a")), asst(use("a")), user(res("a"))]
        self.assertEqual(found("anthropic", msgs), ["error orphan-result 0", "error result-placement 0", "error duplicate-id 2"])
        self.assertIn("comes before its call in message 1", run_checks("anthropic", msgs)[1].message)

    def test_anthropic_last_message_has_calls(self) -> None:
        self.assertEqual(found("anthropic", [asst(use("a"))]), ["error unanswered-call 0", "error result-placement 0"])

    def test_anthropic_results_in_user_message_only(self) -> None:
        msgs = [asst(use("a")), {"role": "assistant", "content": [res("a")]}]
        self.assertEqual(found("anthropic", msgs), ["error result-placement 1"])

    def test_server_tool_blocks_are_not_calls(self) -> None:
        server = {"type": "server_tool_use", "id": "srvtoolu_01", "name": "web_search", "input": {}}
        self.assertEqual(found("anthropic", [asst(server, use("a")), user(res("a"))]), [])

    def test_clean_openai_chat(self) -> None:
        code, out, err = run([sample("chat_clean.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("format: openai-chat" + chr(10)))

    def test_openai_chat_missing_tool_message_is_a_warning(self) -> None:
        code, out, err = run([sample("chat_missing_tool.json")])
        self.assertEqual(code, 0)
        self.assertIn("warning unanswered-call message 1: tool call call_2 has no result later in the file", out)
        self.assertIn("findings: 0 errors, 1 warnings (unanswered-call 1,", out)

    def test_openai_chat_orphan_and_duplicate_are_warnings(self) -> None:
        orphan = chat_clean() + [{"role": "tool", "tool_call_id": "call_9", "content": "x"}]
        self.assertEqual(found("openai-chat", orphan), ["warning orphan-result 5"])
        dup = chat_clean()
        dup[1]["tool_calls"].append(chat_call("call_1"))
        self.assertEqual(found("openai-chat", dup), ["warning duplicate-id 1"])

    def test_openai_chat_has_no_placement_rule(self) -> None:
        msgs = chat_clean()
        msgs.insert(2, {"role": "user", "content": "hold on"})
        self.assertEqual(found("openai-chat", msgs), [])

    def test_clean_openai_responses(self) -> None:
        code, out, err = run([sample("responses_clean.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("format: openai-responses" + chr(10)))

    def test_orphan_function_call_output_is_a_warning(self) -> None:
        code, out, err = run([sample("responses_orphan.json")])
        self.assertEqual(code, 0)
        self.assertIn("warning orphan-result message 3: tool result call_9 matches no earlier tool call", out)

    def test_responses_unanswered_and_duplicate(self) -> None:
        msgs = resp_clean()[:2]
        self.assertEqual(found("openai-responses", msgs), ["warning unanswered-call 1"])
        dup = resp_clean() + [dict(resp_clean()[1])]
        self.assertEqual(found("openai-responses", dup), ["warning unanswered-call 3", "warning duplicate-id 3"])

    def test_wrapper_objects_are_read(self) -> None:
        code, out, err = run(["-"], stdin=json.dumps({"messages": chat_clean()}))
        self.assertEqual(code, 0)
        code, out, err = run(["--format", "openai-responses", "-"], stdin=json.dumps({"input": resp_clean()}))
        self.assertEqual((code, out.splitlines()[0]), (0, "format: openai-responses"))

    def test_format_option_overrides_detection(self) -> None:
        code, out, err = run(["--format", "openai-chat", sample("chat_missing_tool.json")])
        self.assertEqual(code, 0)
        code, out, err = run(["--format", "anthropic", sample("chat_missing_tool.json")])
        self.assertEqual((code, out.splitlines()[0]), (0, "format: anthropic"))

    def test_no_tool_calls_at_all(self) -> None:
        code, out, err = run(["-"], stdin=json.dumps([{"role": "user", "content": "hi"}]))
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("format: none" + chr(10)))

    def test_mixed_format_file_exits_2(self) -> None:
        code, out, err = run([sample("mixed_format.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("matches more than one format (anthropic, openai-chat)", err)

    def test_unknown_tool_keys_exit_2(self) -> None:
        code, out, err = run(["-"], stdin=json.dumps([{"role": "user", "content": [{"type": "x", "call_id": "c"}]}]))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("tool-like keys were found but no known format matches", err)

    def test_detect_returns_reasons(self) -> None:
        self.assertEqual(detect(anthropic_clean()), ("anthropic", None))
        self.assertEqual(detect(chat_clean()), ("openai-chat", None))
        self.assertEqual(detect(resp_clean()), ("openai-responses", None))
        self.assertEqual(detect([]), (None, None))

    def test_invalid_json_exits_2(self) -> None:
        code, out, err = run([sample("not_json.txt")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.endswith(": not JSON" + chr(10)))

    def test_bad_shapes_exit_2(self) -> None:
        bad: List[Any] = [{}, {"messages": "x"}, 5, ["a"], [{"role": "assistant", "tool_calls": "x"}], [{"role": "assistant", "tool_calls": [{}]}], [{"role": "tool", "content": "x"}], [{"type": "function_call"}]]
        for doc in bad:
            code, out, err = run(["--format", "auto", "-"], stdin=json.dumps(doc))
            self.assertEqual((code, out), (2, ""), json.dumps(doc))
            self.assertTrue(err.startswith("error: -: "), err)
        with self.assertRaises(Problem):
            load_messages(b"[1]")

    def test_too_large_exits_2(self) -> None:
        big = run(["-"], stdin=b"[" * (rules.MAX_BYTES + 1))
        self.assertEqual((big[0], big[1]), (2, ""))
        self.assertIn("too large", big[2])

    def test_usage_and_unreadable_file_exit_2(self) -> None:
        for argv in ([], ["a", "b"], ["--bogus"], [""], ["--format", "x", "a"], ["--format"], ["--format", "auto"], ["--format", "auto", "--format", "auto", "a"]):
            self.assertEqual(run(argv), [2, "", rules.USAGE + chr(10)], str(argv))
        code, out, err = run(["no" + chr(233) + "/missing.json"])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: no?/missing.json: cannot read the file" + chr(10))

    def test_render_counts_by_check_and_severity(self) -> None:
        msgs = chat_clean()[:3]
        out = render("openai-chat", run_checks("openai-chat", msgs))
        self.assertEqual(out.splitlines()[-1], "findings: 0 errors, 1 warnings (unanswered-call 1, orphan-result 0, result-placement 0, duplicate-id 0)")

    def test_samples_are_ascii_without_backslash(self) -> None:
        names = sorted(os.listdir(os.path.join(ROOT, "samples")))
        self.assertEqual(len(names), 12)
        for name in names:
            with open(sample(name), "rb") as fh:
                data = fh.read()
            self.assertTrue(data.endswith(chr(10).encode("ascii")), name)
            self.assertTrue(all(b < 128 for b in data) and bytes([92]) not in data, name)


if __name__ == "__main__":
    unittest.main()
