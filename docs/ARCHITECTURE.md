# ForgeCode Architecture

## Execution flow

1. The CLI validates the target repository.
2. Repository analysis detects languages, manifests, source files, and test runners.
3. Architecture and repository agents prepare bounded source context.
4. The coding agent calls a configured OpenAI-compatible model.
5. The returned unified diff passes `git apply --check`.
6. With approval, the diff is applied to a clean repository.
7. The testing agent runs the detected supported test command.
8. Review and debugging agents summarize the diff and failure output.
9. JSONL history and a Markdown development status report are updated.

## Main modules

- `repository.py`: read-only project discovery.
- `gitops.py`: scoped Git operations and patch validation.
- `model.py`: provider-independent HTTP model boundary.
- `config.py`: provider and environment configuration.
- Retry and provider-fallback behavior is composed in `cli.py`.
- `ui.py` provides a loopback-only browser interface using the Python standard library.
- `agents.py`: repository, architecture, coding, testing, debugging, review, and documentation agents.
- `history.py`: append-only development events.
- `cli.py`: command-line composition and safety gates.

## Safety boundaries

The CLI does not execute model-generated shell commands. It executes only a test
command selected from known project manifests. Git operations use argument arrays
without a shell. Patch application requires a clean repository and explicit approval.
