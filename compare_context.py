"""Compare source peeling with whole-record admission on this repo's CI settings."""
import json
from pathlib import Path

from decisions import encode, pack


def main():
    path = Path(".github/workflows/test.yml")
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = []
    for key, prefix in (("test", "- run: "), ("python", "python-version: "),
                        ("runner", "runs-on: ")):
        index, line = next((i, s.strip()) for i, s in enumerate(lines, 1)
                           if s.strip().startswith(prefix))
        rows.append(dict(key=key, rev=1, value=line[len(prefix):].strip('"'),
                         source=f"{path.as_posix()}:{index} {line}"))

    print("bytes whole peel sources")
    for limit in (128, 256, 512):
        whole = {"omitted": len(rows), "decisions": []}
        for row in rows:
            trial = {"omitted": whole["omitted"] - 1, "decisions": whole["decisions"] + [row]}
            if len(encode(trial)) <= limit:
                whole = trial
        kept = json.loads(pack(rows, limit))["decisions"]
        print(limit, len(whole["decisions"]), len(kept),
              sum(r["source"] is not None for r in kept))


if __name__ == "__main__":
    main()
