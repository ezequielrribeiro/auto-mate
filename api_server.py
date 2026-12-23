import os
import sys

# Shim de desenvolvimento: com o repositório clonado o pacote vive em src/.
_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if os.path.isdir(_SRC):
    sys.path.insert(0, _SRC)

import argparse
import contextlib
import io
import json
import secrets
import signal
import subprocess
import threading
from typing import Optional

import uvicorn
from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from automate.factory import build_executor
from automate.output import strip_markup

# Token opcional (Bearer). Obrigatório quando o bind não é loopback.
API_TOKEN_ENV = "AUTOMATE_API_TOKEN"
MAX_TIMEOUT_SECONDS = 3600.0

app = FastAPI(
    title="Auto-Mate API",
    description="Executa comandos do framework Auto-Mate CLI via REST",
    version="1.1.0",
)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class ExecuteRequest(BaseModel):
    command: str
    timeout: Optional[float] = None


class CommandOut(BaseModel):
    name: str
    description: str


class CommandDetail(CommandOut):
    help_text: str


class ExecuteResponse(BaseModel):
    success: bool
    output: str
    data: Optional[dict] = None
    error: Optional[str] = None


_EXEC_LOCK = threading.Lock()


class _TimeoutSentinel:
    pass


_TIMEOUT_SENTINEL = _TimeoutSentinel()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _available_commands() -> dict:
    executor = build_executor()
    return executor.registry.all()


def _error(status_code: int, message: str, data: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "error": message,
            "output": "",
            "data": data,
        },
    )


def _auth_error(authorization: Optional[str]) -> Optional[str]:
    expected = os.environ.get(API_TOKEN_ENV, "").strip()
    if not expected:
        return None
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token.strip(), expected):
        return f"token ausente ou inválido (use Authorization: Bearer <{API_TOKEN_ENV}>)"
    return None


def _check_policy(command_line: str) -> tuple[bool, str, Optional[dict]]:
    """Aplica a mesma política global do MCP (read/write/destructive/denied)."""
    from automate.mcp import policy
    from automate.packs.config import load_config
    from automate.parser import CommandParser

    name, args = CommandParser.parse(command_line)
    if not name:
        return False, "comando vazio", None
    name = "/" + name.lstrip("/").lower()
    config = load_config()
    settings = policy.settings(config)
    decision = policy.classify(name, args, config)
    meta = {"command": name, "intent": decision.intent}
    if not settings["enabled"]:
        return False, "servidor desabilitado em mcp.enabled=false", meta
    if decision.intent == "denied":
        return False, f"comando negado: {name} ({decision.reason})", meta
    if decision.intent == "destructive" and not settings["allow_destructive"]:
        return (
            False,
            "comando destrutivo bloqueado (habilite mcp.allow_destructive)",
            meta,
        )
    if decision.intent in ("write", "destructive") and not settings["allow_write"]:
        return False, "comando de escrita bloqueado (habilite mcp.allow_write)", meta
    denied = policy.deny_reason(command_line, config)
    if denied:
        return False, f"comando negado: {denied}", meta
    return True, "", meta


def _kill_process_tree(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        process.kill()
    except OSError:
        pass


def _execute_subprocess(command_line: str, timeout: Optional[float]):
    """Executa o comando num processo filho e mata a árvore no timeout."""
    worker = [sys.executable, os.path.abspath(__file__), "--worker-execute"]
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env["AUTOMATE_NO_CLIPBOARD"] = "1"
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(
        worker,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        **kwargs,
    )
    payload = json.dumps({"command": command_line})
    try:
        stdout, stderr = process.communicate(payload, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(process)
        try:
            process.communicate(timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass
        return _TIMEOUT_SENTINEL, None
    if process.returncode != 0:
        detail = (stderr or stdout or f"exit {process.returncode}").strip()[-800:]
        return None, detail
    try:
        return None, json.loads(stdout)
    except ValueError:
        return None, f"resposta inválida do worker: {stdout[-300:]}"


def _worker_main() -> int:
    """Modo interno: executa um comando e devolve JSON por stdout."""
    from fastapi.encoders import jsonable_encoder

    request = json.loads(sys.stdin.read() or "{}")
    command_line = str(request.get("command") or "")
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        executor = build_executor()
        output = executor.execute(command_line)
        success, data = executor.last_result
    payload = {
        "success": success,
        "output": output,
        "data": jsonable_encoder(data),
    }
    try:
        text = json.dumps(payload, ensure_ascii=False)
    except TypeError:
        text = json.dumps(payload, ensure_ascii=False, default=str)
    sys.stdout.write(text)
    sys.stdout.flush()
    return 0


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/commands", response_model=list[CommandOut])
def list_commands():
    commands = _available_commands()
    return [
        CommandOut(name=name, description=cmd.description)
        for name, cmd in sorted(commands.items())
    ]


@app.get("/commands/{name}", response_model=CommandDetail)
def command_detail(name: str):
    if not name.startswith("/"):
        name = f"/{name}"

    commands = _available_commands()
    cmd = commands.get(name)
    if cmd is None:
        return _error(404, f"comando não encontrado: {name}")

    return CommandDetail(
        name=name,
        description=cmd.description,
        help_text=cmd.get_usage(),
    )


@app.post("/execute")
def execute(req: ExecuteRequest, authorization: Optional[str] = Header(default=None)):
    auth_problem = _auth_error(authorization)
    if auth_problem:
        return _error(401, auth_problem)

    command_line = req.command.strip()
    if not command_line:
        return _error(400, "comando vazio")

    allowed, reason, meta = _check_policy(command_line)
    if not allowed:
        return _error(403, reason, meta)

    timeout = req.timeout
    if timeout is not None:
        if timeout <= 0:
            return _error(400, "timeout deve ser maior que zero")
        timeout = min(float(timeout), MAX_TIMEOUT_SECONDS)

    with _EXEC_LOCK:
        timed_out, worker_result = _execute_subprocess(command_line, timeout)

    if timed_out is _TIMEOUT_SENTINEL:
        return _error(408, f"timeout após {timeout:g}s")
    if not isinstance(worker_result, dict):
        return _error(500, f"falha ao executar comando: {worker_result}")

    result = strip_markup(str(worker_result.get("output") or ""))
    success = worker_result.get("success")
    data = worker_result.get("data")

    if success is False and isinstance(data, dict) and data.get("error") == "comando não encontrado":
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": data["error"],
                "output": result,
                "data": data,
            },
        )

    return {
        "success": success,
        "output": result,
        "data": data,
        "error": data.get("error") if isinstance(data, dict) else None,
    }


# ---------------------------------------------------------------------------
# CLI entry
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Auto-Mate REST API")
    parser.add_argument("--host", default="127.0.0.1", help="Host de bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8767, help="Porta (default: 8767)")
    parser.add_argument("--reload", action="store_true", help="Habilita hot-reload do uvicorn")
    args = parser.parse_args()

    loopback = args.host in ("127.0.0.1", "localhost", "::1")
    if not loopback and not os.environ.get(API_TOKEN_ENV, "").strip():
        parser.error(
            f"--host fora do loopback ({args.host}) exige {API_TOKEN_ENV} definido"
        )

    uvicorn.run("api_server:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    if "--worker-execute" in sys.argv[1:]:
        raise SystemExit(_worker_main())
    main()
