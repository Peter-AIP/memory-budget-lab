"""Keep versioned project decisions and export a byte-limited agent context."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def pack(rows, budget, required=()):
    """Prefer required keys, then recent facts, then inexpensive evidence."""
    required = set(required)
    if required.difference(r["key"] for r in rows):
        raise ValueError("required key not found")
    result = {"omitted": len(rows), "decisions": []}
    if budget < len(encode(result)):
        raise ValueError("budget too small for context header")
    items = result["decisions"]
    space = budget - len(encode(result))
    upgrades = []
    for row in sorted(rows, key=lambda r: r["key"] not in required):
        fact = dict(row, source=None)
        # A short quoted string can occupy fewer bytes than JSON null.
        extra = len(encode(row)) - len(encode(fact))
        if extra <= 0:
            fact["source"] = row["source"]
        # The omitted count can lose a decimal digit as a row is admitted.
        n = result["omitted"]
        cost = len(encode(fact)) - 1 + bool(items) + len(str(n - 1)) - len(str(n))
        if cost > space:
            if row["key"] in required:
                raise ValueError("required facts exceed budget")
            continue
        space -= cost
        result["omitted"] -= 1
        items.append(fact)
        if extra > 0:
            upgrades.append((extra, fact, row["source"]))
    for cost, fact, source in sorted(upgrades, key=lambda t: t[0]):
        if cost <= space:
            fact["source"] = source
            space -= cost
    payload = encode(result)
    if len(payload) > budget:
        raise ValueError("context exceeds budget")
    return payload


def store(db, project, key, value, source, expected):
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS decisions (
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, key TEXT NOT NULL,
        rev INTEGER NOT NULL, value TEXT NOT NULL, source TEXT NOT NULL,
        UNIQUE(project, key, rev))""")
    current = db.execute(
        "SELECT coalesce(max(rev),0) FROM decisions WHERE project=? AND key=?",
        (project, key)).fetchone()[0]
    if current != expected:
        raise ValueError(f"revision conflict: current revision is {current}")
    db.execute("INSERT INTO decisions(project,key,rev,value,source) VALUES (?,?,?,?,?)",
               (project, key, current + 1, value, source))
    db.commit()
    return encode({"key": key, "rev": current + 1})


def run(args):
    path = args.db.expanduser().resolve()
    if args.command == "put":
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            return store(db, args.project, args.key, args.value, args.source, args.expect)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if args.command == "context":
            rows = db.execute("""
                SELECT key,rev,value,source FROM decisions
                WHERE id IN (SELECT max(id) FROM decisions WHERE project=? GROUP BY key)
                ORDER BY id DESC""", (args.project,))
            return pack([dict(row) for row in rows], args.bytes, args.require)
        rows = db.execute("""SELECT key,rev,value,source FROM decisions
                             WHERE project=? AND key=? ORDER BY rev DESC""",
                          (args.project, args.key))
        first = rows.fetchone()
        if first is None:
            raise ValueError("key not found")
        if args.command == "get":
            return encode(dict(first))
        return encode([dict(first), *(dict(row) for row in rows)])


def text(value):
    if not value.strip() or value.strip() != value:
        raise argparse.ArgumentTypeError("empty or padded field")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path,
                        default=Path.home() / ".memory-budget-lab" / "decisions.sqlite3")
    parser.add_argument("--project", required=True, type=text)
    commands = parser.add_subparsers(dest="command", required=True)
    put = commands.add_parser("put", help="create or explicitly replace a decision")
    put.add_argument("key", type=text)
    put.add_argument("value", type=text)
    put.add_argument("--source", type=text, required=True)
    put.add_argument("--expect", type=int, default=0, help="revision previously read")
    for cmd in ("get", "history"):
        commands.add_parser(cmd).add_argument("key", type=text)
    context = commands.add_parser("context", help="write one UTF-8 JSON line")
    context.add_argument("--bytes", type=int, required=True)
    context.add_argument("--require", type=text, action="append", default=[])
    try:
        sys.stdout.buffer.write(run(parser.parse_args()))
    except (ValueError, sqlite3.Error, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
