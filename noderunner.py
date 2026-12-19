#!/usr/bin/env python3
"""
noderunner.py - run a Copilot Studio code node on your machine, with the same rules.

The code node runs Python 3.12 in a sealed sandbox. Two of its rules catch people out,
and both are cheaper to meet here than in the designer:

  1. Literal input values arrive as STRINGS. A number typed as 10 arrives as "10".
     Hand that to pandas and the run fails with DynamicInvocationFailed.
  2. There is no network. requests and urllib3 cannot reach anything.

This runner calls your main(inputs) the way the node does: every input stringified, one
synchronous call, the result checked for JSON-serialisability, and a time limit. Network
access is blocked while your function runs, so code that reaches for it fails here
instead of after you have pasted it in.

Usage:
  python noderunner.py nodes/safe_inputs.py --input quantity=10 --input unit_price=2.50
  python noderunner.py nodes/dedupe.py --input rows='[{"id":1},{"id":1}]'
  python noderunner.py nodes/safe_inputs.py --json '{"quantity":"10"}'
  python noderunner.py nodes/naive_inputs.py --input quantity=10   # fails on purpose

Exit codes:
  0  the function returned a JSON-serialisable result
  1  usage or loading error
  2  the function raised, the way a failed node run does
  3  the function returned something that will not serialise
  4  the function exceeded the time limit
"""

import argparse
import builtins
import importlib.util
import json
import socket
import sys
import threading
import time

EXIT_OK, EXIT_ERROR, EXIT_RAISED, EXIT_UNSERIALISABLE, EXIT_TIMEOUT = 0, 1, 2, 3, 4

DEFAULT_TIME_LIMIT = 60   # the node's default
MAX_TIME_LIMIT = 300      # the node's ceiling


class SandboxViolation(RuntimeError):
    pass


def _no_network(*_a, **_k):
    raise SandboxViolation(
        "This code node sandbox has no network access. Sockets and DNS are blocked, so "
        "requests and urllib3 cannot reach external services. Call the service from a "
        "connector action in an earlier or later workflow step and pass the result in."
    )


class blocked_network:
    """Block socket use for the duration of the call, as the sandbox does."""

    def __enter__(self):
        self._socket = socket.socket
        self._create = socket.create_connection
        self._getaddr = socket.getaddrinfo
        socket.socket = _no_network
        socket.create_connection = _no_network
        socket.getaddrinfo = _no_network
        return self

    def __exit__(self, *_exc):
        socket.socket = self._socket
        socket.create_connection = self._create
        socket.getaddrinfo = self._getaddr
        return False


def load_main(path):
    spec = importlib.util.spec_from_file_location("code_node", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "main"):
        raise ImportError(
            f"{path} has no main(inputs). The node calls main(inputs) once and uses "
            f"what it returns, so your code has to live in that function."
        )
    return module.main


def stringify(pairs):
    """Every literal input the designer passes arrives as a string. Reproduce that."""
    out = {}
    for key, value in pairs.items():
        if isinstance(value, str):
            out[key] = value
        elif isinstance(value, bool):
            out[key] = "true" if value else "false"
        elif value is None:
            out[key] = ""
        elif isinstance(value, (int, float)):
            out[key] = repr(value) if isinstance(value, float) else str(value)
        else:
            out[key] = json.dumps(value)
    return out


def call_with_limit(fn, inputs, limit):
    """Run fn in a worker so a runaway loop reports as a timeout, as the node does."""
    box = {}

    def target():
        try:
            with blocked_network():
                box["value"] = fn(inputs)
        except BaseException as exc:  # noqa: BLE001 - report it like a failed run
            box["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    started = time.monotonic()
    worker.start()
    worker.join(limit)
    elapsed = time.monotonic() - started
    if worker.is_alive():
        return None, None, elapsed, True
    return box.get("value"), box.get("error"), elapsed, False


def main(argv=None):
    p = argparse.ArgumentParser(description="Run a code node locally under its own rules.")
    p.add_argument("module", help="path to a .py file defining main(inputs)")
    p.add_argument("--input", action="append", default=[], metavar="NAME=VALUE",
                   help="an input, repeatable. Values arrive as strings, as in the node.")
    p.add_argument("--json", dest="json_inputs",
                   help="all inputs as a JSON object. Values are still stringified.")
    p.add_argument("--raw", action="store_true",
                   help="skip stringifying, to show what the node does NOT do")
    p.add_argument("--time-limit", type=int, default=DEFAULT_TIME_LIMIT,
                   help=f"seconds, 1 to {MAX_TIME_LIMIT} (node default {DEFAULT_TIME_LIMIT})")
    args = p.parse_args(argv)

    if not 1 <= args.time_limit <= MAX_TIME_LIMIT:
        print(f"Time limit must be 1 to {MAX_TIME_LIMIT} seconds, matching the node.",
              file=sys.stderr)
        return EXIT_ERROR

    pairs = {}
    if args.json_inputs:
        try:
            parsed = json.loads(args.json_inputs)
        except json.JSONDecodeError as exc:
            print(f"--json is not valid JSON: {exc}", file=sys.stderr)
            return EXIT_ERROR
        if not isinstance(parsed, dict):
            print("--json must be an object of input names to values.", file=sys.stderr)
            return EXIT_ERROR
        pairs.update(parsed)
    for item in args.input:
        if "=" not in item:
            print(f"--input needs NAME=VALUE, got {item!r}", file=sys.stderr)
            return EXIT_ERROR
        name, _, value = item.partition("=")
        pairs[name.strip()] = value

    inputs = pairs if args.raw else stringify(pairs)

    try:
        fn = load_main(args.module)
    except (OSError, ImportError, SyntaxError) as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_ERROR

    print(f"INPUTS   {json.dumps(inputs, indent=2, sort_keys=True)}")
    if not args.raw:
        print("         (every value is a string, as the node delivers them)")
    print()

    value, error, elapsed, timed_out = call_with_limit(fn, inputs, args.time_limit)

    if timed_out:
        print(f"TIMEOUT after {args.time_limit}s. In the node this fails the run. Raise "
              f"the limit under Advanced parameters, up to {MAX_TIME_LIMIT}, or make the "
              f"code faster.", file=sys.stderr)
        return EXIT_TIMEOUT

    if error is not None:
        kind = type(error).__name__
        print(f"FAILED   {kind}: {error}", file=sys.stderr)
        if isinstance(error, SandboxViolation):
            return EXIT_RAISED
        print("\nIn the designer this surfaces as DynamicInvocationFailed: \"Can't run "
              "this code. Review the code, inputs, and outputs, then try again.\" The "
              "usual cause is a string input used as a number or a list. Convert it "
              "first with int(), float() or json.loads().", file=sys.stderr)
        return EXIT_RAISED

    try:
        rendered = json.dumps(value, indent=2, sort_keys=True, default=str)
        json.dumps(value)  # strict check: default=str above would hide the problem
    except (TypeError, ValueError) as exc:
        print(f"NOT SERIALISABLE  {exc}", file=sys.stderr)
        print("The node returns one JSON result. Convert dates, Decimals and DataFrames "
              "to plain types before returning: .isoformat(), float(), .to_dict().",
              file=sys.stderr)
        return EXIT_UNSERIALISABLE

    print(f"OUTPUT   {rendered}")
    print(f"\nReturned in {elapsed:.3f}s, inside the {args.time_limit}s limit.")
    if not isinstance(value, dict):
        print("Note: this returned a bare value, not a dict. That is allowed with the "
              "Code response option, where later steps read it as `output`. Structured "
              "output and custom JSON need named fields, so return a dict for those.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
