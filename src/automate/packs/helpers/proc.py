"""Processos externos compartilhados: PowerShell, Docker e execução capturada."""

from __future__ import annotations

import base64
import subprocess
import sys


def _as_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def ps_launch(
    command: str,
    *,
    no_exit: bool = True,
    width: int | None = None,
    height: int | None = None,
) -> bool:
    """Abre uma nova janela do PowerShell executando ``command``.

    ``width``/``height`` redimensionam a janela quando informados (usado pelo
    ``/task``). Só funciona no Windows; fora dele devolve ``False``.

    O script vai codificado (``-EncodedCommand``) e o processo é criado sem
    ``shell=True``: nenhum caractere de ``command`` é interpretado pelo cmd.
    """
    if sys.platform != "win32":
        print("[ERRO] janela do PowerShell exige Windows")
        return False

    resize = ""
    w, h = _as_int(width), _as_int(height)
    if w > 0 and h > 0:
        resize = (
            f"$size = New-Object System.Management.Automation.Host.Size({w},{h}); "
            "$host.UI.RawUI.WindowSize = $size; "
            "$host.UI.RawUI.BufferSize = $size; "
        )

    script = f"{resize}{command}"
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    argv = ["powershell", "-NoProfile"]
    if no_exit:
        argv.append("-NoExit")
    argv += ["-EncodedCommand", encoded]
    try:
        subprocess.Popen(
            argv,
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )
        return True
    except Exception as exc:  # noqa: BLE001 - o host decide como reportar
        print(f"[ERRO] Falha ao executar comando: {exc}")
        return False


def run_capture(command, *, shell: bool = False, cwd: str | None = None) -> subprocess.CompletedProcess:
    """Executa e captura stdout/stderr em UTF-8 (substituindo bytes inválidos)."""
    return subprocess.run(
        command,
        shell=shell,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def combine_output(result: subprocess.CompletedProcess) -> str:
    """Junta stdout e stderr não vazios, preservando a ordem."""
    stdout = (result.stdout or "").strip()
    stderr = (result.stderr or "").strip()
    if stdout and stderr:
        return f"{stdout}\n{stderr}"
    return stdout or stderr


def docker_state(container: str) -> tuple[str | None, str | None]:
    """Estado do container: ``("true"|"false", None)`` ou ``(None, erro)``."""
    try:
        result = run_capture(
            ["docker", "inspect", "--format", "{{.State.Running}}", container]
        )
    except FileNotFoundError:
        return None, "executavel 'docker' nao encontrado no PATH"
    except Exception as exc:  # noqa: BLE001 - mensagem estável para o usuário
        return None, f"falha ao consultar o container: {exc}"

    if result.returncode != 0:
        return None, f"container '{container}' nao encontrado"

    return (result.stdout or "").strip().lower(), None


def docker_exists(container: str) -> tuple[bool, str | None]:
    """``(existe, erro)``; erro só quando o Docker em si está indisponível."""
    state, error = docker_state(container)
    if error:
        return False, error
    return state is not None, None


def docker_exec(container: str, command: str) -> subprocess.CompletedProcess:
    """``docker exec <container> sh -c <command>``, com saída capturada."""
    return run_capture(["docker", "exec", container, "sh", "-c", command])
