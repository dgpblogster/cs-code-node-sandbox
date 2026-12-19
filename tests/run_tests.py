#!/usr/bin/env python3
"""Assert the runner reproduces the node's rules. Run: python tests/run_tests.py"""
import io, os, sys, contextlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import noderunner  # noqa: E402

N = lambda name: os.path.join(ROOT, "nodes", name)  # noqa: E731

try:
    import pandas  # noqa: F401
    HAVE_PANDAS = True
except ImportError:
    HAVE_PANDAS = False

CASES = [
    ([N("safe_inputs.py"), "--input", "quantity=10", "--input", "unit_price=2.50"],
     noderunner.EXIT_OK, ["\"total\": 25.0"]),
    ([N("safe_inputs.py"), "--input", "quantity=10", "--input", "unit_price=2.50",
      "--input", "discount_pct=15"],
     noderunner.EXIT_OK, ["\"total\": 21.25", "\"discount_applied\": 3.75"]),
    # Missing inputs fall back to the defaults rather than raising.
    ([N("safe_inputs.py")], noderunner.EXIT_OK, ["\"total\": 0"]),
    # A value that is not a number at all reports which input is wrong.
    ([N("safe_inputs.py"), "--input", "quantity=ten"],
     noderunner.EXIT_RAISED, ["quantity", "whole number"]),
    # The documented trap: numbers arrive as strings and naive code breaks.
    ([N("naive_inputs.py"), "--input", "quantity=10", "--input", "unit_price=2.50"],
     noderunner.EXIT_RAISED, ["TypeError", "DynamicInvocationFailed"]),
    # --raw shows what the node does NOT do, so the same code suddenly works.
    ([N("naive_inputs.py"), "--raw", "--json", '{"quantity":10,"unit_price":2.5}'],
     noderunner.EXIT_OK, ["\"total\": 25.0"]),
    # The sandbox has no network.
    ([N("reaches_out.py"), "--input", "url=https://example.com"],
     noderunner.EXIT_RAISED, ["SandboxViolation", "no network access"]),
    # Time limit must stay inside the node's own 1 to 300 range.
    ([N("safe_inputs.py"), "--time-limit", "301"], noderunner.EXIT_ERROR, ["1 to 300"]),
    ([N("safe_inputs.py"), "--time-limit", "0"], noderunner.EXIT_ERROR, ["1 to 300"]),
    # A module with no main() is rejected with the reason.
    ([os.path.join(ROOT, "tests", "_nomain.py")], noderunner.EXIT_ERROR,
     ["no main(inputs)"]),
    ([N("safe_inputs.py"), "--json", "{not json}"], noderunner.EXIT_ERROR, ["not valid JSON"]),
    ([N("safe_inputs.py"), "--input", "noequalssign"], noderunner.EXIT_ERROR, ["NAME=VALUE"]),
]

if HAVE_PANDAS:
    CASES += [
        ([N("dedupe.py"), "--input",
          'rows=[{"id":1,"name":"A"},{"id":1,"name":"A"},{"id":2,"name":"B"}]',
          "--input", "key=id"],
         noderunner.EXIT_OK, ["\"kept\": 2", "\"removed\": 1"]),
        ([N("dedupe.py"), "--input", "rows=not json"],
         noderunner.EXIT_RAISED, ["has to parse"]),
        ([N("dedupe.py"), "--input", 'rows=[{"id":1}]', "--input", "key=nope"],
         noderunner.EXIT_RAISED, ["not in the data"]),
        ([N("dedupe.py"), "--input", "rows="], noderunner.EXIT_OK, ["\"kept\": 0"]),
    ]


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = noderunner.main(argv)
        except SystemExit as exc:          # argparse errors on bad usage
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue() + err.getvalue()


def main():
    helper = os.path.join(ROOT, "tests", "_nomain.py")
    with open(helper, "w", encoding="utf-8") as fh:
        fh.write("# deliberately has no main(inputs)\nVALUE = 1\n")

    failures = []
    try:
        for argv, want, musts in CASES:
            code, text = run(argv)
            label = " ".join(os.path.basename(a) for a in argv)
            if code != want:
                failures.append(f"{label}\n    exit {code}, expected {want}\n    {text.strip()[:200]}")
                continue
            missing = [m for m in musts if m not in text]
            if missing:
                failures.append(f"{label}\n    missing: {missing}")
            else:
                print(f"PASS  exit {code}  {label}")

        # Stringify must turn every literal into the string the node would deliver.
        got = noderunner.stringify(
            {"i": 10, "f": 2.5, "s": "x", "b": True, "n": None, "l": [1, 2], "d": {"k": 1}}
        )
        want = {"i": "10", "f": "2.5", "s": "x", "b": "true", "n": "",
                "l": "[1, 2]", "d": '{"k": 1}'}
        if got != want:
            failures.append(f"stringify\n    got {got}\n    want {want}")
        else:
            print("PASS           stringify matches the node's delivery")

        # The time limit has to actually cut a runaway loop off.
        spin = os.path.join(ROOT, "tests", "_spin.py")
        with open(spin, "w", encoding="utf-8") as fh:
            fh.write("import time\ndef main(inputs):\n    time.sleep(30)\n    return {}\n")
        try:
            code, text = run([spin, "--time-limit", "1"])
            if code != noderunner.EXIT_TIMEOUT or "TIMEOUT" not in text:
                failures.append(f"timeout\n    exit {code}, expected {noderunner.EXIT_TIMEOUT}")
            else:
                print(f"PASS  exit {code}  time limit stops a runaway node")
        finally:
            os.remove(spin)
    finally:
        os.remove(helper)

    if not HAVE_PANDAS:
        print("\nSKIPPED the four dedupe.py cases: pandas is not installed. "
              "pip install -r requirements.txt to run them.")

    print()
    if failures:
        print(f"{len(failures)} failure(s):")
        for f in failures:
            print("  FAIL  " + f)
        return 1
    print("All tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
