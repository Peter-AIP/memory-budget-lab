"""Replay structured agent decisions under a serialized byte cap."""
import argparse
import json
import random
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations
from pathlib import Path

POLICIES = ("fifo", "compact", "evict", "peel")


@dataclass(frozen=True)
class Event:
    key: str
    value: str
    source: str | None

    def size(self):
        fields = [self.key, self.value]
        if self.source is not None:
            fields.append(self.source)
        return len((json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
                    + "\n").encode("utf-8"))


def write(rows, event, policy, budget):
    if policy in ("compact", "peel"):
        rows[:] = [r for r in rows if r.key != event.key]
    rows.append(replace(event, source=None) if policy == "compact" else event)
    sizes = [r.size() for r in rows]
    used = sum(sizes)
    while used > budget:
        victim = 0
        if policy == "evict":
            latest = {r.key: i for i, r in enumerate(rows)}
            victim = next((i for i, r in enumerate(rows) if latest[r.key] != i),
                          max(range(len(rows)), key=sizes.__getitem__))
        elif policy == "peel":
            # Reclaim the largest marginal cost, not the longest whole row.
            savings = [size - replace(r, source=None).size()
                       for r, size in zip(rows, sizes)]
            index = max(range(len(rows)), key=savings.__getitem__)
            if savings[index]:
                rows[index] = replace(rows[index], source=None)
                used -= savings[index]
                sizes[index] -= savings[index]
                continue
        rows.pop(victim)
        used -= sizes.pop(victim)
    return used


def replay(events, policy, budget):
    if policy not in POLICIES or budget < 0:
        raise ValueError("invalid policy or budget")
    rows, truth = [], {}
    correct = stale = evidence = probes = peak = 0
    for event in events:
        truth[event.key] = event
        used = write(rows, event, policy, budget)
        if not 0 <= used <= budget:
            raise AssertionError("budget violation")
        peak = max(peak, used)
        # Query every known key after every write, including evicted keys.
        answers = {r.key: r for r in rows}
        probes += len(truth)
        for key, answer in answers.items():
            expected = truth[key]
            if answer.value == expected.value:
                correct += 1
                evidence += answer.source == expected.source
            else:
                stale += 1
    if not probes:
        raise ValueError("empty trace")
    return dict(budget=budget, policy=policy, probes=probes, correct=correct,
                stale=stale, missing=probes-correct-stale, evidence=evidence, peak=peak)


def synthetic(seed, steps, corrections, length):
    rng = random.Random(seed)
    count = 0
    for i in range(steps):
        if count and rng.random() < corrections:
            key = rng.randrange(count)
        else:
            key = count
            count += 1
        # Length changes preserve the key stream for paired comparisons.
        fraction = rng.random()
        yield Event(f"k{key}", f"v{i}", f"note-{i}:" + "x" * int(length * fraction))


def read_trace(path):
    with path.open(encoding="utf-8") as stream:
        for line, raw in enumerate(stream, 1):
            try:
                fields = json.loads(raw)
                if (not isinstance(fields, list) or len(fields) != 3
                        or not all(isinstance(x, str) and x for x in fields)):
                    raise ValueError
                event = Event(*fields)
                event.size()
            except ValueError:
                raise ValueError(f"invalid event at line {line}") from None
            yield event


def frontier(results):
    """Find the upper envelope of exact hit counts for one shared trace."""
    cuts = {Fraction(0), Fraction(1)}
    lines = [(r["policy"], r["correct"], r["evidence"] - r["correct"])
             for r in results]
    for (_, a, m), (_, b, n) in combinations(lines, 2):
        if m != n:
            point = Fraction(b - a, m - n)
            if 0 < point < 1:
                cuts.add(point)
    ordered = sorted(cuts)
    spans = []
    for lo, hi in zip(ordered, ordered[1:]):
        mid = (lo + hi) / 2
        scores = {name: a + m * mid for name, a, m in lines}
        best = max(scores.values())
        winners = tuple(k for k, v in scores.items() if v == best)
        if spans and spans[-1][2] == winners:
            lo = spans.pop()[0]
        spans.append((lo, hi, winners))
    return spans


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, help="JSONL arrays [key,value,source]")
    parser.add_argument("--budgets", type=int, nargs="+", default=[1024, 4096, 16384])
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--steps", type=int, default=128)
    parser.add_argument("--corrections", type=float, default=0.6)
    parser.add_argument("--length", type=int, default=256)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="emit raw counts as JSON")
    output.add_argument("--frontier", action="store_true", help="show proof-weight breakpoints")
    args = parser.parse_args()
    if (min(args.budgets) < 0 or args.steps < 1 or args.length < 0
            or not 0 <= args.corrections <= 1):
        parser.error("check budgets, steps, length and correction probability")
    try:
        events = list(read_trace(args.trace) if args.trace else
                      synthetic(args.seed, args.steps, args.corrections, args.length))
        results = [replay(events, p, b) for b in args.budgets for p in POLICIES]
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(results))
        return
    if args.frontier:
        for start in range(0, len(results), len(POLICIES)):
            group = results[start:start + len(POLICIES)]
            for lo, hi, names in frontier(group):
                print(f"{group[0]['budget']} bytes: {lo} < proof weight < {hi}: {', '.join(names)}")
        return
    print(" bytes  policy   correct%   stale%    miss%   proof%   peak")
    for r in results:
        rates = " ".join(f"{100*r[k]/r['probes']:8.2f}"
                         for k in ("correct", "stale", "missing", "evidence"))
        print(f"{r['budget']:6}  {r['policy']:7} {rates} {r['peak']:6}")


if __name__ == "__main__":
    main()
