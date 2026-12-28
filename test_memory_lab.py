import json
import tempfile
import unittest
from pathlib import Path

from fractions import Fraction

from memory_lab import Event, POLICIES, frontier, read_trace, replay, synthetic, write


class MemoryTest(unittest.TestCase):
    def test_exact_breakpoint_and_tied_policies(self):
        results = [dict(policy=p, correct=c, evidence=e)
                   for p, c, e in [("a", 9, 0), ("b", 6, 6), ("c", 6, 6), ("d", 5, 4)]]
        self.assertEqual(frontier(results), [(0, Fraction(1, 3), ("a",)),
                                             (Fraction(1, 3), 1, ("b", "c"))])

    def test_frontier_empty_store(self):
        runs = [replay([Event("x", "1", "a")], p, 0) for p in POLICIES]
        self.assertEqual(frontier(runs), [(0, 1, POLICIES)])

    def test_exact_utf8_boundary(self):
        event = Event("色", "青", 'a"\n')
        size = len('["色","青","a\\"\\n"]\n'.encode())
        self.assertEqual(event.size(), size)
        for policy in ("fifo", "evict", "peel"):
            self.assertEqual(replay([event], policy, size)["evidence"], 1)
            self.assertEqual(replay([event], policy, size-1)["evidence"], 0)

    def test_peel_by_marginal_savings(self):
        a = Event("long-key", "north", "abc")
        b = Event("k", "v", "123456")
        rows = [a]
        write(rows, b, "peel", a.size()+b.size()-1)
        self.assertEqual(rows, [a, Event("k", "v", None)])

    def test_correction_and_missing_denominator(self):
        events = [Event("a", "1", "x"), Event("b", "2", "y"), Event("a", "3", "z")]
        result = replay(events, "fifo", events[0].size())
        self.assertEqual((result["probes"], result["correct"], result["missing"]),
                         (5, 3, 2))
        for policy in POLICIES:
            rows = []
            for event in events:
                write(rows, event, policy, 1000)
            self.assertEqual({r.key: r.value for r in rows}, {"a": "3", "b": "2"})

    def test_superseded_before_longest(self):
        a = Event("a", "old", "x")
        b = Event("b", "now", "longer evidence")
        c = Event("a", "new", "x")
        rows = [a, b]
        write(rows, c, "evict", b.size()+c.size())
        self.assertEqual(rows, [b, c])

    def test_evidence_tradeoff(self):
        event = Event("a", "v", "x"*100)
        for policy in POLICIES:
            result = replay([event], policy, 16)
            self.assertEqual(result["correct"], int(policy in ("compact", "peel")))
            self.assertEqual(result["evidence"], 0)

    def test_byte_accounting_each_step(self):
        for budget in (0, 1, 19, 63, 512):
            for policy in POLICIES:
                rows = []
                for event in synthetic(11, 60, 0.4, 80):
                    used = write(rows, event, policy, budget)
                    self.assertEqual(used, sum(row.size() for row in rows))
                    self.assertLessEqual(used, budget)

    def test_paired_streams(self):
        short = list(synthetic(7, 40, 0.5, 20))
        long = list(synthetic(7, 40, 0.5, 300))
        self.assertEqual([r.key for r in short], [r.key for r in long])
        self.assertEqual(short, list(synthetic(7, 40, 0.5, 20)))

    def test_trace_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_text(json.dumps(["a", "b", "c"]) + "\n{}\n", encoding="utf8")
            stream = read_trace(path)
            self.assertEqual(next(stream), Event("a", "b", "c"))
            with self.assertRaisesRegex(ValueError, "line 2"):
                next(stream)
        with self.assertRaises(ValueError):
            replay([], "fifo", 100)
