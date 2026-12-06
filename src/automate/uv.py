"""Camada fina sobre o ``uv``.

O Auto-Mate usa uv para tudo: instalar o núcleo (``uv tool``), provisionar
Python, criar o venv de packs e instalar dependências. Não há fallback para
``pip``/``venv``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


class UvError(RuntimeError):
    """Falha ao localizar ou executar o uv."""


def executable() -> str:
    """Caminho do uv (``AUTOMATE_UV`` vence)."""
    override = os.environ.get("AUTOMATE_UV")
    if override:
        return override
    found = shutil.which("uv")
    if not found:
        raise UvError(
            "uv não encontrado no PATH. Rode o instalador do Auto-Mate "
            "(install.ps1) ou instale o uv: https://astral.sh/uv"
        )
    return found


def available() -> bool:
    try:
        executable()
        return True
    except UvError:
        return False


def version() -> str:
    try:
        process = run(["--version"], capture=True, check=False)
    except (OSError, UvError):
        return ""
    text = (process.stdout or process.stderr or "").strip()
    return text.splitlines()[0] if text else ""


def run(
    args: list[str],
    *,
    capture: bool = True,
    check: bool = True,
    timeout: float | None = None,
    env: dict | None = None,
) -> subprocess.CompletedProcess:
    """Executa ``uv`` e devolve o processo; erro vira :class:`UvError`."""
    command = [executable(), *args]
    environment = os.environ.copy()
    if env:
        environment.update(env)
    try:
        process = subprocess.run(
            command,
            capture_output=capture,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=environment,
        )
    except OSError as exc:
        raise UvError(f"falha ao executar uv: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise UvError(f"uv excedeu o tempo limite: {' '.join(args)}") from exc
    if check and process.returncode != 0:
        detail = (process.stderr or process.stdout or "").strip()[-1600:]
        raise UvError(detail or f"uv falhou (exit {process.returncode})")
    return process


def python_install(version: str = "3.12", *, check: bool = True) -> None:
    run(["python", "install", version], check=check)


def tool_dir() -> Path:
    process = run(["tool", "dir"], check=True)
    return Path((process.stdout or "").strip()).expanduser()


def tool_bin_dir() -> Path:
    process = run(["tool", "dir", "--bin"], check=True)
    return Path((process.stdout or "").strip()).expanduser()


def tool_install(
    wheel: str | Path,
    *,
    python: str | None = None,
    with_requirements: str | Path | None = None,
    with_packages: list[str] | tuple[str, ...] = (),
    force: bool = True,
) -> None:
    """Instala o núcleo em um ambiente isolado do uv tool."""
    args = ["tool", "install"]
    if python:
        args += ["--python", str(python)]
    if force:
        args.append("--force")
    if with_requirements:
        args += ["--with-requirements", str(with_requirements)]
    for package in with_packages:
        args += ["--with", str(package)]
    args.append(str(wheel))
    run(args, check=True)


def venv(target: str | Path, *, python: str | None = None) -> None:
    args = ["venv", str(target)]
    if python:
        args += ["--python", str(python)]
    run(args, check=True)


def pip_install(
    python: str | Path,
    requirements: str | Path | list[str],
    *,
    offline: bool = False,
    wheelhouse: str | None = None,
    upgrade: bool = True,
    no_deps: bool = False,
) -> None:
    args = ["pip", "install", "--python", str(python)]
    if upgrade:
        args.append("--upgrade")
    if no_deps:
        args.append("--no-deps")
    if offline:
        args.append("--offline")
        if wheelhouse:
            args += ["--find-links", wheelhouse]
    if isinstance(requirements, (list, tuple)):
        args.extend(str(item) for item in requirements)
    else:
        args += ["-r", str(requirements)]
    run(args, check=True)


def pip_uninstall(python: str | Path, package: str) -> None:
    run(["pip", "uninstall", "--python", str(python), package], check=True)


def cli_path() -> Path | None:
    """Binário ``auto-mate`` instalado pelo uv tool (ou no PATH)."""
    try:
        candidate = tool_bin_dir() / (
            "auto-mate.exe" if os.name == "nt" else "auto-mate"
        )
        if candidate.is_file():
            return candidate
    except (OSError, UvError):
        pass
    found = shutil.which("auto-mate")
    return Path(found) if found else None


def mcp_path() -> Path | None:
    """Binário ``automate-mcp`` instalado pelo uv tool (ou no PATH)."""
    try:
        candidate = tool_bin_dir() / (
            "automate-mcp.exe" if os.name == "nt" else "automate-mcp"
        )
        if candidate.is_file():
            return candidate
    except (OSError, UvError):
        pass
    found = shutil.which("automate-mcp")
    return Path(found) if found else None


def mcp_command(mode: str = "lite") -> list[str]:
    """Comando stdio do MCP, sem depender do Python do tool env."""
    binary = mcp_path()
    if binary is not None:
        return [str(binary), f"--{mode}"]
    return [sys.executable, "-m", "automate.mcp", f"--{mode}"]


def tool_env_python() -> Path | None:
    """Python do ambiente do uv tool (para diagnóstico)."""
    try:
        tool_dir_path = tool_dir()
    except (OSError, UvError):
        return None
    for candidate in tool_dir_path.rglob("python.exe" if os.name == "nt" else "python"):
        if candidate.is_file():
            return candidate
    return None


def state_dir_for_cache() -> dict[str, str]:
    """Variáveis para manter cache/Python do uv dentro do state dir."""
    from automate import paths

    runtime = paths.runtime_dir()
    return {
        "UV_CACHE_DIR": str(runtime / "uv-cache"),
        "UV_PYTHON_INSTALL_DIR": str(runtime / "python"),
    }


def doctor_info() -> dict:
    info = {
        "available": available(),
        "version": "",
        "tool_dir": "",
        "tool_bin": "",
        "cli": "",
        "mcp": "",
    }
    if not info["available"]:
        return info
    try:
        info["version"] = version()
        info["tool_dir"] = str(tool_dir())
        info["tool_bin"] = str(tool_bin_dir())
    except (OSError, UvError):
        pass
    cli = cli_path()
    mcp = mcp_path()
    info["cli"] = str(cli) if cli else ""
    info["mcp"] = str(mcp) if mcp else ""
    return info


def release_manifest_path() -> Path:
    from automate import paths

    return paths.state_dir() / "updates" / "release.json"


def read_manifest(path: str | Path) -> dict:
    target = Path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UvError(f"manifesto inválido ({target}): {exc}") from exc
    if not isinstance(data, dict) or not data.get("version"):
        raise UvError(f"manifesto sem 'version': {target}")
    return data


def save_manifest(path: str | Path, data: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


__all__ = [
    "UvError",
    "available",
    "cli_path",
    "doctor_info",
    "executable",
    "mcp_command",
    "mcp_path",
    "pip_install",
    "pip_uninstall",
    "python_install",
    "read_manifest",
    "release_manifest_path",
    "run",
    "save_manifest",
    "state_dir_for_cache",
    "tool_bin_dir",
    "tool_dir",
    "tool_env_python",
    "tool_install",
    "venv",
    "version",
]
