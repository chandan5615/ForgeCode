# ForgeCode

ForgeCode is a local-first, provider-independent CLI for inspecting repositories,
planning development tasks, and generating tested code changes.

> **Project status:** Alpha. Review all proposed changes before using ForgeCode
> on important repositories. See [SECURITY.md](SECURITY.md) for safe-use guidance.

## GitHub setup

To try a GitHub-hosted copy locally:

```bash
git clone https://github.com/<OWNER>/ForgeCode.git
cd ForgeCode
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --editable .
forgecode doctor
forgecode ui
```

The GitHub URL above is a template; substitute the repository owner's account.
The project currently has no selected license. Choose and add a license before
redistributing or publishing a release.

## Requirements

- Python 3.10+
- Git

## Quick start

From the ForgeCode repository, run the CLI directly without installation:

```bash
PYTHONPATH=src python3 -m forgecode inspect /path/to/target/repository
PYTHONPATH=src python3 -m forgecode plan /path/to/target/repository \
  "Add input validation"
PYTHONPATH=src python3 -m forgecode run --dry-run \
  /path/to/target/repository "Fix the failing parser test"
```

For a shorter command, make the launcher executable once and use `./forgecode`:

```bash
chmod +x forgecode
./forgecode inspect /path/to/target/repository
```

## Installed command

After installing into a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
forgecode --help
```

## Configuration

ForgeCode supports hosted paid providers, free-tier providers, and local providers.
List every registered provider:

```bash
forgecode providers
```

Configure a provider with environment variables:

```bash
export FORGECODE_PROVIDER="openai"      # or anthropic, google, groq, ollama, ...
export FORGECODE_API_KEY="your-key"
export FORGECODE_MODEL="your-model"
```

For a local Ollama or LM Studio provider, no API key is required:

```bash
export FORGECODE_PROVIDER="ollama"
export FORGECODE_MODEL="qwen2.5-coder"
./forgecode run --provider ollama --approve . "Improve the parser"

export FORGECODE_PROVIDER="lmstudio"
export FORGECODE_API_BASE="http://localhost:1234/v1"
export FORGECODE_MODEL="local-model"
```

Custom OpenAI-compatible servers:

```bash
export FORGECODE_PROVIDER="custom"
export FORGECODE_API_BASE="https://your-provider.example/v1"
export FORGECODE_API_KEY="optional"
export FORGECODE_MODEL="your-model"
```

Registered providers include OpenAI, Anthropic, Google Gemini, OpenRouter,
Groq, Mistral, DeepSeek, xAI, Together, Fireworks, Cohere, Hugging Face,
Azure OpenAI, Perplexity, GitHub Models, Cerebras, SambaNova, Replicate,
Ollama, LM Studio, and custom OpenAI-compatible endpoints. Free availability
and limits are controlled by each provider and may change.

## Commands

```bash
forgecode setup
forgecode doctor
forgecode inspect /path/to/repository
forgecode plan /path/to/repository "Add input validation"
forgecode run /path/to/repository "Fix the failing parser test"
forgecode diff /path/to/repository
forgecode status /path/to/repository
forgecode branch /path/to/repository feature/name
forgecode worktree /path/to/repository /tmp/forgecode-worktree feature/name
forgecode history /path/to/repository
```

## Browser interface

Start the local-only browser UI:

```bash
forgecode ui
```

Open `http://127.0.0.1:8765`. The interface supports repository inspection,
implementation planning, dry runs, provider/model selection, and explicit approval
before any patch is applied. It refuses to bind outside loopback.

Use `forgecode run --dry-run` to inspect the plan and repository context without
calling a model or modifying files.

To generate and apply a patch:

```bash
forgecode run --approve /path/to/repository "Fix the failing parser test"
```

## Resilient model execution

Configure retries and fallback providers for production workflows:

```bash
export FORGECODE_TIMEOUT="180"
export FORGECODE_RETRIES="3"

forgecode run --approve \
  --provider openai \
  --fallback "anthropic,google,groq,ollama" \
  /path/to/repository "Fix the failing parser test"
```

ForgeCode retries the first provider, then tries each fallback provider in order.
The coding agent also strips Markdown fences, extracts JSON objects, and validates
that returned patches are unified Git diffs before any repository change is applied.

`--approve` is required for each patch-applying run. The repository must also
have no uncommitted changes. For an existing dirty repository, create an isolated
worktree first:

```bash
forgecode worktree /path/to/repository \
  /tmp/forgecode-worktree feature/parser-fix
```

## Safety

- Repository operations are limited to Git and detected test runners.
- `run` applies only patches returned by the model, using `git apply`.
- `run` does not silently overwrite existing changes.
- Destructive operations are not exposed as convenience commands.
- Development history is stored in `.forgecode/history.jsonl`.

## Contributing and support

See [CONTRIBUTING.md](CONTRIBUTING.md) to set up a development environment and run
checks. Use the GitHub issue templates for bugs and feature requests. Security
issues should be reported privately as described in [SECURITY.md](SECURITY.md).
