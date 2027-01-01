import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from forgecode.cli import plan_task
from forgecode.gitops import GitError, apply_patch, status
from forgecode.history import read_history, record
from forgecode.agents import parse_coding_response
from forgecode.cli import main
from forgecode.ui import PAGE
from forgecode.config import ModelConfig
from forgecode.model import (
    AnthropicModel,
    GoogleModel,
    OpenAICompatibleModel,
    create_model,
    provider_presets,
)
from forgecode.repository import inspect_repository


class ForgeCodeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args],
            capture_output=True,
            text=True,
            check=True,
        )

    def init_repo(self):
        self.git("init")
        self.git("config", "user.email", "forgecode@example.invalid")
        self.git("config", "user.name", "ForgeCode Test")

    def test_inspect_repository_detects_python_and_pytest(self):
        (self.repo / "src").mkdir()
        (self.repo / "src" / "main.py").write_text("print('ok')\n")
        (self.repo / "pyproject.toml").write_text(
            '[tool.pytest.ini_options]\n testpaths = ["tests"]\n'
        )
        (self.repo / "tests").mkdir()

        summary = inspect_repository(self.repo)

        self.assertEqual(summary["languages"]["Python"], 1)
        self.assertIn("pyproject.toml", summary["manifests"])
        self.assertEqual(summary["test_command"], ["python3", "-m", "pytest"])

    def test_history_round_trip(self):
        record(self.repo, {"type": "plan", "task": "Test task"})
        records = read_history(self.repo)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["task"], "Test task")
        self.assertIn("timestamp", records[0])

    def test_existing_changes_block_patch_application(self):
        self.init_repo()
        sample = self.repo / "sample.txt"
        sample.write_text("original\n")
        self.git("add", "sample.txt")
        self.git("commit", "-m", "Initial")
        sample.write_text("changed\n")

        with self.assertRaisesRegex(GitError, "existing changes"):
            apply_patch(self.repo, "diff --git a/nope b/nope\n")

    def test_plan_task_contains_acceptance_steps(self):
        (self.repo / "README.md").write_text("# Example\n")

        plan = plan_task(self.repo, "Add documentation")

        self.assertEqual(plan["task"], "Add documentation")
        self.assertIn("Implement the requested behavior", plan["objectives"])

    def test_tests_directory_enables_unittest_discovery(self):
        (self.repo / "tests").mkdir()

        summary = inspect_repository(self.repo)

        self.assertEqual(
            summary["test_command"],
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
        )

    def test_provider_registry_contains_free_local_and_paid_options(self):
        providers = provider_presets()

        self.assertIn("ollama", providers)
        self.assertIn("openai", providers)
        self.assertIn("anthropic", providers)
        self.assertIn("google", providers)
        self.assertIn("openrouter", providers)

    def test_provider_factory_builds_supported_adapters(self):
        openai = create_model(
            ModelConfig("openai", None, "test-key", "gpt-test")
        )
        anthropic = create_model(
            ModelConfig("anthropic", None, "test-key", "claude-test")
        )
        google = create_model(
            ModelConfig("google", None, "test-key", "gemini-test")
        )
        ollama = create_model(
            ModelConfig("ollama", "http://localhost:11434/v1", None, "qwen-test")
        )

        self.assertIsInstance(openai, OpenAICompatibleModel)
        self.assertIsInstance(anthropic, AnthropicModel)
        self.assertIsInstance(google, GoogleModel)
        self.assertIsInstance(ollama, OpenAICompatibleModel)

    def test_coding_response_accepts_markdown_fence_and_validates_diff(self):
        response = '''```json
{"summary":"Add parser validation","patch":"diff --git a/a.txt b/a.txt\\n--- a/a.txt\\n+++ b/a.txt","tests":["python3 -m unittest"]}
```'''

        payload = parse_coding_response(response)

        self.assertEqual(payload["summary"], "Add parser validation")
        self.assertIn("diff --git", payload["patch"])

    def test_browser_ui_contains_user_workflow_controls(self):
        self.assertIn("Repository task", PAGE)
        self.assertIn("Approve & run", PAGE)
        self.assertIn("Dry run", PAGE)

    def test_cli_with_no_arguments_prints_help(self):
        self.assertEqual(main([]), 0)


if __name__ == "__main__":
    unittest.main()
