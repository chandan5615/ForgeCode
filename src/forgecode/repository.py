from __future__ import annotations

from pathlib import Path
from typing import Iterable
import json


LANGUAGE_BY_SUFFIX = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java",
    ".go": "Go", ".rs": "Rust", ".c": "C", ".h": "C",
    ".cpp": "C++", ".cs": "C#", ".php": "PHP", ".rb": "Ruby",
    ".kt": "Kotlin", ".swift": "Swift", ".html": "HTML",
    ".css": "CSS", ".scss": "CSS", ".md": "Markdown",
}

EXCLUDED_DIRECTORIES = {
    ".git", ".forgecode", "node_modules", "venv", ".venv",
    "dist", "build", "__pycache__", "target", ".idea", ".vscode",
}


def iter_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        yield path


def detect_languages(root: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in iter_files(root):
        language = LANGUAGE_BY_SUFFIX.get(path.suffix.lower())
        if language:
            counts[language] = counts.get(language, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def detect_manifest(root: Path) -> dict[str, str]:
    manifests = {}
    names = [
        "pyproject.toml", "requirements.txt", "setup.cfg", "setup.py",
        "package.json", "Cargo.toml", "go.mod", "pom.xml",
        "build.gradle", "build.gradle.kts", "composer.json",
        "Gemfile", "mix.exs", "*.csproj",
    ]
    for name in names:
        for path in root.glob(name):
            manifests[name] = str(path.relative_to(root))
    return manifests


def detect_test_command(root: Path) -> list[str] | None:
    if (root / "pyproject.toml").exists():
        text = (root / "pyproject.toml").read_text(errors="replace")
        if "[tool.pytest" in text:
            return ["python3", "-m", "pytest"]
        if "test" in text.lower():
            return ["python3", "-m", "unittest", "discover"]
    if (root / "tests").is_dir():
        return ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]
    if (root / "pytest.ini").exists():
        return ["python3", "-m", "pytest"]
    if (root / "package.json").exists():
        try:
            package = json.loads((root / "package.json").read_text(errors="replace"))
            scripts = package.get("scripts", {})
            if "test" in scripts:
                if (root / "package-lock.json").exists():
                    return ["npm", "test", "--", "--runInBand"]
                return ["npm", "test"]
        except json.JSONDecodeError:
            pass
    if (root / "Cargo.toml").exists():
        return ["cargo", "test"]
    if (root / "go.mod").exists():
        return ["go", "test", "./..."]
    if (root / "pom.xml").exists():
        return ["mvn", "test"]
    if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
        return ["gradle", "test"]
    return None


def top_level(root: Path) -> list[str]:
    entries = []
    for path in sorted(root.iterdir(), key=lambda item: item.name):
        if path.name in EXCLUDED_DIRECTORIES or path.name.startswith("."):
            continue
        entries.append(path.name + ("/" if path.is_dir() else ""))
    return entries


def inspect_repository(root: Path) -> dict:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"Directory does not exist: {root}")
    files = list(iter_files(root))
    return {
        "root": str(root),
        "languages": detect_languages(root),
        "manifests": detect_manifest(root),
        "top_level": top_level(root),
        "file_count": len(files),
        "test_command": detect_test_command(root),
    }


def architecture_mermaid(summary: dict) -> str:
    lines = ["flowchart TD", '  root["Repository"]']
    for language in summary["languages"]:
        node = language.lower().replace(" ", "_").replace("+", "plus").replace("#", "sharp")
        lines.append(f'  root --> {node}["{language}"]')
    for manifest in summary["manifests"]:
        safe = manifest.replace("/", "_").replace(".", "_")
        lines.append(f'  root --> {safe}["{manifest}"]')
    return "\n".join(lines)
