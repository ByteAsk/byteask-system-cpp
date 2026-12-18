"""Exercise the CLI with small, synthetic Harbor job directories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCORE = Path(__file__).with_name("score.py")
USAGE = {"tokens": 100000, "cost_usd": 0.1, "turns": 2}


class ScoreTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def add(self, arm, task, usage=USAGE, run=1):
        trial = self.root / f"{arm}-{task}-20260101-00000{run}" / "trial"
        (trial / "agent").mkdir(parents=True)
        result = {"verifier_result": {"rewards": {"reward": 1}}}
        (trial / "result.json").write_text(json.dumps(result))
        if usage is not None:
            (trial / "agent" / "usage.json").write_text(json.dumps(usage))

    def report(self):
        return subprocess.check_output([sys.executable, str(SCORE), str(self.root)], text=True)

    def check_missing(self, missing):
        for arm in ("codex", "byteask"):
            self.add(arm, "a")
            self.add(arm, "b", None if arm == missing else USAGE)
        output = self.report()
        self.assertIn(f"('b', '{missing}')", output)
        self.assertEqual(output.count("incomplete"), 2)
        self.assertIn("2.0 against 2.0", output)
        self.assertNotIn("x0.500", output)
        self.assertNotIn("x2.000", output)

    def test_missing_byteask_usage(self):
        self.check_missing("byteask")

    def test_missing_codex_usage(self):
        self.check_missing("codex")

    def test_missing_tokens_keeps_cost_ratio(self):
        self.add("codex", "a")
        self.add("byteask", "a", {"turns": 1, "cost_usd": 0.1})
        output = self.report()
        self.assertRegex(output, r"tokens\s+incomplete")
        self.assertRegex(output, r"cost\s+x1\.000")

    def test_unpriced_model_keeps_token_ratio(self):
        self.add("codex", "a")
        self.add("byteask", "a", {"turns": 1, "tokens": 100000})
        output = self.report()
        self.assertRegex(output, r"tokens\s+x1\.000")
        self.assertRegex(output, r"cost\s+incomplete")
        self.assertRegex(output, r"byteask\s+1\s+1\s+0\s+100k\s+n/a")

    def test_no_completed_turn_in_one_repeat(self):
        self.add("codex", "a")
        self.add("byteask", "a")
        self.add("byteask", "a", {"tokens": 0, "cost_usd": 0, "turns": 0}, run=2)
        output = self.report()
        self.assertEqual(output.count("incomplete"), 2)
        self.assertIn("1.0 against 1.0", output)
        self.assertRegex(output, r"byteask\s+2\s+2\s+0\s+n/a\s+n/a")

    def test_recorded_zero_counts_in_repeat_average(self):
        self.add("codex", "a")
        self.add("byteask", "a")
        self.add("byteask", "a", {"tokens": 0, "cost_usd": 0, "turns": 1}, run=2)
        self.assertEqual(self.report().count("x0.500"), 2)

    def test_unpaired_missing_usage_only_affects_arm_summary(self):
        self.add("codex", "a")
        self.add("byteask", "a")
        self.add("byteask", "b", None)
        output = self.report()
        self.assertEqual(output.count("x1.000"), 2)
        self.assertRegex(output, r"byteask\s+2\s+2\s+0\s+n/a\s+n/a")
