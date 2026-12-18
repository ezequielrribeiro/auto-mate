"""Configuração do MCP lite nos quatro agentes suportados."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from automate import uv
from automate.integration.agents import Agent, get_agent

SERVER = "automate"


class JsoncError(ValueError):
    """JSON/JSONC existente que não pôde ser lido com segurança."""


def _strip_jsonc(text: str) -> str:
    """Remove comentários ``//``/``/* */`` e vírgulas finais (JSONC) fora de strings."""
    out: list[str] = []
    i = 0
    length = len(text)
    in_string = False
    escape = False
    while i < length:
        char = text[i]
        if in_string:
            out.append(char)
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            i += 1
            continue
        if char == "/" and i + 1 < length:
            nxt = text[i + 1]
            if nxt == "/":
                i += 2
                while i < length and text[i] not in "\r\n":
                    i += 1
                continue
            if nxt == "*":
                i += 2
                while i + 1 < length and text[i : i + 2] != "*/":
                    i += 1
                i += 2
                continue
        if char == ",":
            j = i + 1
            while j < length and text[j] in " \t\r\n":
                j += 1
            if j < length and text[j] in "}]":
                # Vírgula final do JSONC: descarta (nunca sobrescreve config alheia).
                i += 1
                continue
        out.append(char)
        i += 1
    return "".join(out)


def _read_jsonc(path: Path) -> dict:
    """Lê JSON/JSONC; arquivo ausente vira ``{}``, arquivo inválido levanta erro.

    Nunca devolve ``{}`` para um arquivo existente que falhou no parse: quem
    chama poderia sobrescrever a configuração do usuário com um objeto vazio.
    """
    if not path.is_file():
        return {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise JsoncError(f"não foi possível ler {path}: {exc}") from exc
    try:
        data = json.loads(_strip_jsonc(raw))
    except ValueError as exc:
        raise JsoncError(
            f"{path} não é um JSON/JSONC válido ({exc}); arquivo não foi alterado"
        ) from exc
    if not isinstance(data, dict):
        raise JsoncError(f"{path}: esperado um objeto JSON; arquivo não foi alterado")
    return data


def _write_json(path: Path, data: dict, *, dry_run: bool) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = path.with_name(path.name + ".automate.bak")
    if path.is_file():
        shutil.copy2(path, backup)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _opencode_path(scope: str, root: str | Path | None) -> Path:
    if scope == "project":
        base = (Path(root).expanduser() if root else Path.cwd()) / ".opencode"
        for name in ("opencode.jsonc", "opencode.json"):
            candidate = base / name
            if candidate.is_file():
                return candidate
        return base / "opencode.json"
    base = Path(os.path.expanduser("~/.config/opencode"))
    for name in ("opencode.jsonc", "opencode.json"):
        candidate = base / name
        if candidate.is_file():
            return candidate
    return base / "opencode.json"


def _child_dict(parent: dict, key: str) -> dict:
    node = parent.get(key)
    if not isinstance(node, dict):
        node = {}
        parent[key] = node
    return node


def _configure_opencode(agent: Agent, command: list[str], scope: str, root, dry_run):
    path = _opencode_path(scope, root)
    data = _read_jsonc(path)
    servers = _child_dict(_child_dict(data, "mcp"), "servers")
    servers[SERVER] = {"type": "local", "command": command, "enabled": True}
    _write_json(path, data, dry_run=dry_run)
    return {"agent": agent.id, "path": str(path), "action": "write"}


def _configure_claude(agent: Agent, command: list[str], scope: str, root, dry_run):
    path = (
        (Path(root).expanduser() if root else Path.cwd()) / ".mcp.json"
        if scope == "project"
        else Path(os.path.expanduser("~/.claude.json"))
    )
    data = _read_jsonc(path)
    servers = _child_dict(data, "mcpServers")
    servers[SERVER] = {"command": command[0], "args": command[1:]}
    _write_json(path, data, dry_run=dry_run)
    return {"agent": agent.id, "path": str(path), "action": "write"}


def _toml_block(command: list[str]) -> str:
    args = ", ".join(json.dumps(item, ensure_ascii=False) for item in command[1:])
    return (
        f"[mcp_servers.{SERVER}]\n"
        f"command = {json.dumps(command[0], ensure_ascii=False)}\n"
        f"args = [{args}]\n"
    )


def _configure_codex(agent: Agent, command: list[str], scope: str, root, dry_run):
    path = (
        (Path(root).expanduser() if root else Path.cwd()) / ".codex" / "config.toml"
        if scope == "project"
        else Path(os.path.expanduser("~/.codex/config.toml"))
    )
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    pattern = re.compile(rf"(?ms)^\[mcp_servers\.{SERVER}\].*?(?=^\[|\Z)")
    text = pattern.sub("", text).rstrip() + "\n\n" + _toml_block(command)
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            shutil.copy2(path, path.with_name(path.name + ".automate.bak"))
        path.write_text(text, encoding="utf-8")
    return {"agent": agent.id, "path": str(path), "action": "write"}


def _configure_omp(agent: Agent, command: list[str], scope: str, root, dry_run):
    path = (
        (Path(root).expanduser() if root else Path.cwd()) / ".omp" / "mcp.json"
        if scope == "project"
        else Path(os.path.expanduser("~/.omp/agent/mcp.json"))
    )
    data = _read_jsonc(path)
    servers = _child_dict(data, "mcpServers")
    servers[SERVER] = {"type": "stdio", "command": command[0], "args": command[1:]}
    _write_json(path, data, dry_run=dry_run)
    return {"agent": agent.id, "path": str(path), "action": "write"}


def _write_text(path: Path, text: str, *, dry_run: bool) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        shutil.copy2(path, path.with_name(path.name + ".automate.bak"))
    path.write_text(text, encoding="utf-8")


def _remove_json_server(agent: Agent, path: Path, container: str, *, dry_run: bool) -> dict:
    data = _read_jsonc(path)
    servers = data.get(container)
    if not isinstance(servers, dict) or SERVER not in servers:
        return {"agent": agent.id, "path": str(path), "action": "skip"}
    servers.pop(SERVER, None)
    if not servers and container in data:
        data.pop(container, None)
    _write_json(path, data, dry_run=dry_run)
    return {"agent": agent.id, "path": str(path), "action": "remove"}


def _remove_opencode(agent: Agent, scope: str, root, dry_run):
    path = _opencode_path(scope, root)
    data = _read_jsonc(path)
    servers = (data.get("mcp") or {}).get("servers") if isinstance(data.get("mcp"), dict) else None
    if not isinstance(servers, dict) or SERVER not in servers:
        return {"agent": agent.id, "path": str(path), "action": "skip"}
    servers.pop(SERVER, None)
    if not servers:
        data.get("mcp", {}).pop("servers", None)
    _write_json(path, data, dry_run=dry_run)
    return {"agent": agent.id, "path": str(path), "action": "remove"}


def _remove_claude(agent: Agent, scope: str, root, dry_run):
    path = (
        (Path(root).expanduser() if root else Path.cwd()) / ".mcp.json"
        if scope == "project"
        else Path(os.path.expanduser("~/.claude.json"))
    )
    return _remove_json_server(agent, path, "mcpServers", dry_run=dry_run)


def _remove_codex(agent: Agent, scope: str, root, dry_run):
    path = (
        (Path(root).expanduser() if root else Path.cwd()) / ".codex" / "config.toml"
        if scope == "project"
        else Path(os.path.expanduser("~/.codex/config.toml"))
    )
    if not path.is_file():
        return {"agent": agent.id, "path": str(path), "action": "skip"}
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(rf"(?ms)^\[mcp_servers\.{SERVER}\].*?(?=^\[|\Z)")
    updated = pattern.sub("", text).rstrip()
    if updated == text.rstrip():
        return {"agent": agent.id, "path": str(path), "action": "skip"}
    _write_text(path, updated + "\n", dry_run=dry_run)
    return {"agent": agent.id, "path": str(path), "action": "remove"}


def _remove_omp(agent: Agent, scope: str, root, dry_run):
    path = (
        (Path(root).expanduser() if root else Path.cwd()) / ".omp" / "mcp.json"
        if scope == "project"
        else Path(os.path.expanduser("~/.omp/agent/mcp.json"))
    )
    return _remove_json_server(agent, path, "mcpServers", dry_run=dry_run)


_CONFIGURERS = {
    "opencode": _configure_opencode,
    "claude": _configure_claude,
    "codex": _configure_codex,
    "omp": _configure_omp,
}

_REMOVERS = {
    "opencode": _remove_opencode,
    "claude": _remove_claude,
    "codex": _remove_codex,
    "omp": _remove_omp,
}


def configure(
    agent: Agent | str,
    *,
    mode: str = "lite",
    scope: str = "user",
    root: str | Path | None = None,
    dry_run: bool = False,
) -> dict:
    target = get_agent(agent) if isinstance(agent, str) else agent
    if mode == "off":
        return remove(target, scope=scope, root=root, dry_run=dry_run)
    command = uv.mcp_command("lite" if mode == "lite" else "full")
    return _CONFIGURERS[target.id](target, command, scope, root, dry_run)


def remove(
    agent: Agent | str,
    *,
    scope: str = "user",
    root: str | Path | None = None,
    dry_run: bool = False,
) -> dict:
    """Remove o servidor MCP do agente (integração via CLI permanece)."""
    target = get_agent(agent) if isinstance(agent, str) else agent
    return _REMOVERS[target.id](target, scope, root, dry_run)


__all__ = ["JsoncError", "SERVER", "configure", "remove"]
