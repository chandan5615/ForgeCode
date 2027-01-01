from __future__ import annotations

import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .gitops import is_git_repository, status
from .history import read_history
from .model import provider_presets
from .repository import inspect_repository
from .cli import plan_task


PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>ForgeCode</title>
  <style>
    :root { color-scheme: dark; --bg:#111827; --panel:#1f2937; --line:#374151; --text:#f9fafb; --muted:#9ca3af; --accent:#22c55e; }
    * { box-sizing:border-box }
    body { margin:0; background:var(--bg); color:var(--text); font:15px/1.45 system-ui,sans-serif }
    main { max-width:1100px; margin:auto; padding:24px }
    h1 { margin:0 0 4px } h2 { font-size:17px }
    .muted { color:var(--muted) }
    .grid { display:grid; grid-template-columns:1fr 1fr; gap:16px }
    .panel { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:16px }
    label { display:block; margin:10px 0 5px }
    input,select,textarea,button { width:100%; border-radius:8px; border:1px solid var(--line); padding:10px; background:#111827; color:var(--text); font:inherit }
    textarea { min-height:100px; resize:vertical }
    button { width:auto; cursor:pointer; margin-top:12px; margin-right:8px }
    button.primary { background:var(--accent); border-color:var(--accent); color:#052e16; font-weight:700 }
    button:disabled { opacity:.55; cursor:not-allowed }
    pre { white-space:pre-wrap; max-height:420px; overflow:auto; background:#0b1020; border:1px solid var(--line); border-radius:8px; padding:12px }
    @media(max-width:760px){ .grid{grid-template-columns:1fr} }
  </style>
</head>
<body>
<main>
  <h1>ForgeCode</h1>
  <p class="muted">Local software engineering workspace</p>
  <div class="grid">
    <section class="panel">
      <h2>Repository task</h2>
      <label for="repo">Repository path</label>
      <input id="repo" value="/home/chandan/Desktop/exp/GitProjects/ForgeCode">
      <label for="task">Development task</label>
      <textarea id="task" placeholder="Describe the change you want"></textarea>
      <label for="provider">Provider</label>
      <select id="provider"></select>
      <label for="model">Model</label>
      <input id="model" placeholder="Provider model name">
      <label for="apiKey">API key (kept only in this browser request)</label>
      <input id="apiKey" type="password" autocomplete="off">
      <button id="inspect">Inspect</button>
      <button id="plan">Plan</button>
      <button id="dry">Dry run</button>
      <button id="run" class="primary">Approve & run</button>
    </section>
    <section class="panel">
      <h2>Result</h2>
      <pre id="result">Choose a repository and task.</pre>
    </section>
  </div>
</main>
<script>
const result = document.querySelector('#result');
async function api(path, body) {
  const options = body ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)} : {};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}
function show(value) { result.textContent = typeof value === 'string' ? value : JSON.stringify(value,null,2); }
async function loadProviders() {
  const data = await api('/api/providers');
  const select = document.querySelector('#provider');
  Object.entries(data).forEach(([id,p]) => select.add(new Option(`${p.name} — ${p.cost}`, id)));
}
function payload() {
  return {repo:document.querySelector('#repo').value, task:document.querySelector('#task').value,
    provider:document.querySelector('#provider').value, model:document.querySelector('#model').value,
    apiKey:document.querySelector('#apiKey').value};
}
document.querySelector('#inspect').onclick = async()=>{try{show(await api('/api/inspect',payload()))}catch(e){show(e.message)}};
document.querySelector('#plan').onclick = async()=>{try{show(await api('/api/plan',payload()))}catch(e){show(e.message)}};
document.querySelector('#dry').onclick = async()=>{try{show(await api('/api/run',{...payload(),approve:false}))}catch(e){show(e.message)}};
document.querySelector('#run').onclick = async()=>{if(!confirm('Apply model-generated patch and run tests?')) return; try{show(await api('/api/run',{...payload(),approve:true}))}catch(e){show(e.message)}};
loadProviders().catch(e=>show(e.message));
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "ForgeCode/1.0"

    def _json(self, status: int, value: dict) -> None:
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            data = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/providers":
            value = {
                key: {"name": data["name"], "cost": data["cost"]}
                for key, data in sorted(provider_presets().items())
            }
            self._json(200, value)
            return
        self._json(404, {"error": "Not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            repo = Path(body.get("repo", "")).expanduser()
            if not repo.is_dir():
                return self._json(400, {"error": "Repository path does not exist"})
            if not is_git_repository(repo):
                return self._json(400, {"error": "Target is not a Git repository"})
            if path == "/api/inspect":
                return self._json(200, inspect_repository(repo))
            if path == "/api/plan":
                task = str(body.get("task", "")).strip()
                if not task:
                    return self._json(400, {"error": "A development task is required"})
                return self._json(200, plan_task(repo, task))
            if path == "/api/run":
                task = str(body.get("task", "")).strip()
                provider = str(body.get("provider", "")).strip()
                model = str(body.get("model", "")).strip()
                if not task:
                    return self._json(400, {"error": "A development task is required"})
                if not model:
                    return self._json(400, {"error": "A model name is required"})
                package_root = Path(__file__).resolve().parents[2]
                env = os.environ.copy()
                env["PYTHONPATH"] = str(package_root / "src")
                env["FORGECODE_PROVIDER"] = provider
                env["FORGECODE_MODEL"] = model
                if body.get("apiKey"):
                    env["FORGECODE_API_KEY"] = str(body["apiKey"])
                args = [
                    sys.executable, "-m", "forgecode", "run",
                    "--provider", provider,
                    str(repo), task,
                ]
                if body.get("approve"):
                    args.insert(4, "--approve")
                else:
                    args.insert(4, "--dry-run")
                result = subprocess.run(
                    args,
                    cwd=repo,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=300,
                    check=False,
                )
                return self._json(
                    200,
                    {
                        "exit_code": result.returncode,
                        "stdout": result.stdout,
                        "stderr": result.stderr,
                    },
                )
            self._json(404, {"error": "Not found"})
        except (json.JSONDecodeError, OSError, subprocess.TimeoutExpired) as exc:
            self._json(400, {"error": str(exc)})

    def log_message(self, format: str, *args) -> None:
        return


def serve(host: str = "127.0.0.1", port: int = 8765) -> int:
    if host != "127.0.0.1" and host != "localhost":
        print("Refusing to expose ForgeCode UI outside loopback.", file=sys.stderr)
        return 2
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"ForgeCode UI: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
