import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from decisions import encode, pack


class ContextTests(unittest.TestCase):
    def test_all_caps_and_digit_boundaries(self):
        rows = [dict(key=str(i), rev=1, value="東京\n", source='"ok"') for i in range(12)]
        empty = len(encode({"omitted": len(rows), "decisions": []}))
        for budget in range(empty, 900):
            raw = pack(rows, budget)
            self.assertLessEqual(len(raw), budget)
            result = json.loads(raw)
            self.assertEqual(len(result["decisions"]) + result["omitted"], len(rows))
        self.assertEqual(result["decisions"], rows)

    def test_best_evidence_count_for_same_facts(self):
        rows = [dict(key=k, value=k, rev=1, source=k*n)
                for k, n in zip("abc", (30, 5, 5))]
        expected = [dict(rows[0], source=None), *rows[1:]]
        exact = encode({"omitted": 0, "decisions": expected})
        self.assertEqual(pack(rows, len(exact)), exact)
        self.assertNotEqual(pack(rows, len(exact)-1), exact)
        self.assertEqual(rows[0]["source"], "a"*30)

    def test_mandatory_before_recent(self):
        rows = [dict(key=k, value="x", rev=1, source="long source") for k in "ab"]
        limit = len(encode({"omitted": 1, "decisions": [dict(rows[1], source=None)]}))
        raw = pack(rows, limit, ["b"])
        self.assertEqual(json.loads(raw)["decisions"], [dict(rows[1], source=None)])
        for required in (["a", "b"], ["absent"]):
            with self.assertRaises(ValueError):
                pack(rows, limit, required)

    def test_short_source_can_be_smaller_than_null(self):
        rows = [dict(key="a", rev=1, value="x", source="s")]
        exact = encode({"omitted": 0, "decisions": rows})
        self.assertEqual(pack(rows, len(exact), ["a"]), exact)


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "space #1.sqlite3"

    def command(self, *args, project="api"):
        return [sys.executable, str(Path(__file__).with_name("decisions.py")),
                "--db", str(self.db), "--project", project, *args]

    def cli(self, *args, project="api", error=False):
        p = subprocess.run(self.command(*args, project=project), capture_output=True)
        if error:
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertEqual(p.stdout, b"")
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_restart_update_isolation_and_recovery(self):
        self.cli("get", "run", error=True)
        self.assertFalse(self.db.exists())
        self.cli("put", "run", "old", "--source", "A")
        self.cli("put", "run", "other", "--source", "B", project="web")
        self.cli("put", "run", "new", "--source", "C"*300, "--expect", "1")
        self.cli("put", "run", "bad", "--source", " ", "--expect", "2", error=True)
        self.cli("put", "run", "bad", "--source", "old", error=True)
        self.cli("context", "--bytes", "10", error=True)
        item = self.cli("context", "--bytes", "110", "--require", "run")["decisions"][0]
        self.assertEqual(item, dict(key="run", rev=2, value="new", source=None))
        self.assertEqual(self.cli("get", "run")["source"], "C"*300)
        self.assertEqual(self.cli("get", "run", project="web")["value"], "other")
        history = self.cli("history", "run")
        self.assertEqual([row["value"] for row in history], ["new", "old"])

    def test_only_one_writer_can_advance_revision(self):
        self.cli("put", "k", "old", "--source", "start")
        jobs = [subprocess.Popen(self.command("put", "k", v, "--source", v, "--expect", "1"),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                for v in ("left", "right")]
        outputs = [job.communicate(timeout=15) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 2])
        self.assertIn(b"revision conflict", b"".join(stderr for _, stderr in outputs))
        result = self.cli("get", "k")
        self.assertEqual(result["rev"], 2)
        self.assertEqual(result["source"], result["value"])
