# cs-code-node-sandbox

Run a Copilot Studio code node on your machine, under the same rules the real one uses.

The code node runs Python 3.12 as a step in a workflow. Two of its rules cost people an
afternoon, and both are cheaper to meet here than in the designer:

1. **Literal input values arrive as strings.** A number typed as `10` arrives as `"10"`.
   Hand that to pandas and the run fails with `DynamicInvocationFailed`, which says
   nothing about types.
2. **There is no network.** Sockets and DNS are blocked, so `requests` and `urllib3`
   reach nothing.

`noderunner.py` calls your `main(inputs)` the way the node does: every input stringified,
one synchronous call, the result checked for JSON-serialisability, and a time limit.
Sockets are blocked while your function runs, so code that reaches for the network fails
here instead of after you have pasted it in.

Companion to **Copilot Studio | Python in a Workflow, and the Type That Breaks It** on
[The Workbench](https://www.theworkbench.blog).

## What it needs

Python 3.8 or later for the runner and three of the four samples. `nodes/dedupe.py` uses
pandas, which the real sandbox has preinstalled:

```
pip install -r requirements.txt
```

Nothing here contacts Copilot Studio. It consumes no Copilot Credits, which is the point:
the code node is a preview feature on usage-based billing, so the cheapest place to get
the logic right is not in the product.

## Use it

```
python noderunner.py nodes/safe_inputs.py --input quantity=10 --input unit_price=2.50
```

```
INPUTS   {
  "quantity": "10",
  "unit_price": "2.50"
}
         (every value is a string, as the node delivers them)

OUTPUT   {
  "discount_applied": 0.0,
  "subtotal": 25.0,
  "total": 25.0
}
```

Note the quotes in INPUTS. That is the whole lesson.

## The samples

| File | What it shows |
| --- | --- |
| `nodes/safe_inputs.py` | Converting each input, with errors that name the input |
| `nodes/naive_inputs.py` | The same maths without conversion. Fails on purpose |
| `nodes/dedupe.py` | pandas, and parsing a JSON array that arrives as text |
| `nodes/reaches_out.py` | What a network call does in a sealed sandbox |

Run the broken one to see the failure you would otherwise meet in the designer:

```
python noderunner.py nodes/naive_inputs.py --input quantity=10 --input unit_price=2.50
```

```
FAILED   TypeError: can't multiply sequence by non-int of type 'str'
```

Then run the identical code with `--raw`, which skips the stringifying:

```
python noderunner.py nodes/naive_inputs.py --raw --json '{"quantity":10,"unit_price":2.5}'
```

It passes. The code was never wrong about arithmetic. It was wrong about what the node
hands it, and `--raw` exists only to make that difference visible.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Returned a JSON-serialisable result |
| 1 | Usage or loading error |
| 2 | The function raised, the way a failed node run does |
| 3 | Returned something that will not serialise |
| 4 | Exceeded the time limit |

Exit 3 catches the other quiet one. The node returns a single JSON result, so a date, a
`Decimal` or a DataFrame has to become a plain type before you return it.

## What this does not reproduce

The sandbox blocks more than sockets. It also has no pip at run time, no shell or
subprocesses, and no files that survive a run. This runner only blocks the network,
because that is the restriction people write code against by accident. If your node
shells out or writes a file it expects to find next time, this will not catch it and the
real sandbox will.

The time limit here uses a worker thread, so it reports a runaway loop without being able
to kill it outright. The real node also keeps running to its limit if you cancel a run.

## Tests

```
python tests/run_tests.py
```

Eighteen cases when pandas is installed, fourteen without. They cover each exit code,
both time-limit boundaries, the stringify contract field by field, and the runaway loop.

## Contributions

Issues and pull requests are turned off. This repo accompanies a blog post and is kept as
the article describes it. If something here is wrong, a note through the blog is welcome.
