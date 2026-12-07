# tool-pair-check

Catch unanswered tool calls, orphan results, misplaced results and reused ids in saved Anthropic and OpenAI agent conversations.

[![Checks](https://github.com/bde-labs/tool-pair-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/tool-pair-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/tool-pair-check tool-pair-check MESSAGES.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/tool-pair-check
tool-pair-check MESSAGES.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/tool-pair-check.git && cd tool-pair-check
python3 -B -m tool_pair_check samples/anthropic_clean.json
python3 -B -m tool_pair_check samples/anthropic_missing_result.json
bash check
```

Output of `python3 -B -m tool_pair_check samples/anthropic_missing_result.json` (exit code 1):

```text
format: anthropic
error unanswered-call message 1: tool call toolu_03 has no result later in the file
error result-placement message 2: message 2 has no tool_result for tool_use toolu_03
findings: 2 errors, 0 warnings (unanswered-call 1, orphan-result 0, result-placement 1, duplicate-id 0)
```

A small offline tool that reads a saved AI-agent conversation (a JSON file of messages) and checks that every tool call has its matching result in the place the provider's rules require. It reports calls with no result, results with no call, results in the wrong place and reused ids, for the Anthropic Messages, OpenAI Chat Completions and OpenAI Responses shapes. It only reads the file: it never calls a model or any API, never writes a file and needs no SDK.

**What a clean result means.** The Anthropic rules are read from vendor documentation dated Nov 27, 2026 (re-read Dec 1, 2026) and can change. The OpenAI findings are warnings because the OpenAI function-calling guide shows the pairing in its examples but does not state it as a requirement or give an error text. A clean result does not guarantee that a provider will accept the request. Server-tool blocks (`server_tool_use` and its result blocks) are not modelled, including the case where a server tool call without a result block forces the user message to hold only `tool_result` blocks; computer-use `toolset_name` rules and request settings such as `tool_choice` are out of scope.

## Severity

| Format | `unanswered-call`, `orphan-result`, `duplicate-id` | `result-placement` |
|---|---|---|
| `anthropic` | error | error (this format only) |
| `openai-chat` | warning | not used |
| `openai-responses` | warning | not used |

Only errors make the exit code 1; warnings are printed and counted.

## Run

From this folder: `python3 -B -m tool_pair_check [--format auto|anthropic|openai-chat|openai-responses] MESSAGES_JSON_FILE` (use `-` to read standard input). `bash check` runs the unit tests and the committed samples, offline.

## Input

A JSON file of at most 1,000,000 bytes: a list of messages, or an object whose `messages` list (or, failing that, `input` list) holds them. `auto` (the default) decides from the whole file: a `tool_use` or `tool_result` content block means `anthropic`; an assistant message with `tool_calls` or a `role` of `tool` means `openai-chat`; items of type `function_call` or `function_call_output` mean `openai-responses`. A file that matches two formats, or none while it contains tool-like keys (`tool_calls`, `tool_call_id`, `tool_use_id`, `call_id`), exits 2; a file with no tool-like content prints `format: none` and exits 0. A bad shape (a message that is not an object, a call or result without a text id, `tool_calls` that is not a list of objects) and anything unreadable exits 2 with one stderr line and nothing on stdout.

## Output and exit codes

`format: NAME`, then one line per finding, `SEVERITY CHECK-ID message N: text` (N counts messages from 0), then `findings: E errors, W warnings (unanswered-call A, orphan-result B, result-placement C, duplicate-id D)`. Exit 1 if there is any error, 0 otherwise, 2 for unusable input and bad usage.

## Rules

- `unanswered-call`: a call (`tool_use` block, `tool_calls` entry or `function_call` item) with no result of the same id later in the file.
- `orphan-result`: a result (`tool_result` block, `role: tool` message or `function_call_output` item) whose id matches no earlier call.
- `result-placement` (Anthropic only): after an assistant message with `tool_use` blocks, the next message must exist, must have role `user`, and must hold a `tool_result` for every `tool_use` id; every `tool_result` block must come before any `text` block. Also reported: a result that comes before its call. A skipped call answered with `is_error: true` is a normal result.
- `duplicate-id`: two calls with one id, or two results for one id.

## Contributing

Bug reports and ideas are welcome. Open an issue at https://github.com/bde-labs/tool-pair-check/issues or start a thread at https://github.com/bde-labs/tool-pair-check/discussions. Run `bash check` before you send a pull request.
