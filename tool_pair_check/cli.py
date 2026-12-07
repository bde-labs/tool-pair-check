import sys
from typing import List, Optional, Tuple

from . import rules
from .checks import render, run_checks
from .model import Problem, detect, load_messages, show


def fail(line: str) -> int:
    sys.stderr.write(line + chr(10))
    return 2


def read(path: str) -> Optional[bytes]:
    try:
        if path == "-":
            return sys.stdin.buffer.read(rules.MAX_BYTES + 1)
        with open(path, "rb") as fh:
            return fh.read(rules.MAX_BYTES + 1)
    except OSError:
        return None


def parse_args(argv: List[str]) -> Optional[Tuple[str, str]]:
    fmt: Optional[str] = None
    path: Optional[str] = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--format" and fmt is None and i + 1 < len(argv):
            fmt = argv[i + 1]
            i += 2
        elif path is None and arg != "" and (arg == "-" or not arg.startswith("--")):
            path = arg
            i += 1
        else:
            return None
    if path is None or (fmt is not None and fmt not in rules.CHOICES):
        return None
    return fmt or "auto", path


def main(argv: List[str]) -> int:
    parsed = parse_args(argv)
    if parsed is None:
        return fail(rules.USAGE)
    fmt, path = parsed
    blob = read(path)
    if blob is None:
        return fail("error: %s: cannot read the file" % show(path))
    try:
        messages = load_messages(blob)
        if fmt == "auto":
            detected, problem = detect(messages)
            if problem:
                raise Problem(problem)
            fmt = detected or "none"
        found = run_checks(fmt, messages) if fmt != "none" else []
    except Problem as exc:
        return fail("error: %s: %s" % (show(path), exc))
    sys.stdout.write(render(fmt, found))
    return 1 if any(f.severity == "error" for f in found) else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
