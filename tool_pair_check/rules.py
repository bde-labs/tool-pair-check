MAX_BYTES = 1000000
USAGE = "error: expected [--format auto|anthropic|openai-chat|openai-responses] MESSAGES_JSON_FILE|-"
FORMATS = ("anthropic", "openai-chat", "openai-responses")
CHOICES = ("auto",) + FORMATS
CHECK_IDS = ("unanswered-call", "orphan-result", "result-placement", "duplicate-id")
ANTHROPIC_TYPES = ("tool_use", "tool_result")
RESPONSES_TYPES = ("function_call", "function_call_output")
TOOL_KEYS = ("tool_calls", "tool_call_id", "tool_use_id", "call_id")
