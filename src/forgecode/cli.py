from __future__ import annotations

import argparse
import getpass
import json
import shutil
import sys
from pathlib import Path

from .agents import (
    ArchitectureAgent,
    CodeReviewAgent,
    CodingAgent,
    DebuggingAgent,
    DocumentationAgent,
    RepositoryUnderstandingAgent,
    TestingAgent,
)
from .config import ModelConfig
from .gitops import (
    GitError,
    apply_patch,
    create_branch,
    create_worktree,
    diff,
    is_git_repository,
    status,
)
from .history import read_history, record
from .model import ModelError, RetryModel, create_model, provider_presets
from .repository import inspect_repository


def print_json(value: object) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forgecode",
        description="Autonomous software engineering agent",
    )
    subcommands = parser.add_subparsers(dest="command", required=False)

    inspect = subcommands.add_parser("inspect", help="Inspect a repository")
    inspect.add_argument("repository", type=Path)

    plan = subcommands.add_parser("plan", help="Create an implementation plan")
    plan.add_argument("repository", type=Path)
    plan.add_argument("task")

    run = subcommands.add_parser("run", help="Run the agent workflow")
    run.add_argument("repository", type=Path)
    run.add_argument("task")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze and plan without calling a model or modifying files",
    )
    run.add_argument(
        "--approve",
        action="store_true",
        help="Explicitly approve model patch generation and application",
    )
    run.add_argument(
        "--provider",
        help="LLM provider (for example openai, anthropic, google, groq, ollama)",
    )
    run.add_argument(
        "--fallback",
        help="Comma-separated fallback providers",
    )

    subcommands.add_parser("providers", help="List supported LLM providers")
    setup = subcommands.add_parser("setup", help="Interactive provider setup")
    setup.add_argument("--provider")
    setup.add_argument("--model")

    doctor = subcommands.add_parser("doctor", help="Check local ForgeCode configuration")
    doctor.add_argument("repository", nargs="?", type=Path)

    ui = subcommands.add_parser("ui", help="Start the local browser interface")
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8765)

    diff_parser = subcommands.add_parser("diff", help="Inspect repository diff")
    diff_parser.add_argument("repository", type=Path)
    diff_parser.add_argument("--stat", action="store_true")

    status_parser = subcommands.add_parser("status", help="Show Git status")
    status_parser.add_argument("repository", type=Path)

    branch = subcommands.add_parser("branch", help="Create a Git branch")
    branch.add_argument("repository", type=Path)
    branch.add_argument("name")

    worktree = subcommands.add_parser("worktree", help="Create an isolated Git worktree")
    worktree.add_argument("repository", type=Path)
    worktree.add_argument("path", type=Path)
    worktree.add_argument("branch")

    history = subcommands.add_parser("history", help="Show development history")
    history.add_argument("repository", type=Path)
    history.add_argument("--limit", type=int, default=50)

    return parser


def plan_task(repo: Path, task: str) -> dict:
    summary = inspect_repository(repo)
    return {
        "task": task,
        "objectives": [
            "Understand repository structure and architecture",
            "Identify relevant files and integration points",
            "Implement the requested behavior",
            "Run the supported test suite",
            "Review the resulting diff",
            "Update development status documentation",
        ],
        "repository": summary,
        "estimated_test_command": summary["test_command"],
    }


def run_task(
    repo: Path,
    task: str,
    approve: bool,
    dry_run: bool,
    provider: str | None = None,
    fallback: str | None = None,
) -> int:
    repo = repo.resolve()
    plan = plan_task(repo, task)
    print_json({"phase": "plan", **plan})

    if dry_run:
        record(repo, {"type": "plan", "task": task, "status": "dry-run"})
        return 0

    if not approve:
        record(repo, {"type": "run", "task": task, "status": "blocked", "reason": "approval required"})
        print("Blocked: pass --approve before model-generated patches may be applied.", file=sys.stderr)
        return 2

    config = ModelConfig.from_environment(provider)
    if not config.configured:
        record(repo, {"type": "run", "task": task, "status": "blocked", "reason": "model not configured"})
        print(
            "Blocked: configure FORGECODE_API_BASE and FORGECODE_MODEL.",
            file=sys.stderr,
        )
        return 2

    results = []
    repository_result = RepositoryUnderstandingAgent().run(repo)
    results.append(repository_result)
    architecture_result = ArchitectureAgent().run(repo, task)
    results.append(architecture_result)

    try:
        provider_names = [config.provider]
        if fallback:
            provider_names.extend(
                name.strip() for name in fallback.split(",") if name.strip()
            )
        coding_result = None
        coding_errors = []
        for provider_name in dict.fromkeys(provider_names):
            try:
                provider_config = ModelConfig.from_environment(provider_name)
                model = RetryModel(
                    create_model(provider_config),
                    retries=provider_config.retries,
                )
                coding_result = CodingAgent(model).run(
                    repo, task, repository_result.details or {}
                )
                break
            except (ModelError, OSError) as exc:
                coding_errors.append(f"{provider_name}: {exc}")
        if coding_result is None:
            raise ModelError("All configured providers failed; " + " | ".join(coding_errors))
        results.append(coding_result)
        patch = (coding_result.details or {}).get("patch", "")
        apply_patch(repo, patch)
        record(repo, {"type": "patch", "task": task, "status": "applied"})

        testing_result = TestingAgent().run(repo, plan["repository"]["test_command"])
        results.append(testing_result)
        debugging_result = DebuggingAgent().run(testing_result)
        results.append(debugging_result)
        review_result = CodeReviewAgent().run(repo)
        results.append(review_result)
        documentation_result = DocumentationAgent().run(repo, task, results)
        results.append(documentation_result)
    except (GitError, ModelError, OSError) as exc:
        blocked = type("BlockedResult", (), {})()
        print(f"Blocked: {exc}", file=sys.stderr)
        record(repo, {"type": "run", "task": task, "status": "blocked", "reason": str(exc)})
        return 2

    print_json(
        {
            "phase": "results",
            "results": [
                {
                    "name": result.name,
                    "status": result.status,
                    "summary": result.summary,
                }
                for result in results
            ],
        }
    )
    record(
        repo,
        {
            "type": "run",
            "task": task,
            "status": "completed",
            "test_status": testing_result.status,
        },
    )
    return 0 if testing_result.status != "failed" else 1


def setup_command(provider: str | None, model: str | None) -> int:
    presets = provider_presets()
    print("ForgeCode setup")
    print("Providers: " + ", ".join(sorted(presets)))
    selected = (provider or input("Provider [ollama]: ").strip() or "ollama").lower()
    if selected not in presets:
        print(f"Unknown provider: {selected}", file=sys.stderr)
        return 2
    selected_model = model or input("Model name: ").strip()
    if not selected_model:
        print("Model name is required.", file=sys.stderr)
        return 2
    print("\nAdd these variables to your shell:")
    print(f'export FORGECODE_PROVIDER="{selected}"')
    print(f'export FORGECODE_MODEL="{selected_model}"')
    preset = presets[selected]
    if preset["cost"] not in {"free / local"} and selected not in {"ollama", "lmstudio"}:
        api_key = getpass.getpass("API key (input hidden; press Enter to skip): ")
        if api_key:
            print('export FORGECODE_API_KEY="<from-your-secret-manager>"')
            print("# The API key was not written to disk.")
    if selected in {"custom", "azure"}:
        api_base = input("API base URL: ").strip()
        if api_base:
            print(f'export FORGECODE_API_BASE="{api_base}"')
    print("\nVerify with:")
    print("  forgecode doctor")
    return 0


def doctor_command(repo: Path | None) -> int:
    issues = []
    print("ForgeCode environment check")
    print(f"  Python: {sys.version.split()[0]}")
    print(f"  Git executable: {'found' if shutil.which('git') else 'missing'}")
    if not shutil.which("git"):
        issues.append("Git is not installed or not available on PATH")
    if repo:
        resolved = repo.resolve()
        print(f"  Repository: {resolved}")
        if not is_git_repository(resolved):
            issues.append("Target is not a Git repository")
    config = ModelConfig.from_environment()
    print(f"  Provider: {config.provider}")
    print(f"  Model: {config.model or 'not configured'}")
    print(f"  API key: {'configured' if config.api_key else 'not configured'}")
    if not config.configured:
        issues.append(
            "Run 'forgecode setup' or set FORGECODE_PROVIDER, "
            "FORGECODE_MODEL, and provider credentials"
        )
    if issues:
        print("\nIssues:")
        for issue in issues:
            print(f"  - {issue}")
        return 1
    print("\nEverything needed for a basic run is configured.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        build_parser().print_help()
        return 0
    if args.command == "providers":
        print_json(
            {
                provider: {
                    "name": details["name"],
                    "cost": details["cost"],
                }
                for provider, details in sorted(provider_presets().items())
            }
        )
        return 0
    if args.command == "setup":
        return setup_command(args.provider, args.model)
    if args.command == "doctor":
        return doctor_command(args.repository)
    if args.command == "ui":
        from .ui import serve
        return serve(args.host, args.port)
    repo = args.repository.resolve()
    try:
        if args.command == "inspect":
            print_json(inspect_repository(repo))
        elif args.command == "plan":
            print_json(plan_task(repo, args.task))
        elif args.command == "run":
            return run_task(
                repo,
                args.task,
                args.approve,
                args.dry_run,
                args.provider,
                args.fallback,
            )
        elif args.command == "diff":
            print(diff(repo, stat=args.stat), end="")
        elif args.command == "status":
            print_json(status(repo))
        elif args.command == "branch":
            print(create_branch(repo, args.name))
        elif args.command == "worktree":
            print(create_worktree(repo, args.path.resolve(), args.branch))
        elif args.command == "history":
            records = read_history(repo)[-args.limit :]
            print_json(records)
        return 0
    except (GitError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
