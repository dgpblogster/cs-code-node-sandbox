"""
Deduplication with pandas, one of the uses the documentation suggests the node for.

A JSON array typed into the designer arrives as one JSON STRING, not a list, so it is
parsed before pandas sees it. Passing the raw string to pandas is the documented cause
of DynamicInvocationFailed.

The DataFrame is converted back to plain Python before returning, because the node
serialises one JSON result and a DataFrame is not JSON.

Run it:
  python noderunner.py nodes/dedupe.py \
    --input rows='[{"id":1,"name":"A"},{"id":1,"name":"A"},{"id":2,"name":"B"}]' \
    --input key=id
"""

import json

import pandas as pd


def main(inputs):
    raw = (inputs.get("rows") or "").strip()
    if not raw:
        return {"rows": [], "removed": 0, "kept": 0}

    try:
        rows = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Input 'rows' should be a JSON array of objects. It arrives as text, so it "
            f"has to parse. Error at position {exc.pos}: {exc.msg}"
        ) from exc

    if not isinstance(rows, list):
        raise ValueError(f"Input 'rows' should be a JSON array, got {type(rows).__name__}")
    if not rows:
        return {"rows": [], "removed": 0, "kept": 0}

    frame = pd.DataFrame(rows)
    key = (inputs.get("key") or "").strip()
    if key:
        if key not in frame.columns:
            raise ValueError(
                f"Input 'key' names column {key!r}, which is not in the data. "
                f"Columns present: {', '.join(map(str, frame.columns))}"
            )
        deduped = frame.drop_duplicates(subset=[key])
    else:
        deduped = frame.drop_duplicates()

    return {
        "rows": json.loads(deduped.to_json(orient="records")),
        "removed": int(len(frame) - len(deduped)),
        "kept": int(len(deduped)),
    }
