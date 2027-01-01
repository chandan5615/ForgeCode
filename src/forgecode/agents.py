from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .gitops import GitError, diff, ensure_clean_for_changes
from .model import ModelError
from .repository import inspect_repository, iter_files


@dataclass
class AgentResult:
    name: str
    status: str
    summary: str
    details: dict | None = None


def parse_coding_response(response: str) -> dict:
    text = response.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline >= 0:
            text = text[first_newline + 1:]
        if text.endswith("```"):
            text = text[:-3].rstrip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise json.JSONDecodeError("No JSON object found", text, 0)
    payload = json.loads(text[start:end + 1])
    patch = payload.get("patch")
    if not isinstance(patch, str):
        raise ValueError("The patch field must be a string")
    if patch.strip() and "diff --git " not in patch:
        raise ValueError("The patch must be a unified git diff")
    if not isinstance(payload.get("summary", ""), str):
        raise ValueError("The summary field must be a string")
    if not isinstance(payload.get("tests", []), list):
        raise ValueError("The tests field must be an array")
    return payload


def relevant_context(repo: Path, task: str, limit: int = 30_000) -> str:
    words = {
        word.lower()
        for word in re.findall(r"[A-Za-z][A-Za-z0-9_./-]{2,}", task)
        if word.lower() not in {"the", "and", "for", "with", "add", "fix", "implement"}
    }
    ranked: list[tuple[int, Path]] = []
    for path in iter_files(repo):
        try:
            text = path.read_text(errors="replace")
        except OSError:
            continue
        score = sum(word in path.name.lower() or word in text.lower() for word in words)
        if score:
            ranked.append((score, path))
    ranked.sort(key=lambda item: (-item[0], str(item[1])))
    selected = [path for _, path in ranked[:30]]
    if not selected:
        selected = [
            path for path in iter_files(repo)
            if path.suffix.lower() in {".py", ".js", ".ts", ".tsx", ".go", ".rs", ".java"}
        ][:20]

    chunks = []
    remaining = limit
    for path in selected:
        try:
            text = path.read_text(errors="replace")
        except OSError:
            continue
        chunk = f"\n--- {path.relative_to(repo)} ---\n{text[:8000]}"
        chunks.append(chunk[:remaining])
        remaining -= len(chunk)
        if remaining <= 0:
            break
    return "".join(chunks)


class RepositoryUnderstandingAgent:
    def run(self, repo: Path) -> AgentResult:
        summary = inspect_repository(repo)
        return AgentResult("repository-understanding", "implemented", "Repository inspected", summary)


class ArchitectureAgent:
    def run(self, repo: Path, task: str) -> AgentResult:
        summary = inspect_repository(repo)
        return AgentResult(
            "architecture",
            "implemented",
            "Architecture context prepared",
            {
                "task": task,
                "languages": summary["languages"],
                "manifests": summary["manifests"],
                "top_level": summary["top_level"],
            },
        )


class CodingAgent:
    def __init__(self, model) -> None:
        self.model = model

    def run(self, repo: Path, task: str, summary: dict) -> AgentResult:
        context = relevant_context(repo, task)
        system = (
            "You are a senior software engineer. Modify only the repository described "
            "by the task. Return valid JSON with exactly these keys: summary, patch, "
            "tests. summary describes the change. patch is a complete unified diff "
            "applicable with git apply. tests is an array of test commands. Do not "
            "include markdown fences or prose outside JSON."
        )
        user = (
            f"Repository summary:\n{json.dumps(summary, ensure_ascii=False, indent=2)}\n\n"
            f"Development task:\n{task}\n\n"
            f"Relevant source context:\n{context}\n"
        )
        try:
            response = self.model.complete(system, [{"role": "user", "content": user}])
            payload = parse_coding_response(response)
            patch = payload["patch"]
            if not isinstance(patch, str) or not isinstance(payload.get("tests", []), list):
                raise ValueError("Invalid model output types")
        except json.JSONDecodeError as exc:
            raise ModelError(f"Model did not return valid JSON: {exc}") from exc
        except (KeyError, ValueError, TypeError) as exc:
            raise ModelError(f"Model returned an incomplete coding response: {exc}") from exc
        return AgentResult(
            "coding",
            "implemented",
            str(payload.get("summary", "Code patch generated")),
            {"patch": patch, "tests": payload.get("tests", [])},
        )


class TestingAgent:
    def run(self, repo: Path, test_command: list[str] | None) -> AgentResult:
        if not test_command:
            return AgentResult("testing", "blocked", "No supported test runner detected")
        try:
            result = subprocess.run(
                test_command,
                cwd=repo,
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return AgentResult("testing", "blocked", f"Could not run tests: {exc}")
        status = "verified" if result.returncode == 0 else "failed"
        return AgentResult(
            "testing",
            status,
            f"Test command exited with {result.returncode}",
            {
                "command": test_command,
                "exit_code": result.returncode,
                "stdout": result.stdout[-20_000:],
                "stderr": result.stderr[-20_000:],
            },
        )


class DebuggingAgent:
    def run(self, test_result: AgentResult) -> AgentResult:
        if test_result.status != "failed":
            return AgentResult("debugging", "not-required", "Tests did not require debugging")
        output = test_result.details or {}
        return AgentResult(
            "debugging",
            "implemented",
            "Test failure context captured for review",
            {
                "stdout": output.get("stdout", ""),
                "stderr": output.get("stderr", ""),
            },
        )


class CodeReviewAgent:
    def run(self, repo: Path) -> AgentResult:
        changes = diff(repo)
        suspicious = []
        for line in changes.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                if "TODO" in line or "FIXME" in line:
                    suspicious.append("Added TODO/FIXME marker")
        return AgentResult(
            "code-review",
            "implemented",
            "Diff inspected",
            {"diff": changes[-50_000:], "findings": suspicious},
        )


class DocumentationAgent:
    def run(self, repo: Path, task: str, results: list[AgentResult]) -> AgentResult:
        report = repo / "docs" / "DEVELOPMENT_STATUS.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Development Status",
            "",
            f"## Task: {task}",
            "",
            "| Agent | Status | Summary |",
            "|---|---|---|",
        ]
        for result in results:
            lines.append(
                f"| {result.name} | {result.status} | {result.summary.replace('|', '\\|')} |"
            )
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return AgentResult("documentation", "implemented", "Development status report updated")
