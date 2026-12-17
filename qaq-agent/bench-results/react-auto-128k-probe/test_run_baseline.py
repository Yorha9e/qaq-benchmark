from __future__ import annotations

import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run_baseline


class RunBaselineTests(unittest.TestCase):
    def test_build_command_pins_mode_and_parameters(self) -> None:
        args = argparse.Namespace(
            questions="q.jsonl", config="c.toml", db="bench.db", server="http://server",
            token="tok", output_dir="out", concurrency=2, seed=42, temperature=0,
        )
        command = run_baseline.build_command(args, "B")
        self.assertEqual(command[:3], ["go", "run", "./cmd/qaq-bench"])
        self.assertIn("modeB", command)
        self.assertIn("enhanced", command)
        self.assertIn("full", command)
        self.assertIn("grouped", command)
        self.assertEqual(command[command.index("-concurrency") + 1], "2")
        self.assertEqual(command[command.index("-temperature") + 1], "0")
        self.assertTrue(command[command.index("-out") + 1].endswith("baseline-modeB.jsonl"))

    def test_dry_run_does_not_invoke_benchmark(self) -> None:
        args = argparse.Namespace(
            questions="q.jsonl", config="c.toml", db="bench.db", server="http://server",
            token="tok", output_dir="out", concurrency=2, seed=42, temperature=0,
            dry_run=True,
        )
        with mock.patch.object(run_baseline.subprocess, "run") as run:
            manifest = run_baseline.run_baseline(args)
        run.assert_not_called()
        self.assertTrue(manifest["dry_run"])
        self.assertEqual(set(manifest["commands"]), {"A", "B"})

    def test_manifest_hashes_results_and_test_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            questions = root / "questions.jsonl"
            questions.write_text('{"qid":"q1"}\n', encoding="utf-8")
            config = root / "config.toml"
            config.write_text("[llm]\n", encoding="utf-8")
            db = root / "bench.db"
            db.write_bytes(b"db")
            output_dir = root / "out"
            args = argparse.Namespace(
                questions=str(questions), config=str(config), db=str(db), server="http://server",
                token="tok", output_dir=str(output_dir), concurrency=2, seed=42, temperature=0,
                dry_run=False, force=False,
            )

            def fake_run(command, *, cwd, check):
                self.assertTrue(check)
                output = Path(command[command.index("-out") + 1])
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps({"qid": "q1"}) + "\n", encoding="utf-8")

            with mock.patch.object(run_baseline.subprocess, "run", side_effect=fake_run) as run:
                manifest = run_baseline.run_baseline(args)
            self.assertEqual(run.call_count, 2)
            self.assertIn("probe_test.go", manifest["scripts"])
            self.assertIn("test_analyze_probe.py", manifest["scripts"])
            self.assertIn("test_run_baseline.py", manifest["scripts"])
            self.assertEqual(manifest["results"]["modeA"]["rows"], 1)
            self.assertTrue((output_dir / "baseline-run-manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
