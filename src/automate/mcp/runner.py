"""Execução de comandos do CLI pelo servidor MCP.

O MCP conversa com o CLI por subprocesso: uma chamada nova por requisição
(isolamento de estado, stdout/stderr capturados) e o mesmo contrato do modo
não interativo de ``python -m automate``.
"""

from __future__ import annotations

import os
import subprocess
import sys

PYTHON = os.environ.get("AUTOMATE_PYTHON") or sys.executable
CLI_ARGS = ["-m", "automate"]
CLI = f"{PYTHON} -m automate"
# Raiz de trabalho: onde o usuário/projeto está. Em dev é a raiz do repo.
ROOT = os.path.abspath(os.environ.get("AUTOMATE_ROOT") or os.getcwd())
CWD = os.environ.get("AUTOMATE_CWD") or ROOT


def truncate(text: str, max_chars: int) -> str:
    """Corta o texto no orçamento, preferindo quebrar em linha."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    newline = cut.rfind("\n")
    if newline > max_chars * 0.8:
        cut = cut[:newline]
    remaining = len(text) - len(cut)
    return (
        cut
        + f"\n\n[truncado: {remaining} caractere(s); reduza com parâmetros "
        "específicos ou aumente mcp.max_chars]"
    )


def invoke(
    argv: list[str],
    *,
    timeout: float,
    max_chars: int,
    cwd: str | None = None,
    stdin_text: str | None = None,
) -> tuple[str, bool]:
    """Roda ``python -m automate <argv>`` e devolve ``(texto, is_error)``."""
    base = [PYTHON, *CLI_ARGS, *argv]
    environment = os.environ.copy()
    environment.setdefault("PYTHONIOENCODING", "utf-8")
    # MCP é integração com agente: nunca sobrescrever o clipboard do usuário.
    environment["AUTOMATE_NO_CLIPBOARD"] = "1"

    try:
        process = subprocess.run(
            base,
            cwd=cwd or CWD,
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=environment,
        )
    except subprocess.TimeoutExpired:
        return (
            f"timeout após {timeout:g}s ao executar `{' '.join(argv)}`; "
            "aumente mcp.timeout ou use parâmetros mais específicos.",
            True,
        )
    except OSError as exc:
        return f"falha ao executar o CLI ({PYTHON}): {exc}", True

    stdout = (process.stdout or "").strip()
    stderr = (process.stderr or "").strip()
    text = stdout or ("(sem saída)" if process.returncode == 0 else "")
    if stderr and (process.returncode != 0 or not stdout):
        text = (text + "\n\n[stderr]\n" + stderr).strip()
    if process.returncode != 0 and not text:
        text = f"exit code {process.returncode}: {stderr or 'sem detalhes'}"

    return truncate(text, max_chars), process.returncode != 0
