# memory-budget-lab

Agent developers can replay memory updates under a byte limit and see when keeping original evidence becomes worth losing some current answers.

From a clean checkout with Python 3.13 on PATH, run these commands in the repository root. Only the standard library is required.

```sh
python memory_lab.py --budgets 1024
python memory_lab.py --budgets 1024 --frontier
```

```text
 bytes  policy   correct%   stale%    miss%   proof%   peak
  1024  fifo       23.35     0.00    76.65    23.35   1024
  1024  compact   100.00     0.00     0.00     0.00    613
  1024  evict      42.08     0.00    57.92    42.08   1024
  1024  peel      100.00     0.00     0.00    35.53   1023
1024 bytes: 0 < proof weight < 1565/1742: peel
1024 bytes: 1565/1742 < proof weight < 1: evict
```

## What changes at the boundary?

Give a correct answer with evidence full credit and a correct answer without evidence partial credit. For proof weight w, the score is (1 − w) × correct rate + w × proof rate. Missing and stale answers earn nothing.

On this trace, peel keeps every current value but discards some original notes. Evict keeps fewer values, each backed by a note. The frontier intersects all policy score lines using rational arithmetic and reports the winners on open intervals. At an interior switch both adjacent winners tie. At zero weight compare correct rates, and at full weight compare proof rates. Use `--json` to inspect the raw counts. The boundary depends on the trace and this choice of utility.

## Replay your own updates

Save this as `events.jsonl` in UTF-8. Each line is an array of nonempty strings in key, value, evidence order. Later writes supersede earlier ones.

```json
["region","west","Initial deployment memo"]
["owner","ops","On-call handoff"]
["region","east","Migration completed"]
```

```sh
python memory_lab.py --trace events.jsonl --budgets 48 96
python memory_lab.py --trace events.jsonl --budgets 48 96 --frontier
```

The CLI reads the file locally. It prints aggregate counts or rates. Use sanitized traces for anything you share.

## Retention rules

| Policy | When space runs out |
| --- | --- |
| fifo | Remove the oldest complete event first. |
| compact | Always keep just the newest key and value per key. Drop the oldest remaining fact first. |
| evict | Drop superseded records first, then the largest whole record. |
| peel | Replace superseded records on write. Strip the evidence that frees the most bytes first. Once all evidence is gone, drop the oldest fact. |

Ties go to the oldest record. Stripped evidence stays gone until a new write. Each record costs the UTF-8 bytes of its compact JSON array plus a line feed. Stripping removes the final array field. Peak measures retained bytes after enforcement. The input, evaluator, transient writes and Python object overhead are outside the cap.

After every write, query every key seen so far. The newest stored value wins. All probes count toward the denominator, including misses. Proof requires both the correct value and exact latest evidence. These policies discard superseded records before dropping their replacements, so stale reads are structurally absent with this reader. Perfect key extraction and exact lookup make this a retention experiment. It cannot establish model accuracy, token savings or real-world performance.

## Reproduce the sweep

```sh
python -m unittest -v
python benchmark.py
```

The sweep varies source padding, correction probability and byte cap. Each row averages per-seed rates with equal weights. Compare rows with matching inputs. The generator uses synthetic unique values, random keys for corrections and filler text. All policies see identical events per condition. See [benchmark.py](benchmark.py) for the grid and [memory_lab.py](memory_lab.py) for CLI defaults.

[MemoraX W1](https://arxiv.org/abs/2612.37536) and [MemKernel](https://github.com/flufy3d/MemKernel) motivated the question. These policies are independent simplified models. No third-party code, weights or datasets are bundled. The project uses the [MIT license](LICENSE).
