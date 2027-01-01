from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def run_git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    if not repo.exists():
        raise GitError(f"Repository does not exist: {repo}")
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if check and result.returncode != 0:
        raise GitError(result.stderr.strip() or result.stdout.strip())
    return result


def is_git_repository(repo: Path) -> bool:
    if not repo.is_dir():
        return False
    result = run_git(repo, "rev-parse", "--is-inside-work-tree", check=False)
    return result.returncode == 0


def ensure_clean_for_changes(repo: Path) -> None:
    if not is_git_repository(repo):
        raise GitError("The target is not a Git repository")
    status = run_git(repo, "status", "--porcelain").stdout
    if status.strip():
        raise GitError(
            "Repository has existing changes. Commit or stash them, or use a clean worktree."
        )


def create_branch(repo: Path, branch: str) -> str:
    if not branch or "/" in branch and branch.startswith("/"):
        raise GitError("Invalid branch name")
    run_git(repo, "switch", "-c", branch)
    return branch


def create_worktree(repo: Path, path: Path, branch: str) -> str:
    if not branch:
        raise GitError("Branch name is required")
    path.parent.mkdir(parents=True, exist_ok=True)
    run_git(repo, "worktree", "add", "-b", branch, str(path))
    return str(path)


def status(repo: Path) -> dict:
    current = run_git(repo, "branch", "--show-current").stdout.strip()
    porcelain = run_git(repo, "status", "--porcelain").stdout
    return {
        "branch": current,
        "clean": not bool(porcelain.strip()),
        "changes": porcelain.splitlines(),
    }


def diff(repo: Path, stat: bool = False) -> str:
    args = ["diff", "--stat"] if stat else ["diff"]
    return run_git(repo, *args).stdout


def apply_patch(repo: Path, patch: str) -> None:
    ensure_clean_for_changes(repo)
    if not patch.strip():
        raise GitError("The model returned an empty patch")
    check = subprocess.run(
        ["git", "-C", str(repo), "apply", "--check", "-"],
        input=patch,
        text=True,
        capture_output=True,
        check=False,
    )
    if check.returncode != 0:
        raise GitError(check.stderr.strip() or "Patch failed compatibility check")
    applied = subprocess.run(
        ["git", "-C", str(repo), "apply", "-"],
        input=patch,
        text=True,
        capture_output=True,
        check=False,
    )
    if applied.returncode != 0:
        raise GitError(applied.stderr.strip() or "Patch could not be applied")
