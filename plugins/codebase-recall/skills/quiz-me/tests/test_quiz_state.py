from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "quiz_state.py"


class QuizStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = Path(self.tempdir.name) / ".quiz-me"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_cli(self, *args: str) -> dict:
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(completed.stdout)

    def add_item(self) -> dict:
        result = self.run_cli(
            "upsert",
            "--store",
            str(self.store),
            "--target",
            "CLI entrypoint ownership",
            "--prompt",
            "Which file defines the CLI entrypoint? [path]",
            "--answer",
            "src/cli.ts",
            "--source",
            "package.json:scripts.cli",
            "--tags",
            "cli,orientation",
            "--verified-at",
            "abc123",
        )
        return result["item"]

    def test_context_initializes_store_and_upsert_is_idempotent(self) -> None:
        context = self.run_cli("context", "--store", str(self.store), "--limit", "3")
        self.assertEqual(context["due"], [])

        first = self.add_item()
        second = self.add_item()
        self.assertEqual(first["id"], second["id"])

        items = json.loads((self.store / "items.json").read_text())["items"]
        self.assertEqual(len(items), 1)

    def test_good_review_advances_box_and_again_resets_it(self) -> None:
        item = self.add_item()
        good = self.run_cli(
            "review",
            "--store",
            str(self.store),
            "--id",
            item["id"],
            "--result",
            "good",
            "--user-answer",
            "src/cli.ts",
        )["item"]
        self.assertEqual(good["box"], 1)
        self.assertGreater(
            datetime.fromisoformat(good["due_at"].replace("Z", "+00:00")),
            datetime.now(timezone.utc),
        )

        again = self.run_cli(
            "review",
            "--store",
            str(self.store),
            "--id",
            item["id"],
            "--result",
            "again",
            "--user-answer",
            "src/main.ts",
        )["item"]
        self.assertEqual(again["box"], 0)
        self.assertEqual(again["misses"], 1)

    def test_update_requeues_and_retire_removes_item_from_due(self) -> None:
        item = self.add_item()
        updated = self.run_cli(
            "update",
            "--store",
            str(self.store),
            "--id",
            item["id"],
            "--answer",
            "src/command.ts",
            "--requeue",
        )["item"]
        self.assertEqual(updated["answer"], "src/command.ts")
        self.assertEqual(updated["box"], 0)

        self.run_cli(
            "retire",
            "--store",
            str(self.store),
            "--id",
            item["id"],
            "--reason",
            "CLI was removed.",
        )
        due = self.run_cli("due", "--store", str(self.store), "--limit", "3")
        self.assertEqual(due, [])

    def test_legacy_item_is_migrated(self) -> None:
        self.store.mkdir(parents=True)
        legacy = {
            "items": [
                {
                    "id": "q_legacy",
                    "front": "Which file defines the CLI?",
                    "back": "src/cli.ts",
                    "source": "package.json",
                    "created_at": "2026-01-01T00:00:00Z",
                    "due_at": "2026-01-01T00:00:00Z",
                    "interval_days": 3,
                    "reviews": 2,
                    "lapses": 1,
                }
            ]
        }
        (self.store / "items.json").write_text(json.dumps(legacy))
        context = self.run_cli("context", "--store", str(self.store), "--limit", "3")
        migrated = context["due"][0]
        self.assertEqual(migrated["prompt"], "Which file defines the CLI?")
        self.assertEqual(migrated["answer"], "src/cli.ts")
        self.assertEqual(migrated["misses"], 1)
        self.assertEqual(migrated["box"], 2)


if __name__ == "__main__":
    unittest.main()
