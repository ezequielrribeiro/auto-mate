"""Registro dos quatro agentes suportados nesta versão.

Cada agente tem um diretório de usuário e um de projeto para a skill. O MCP é
configurado por :mod:`automate.integration.mcp_config`.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

SUPPORTED = ("opencode", "claude", "codex", "omp")


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    user_skills: str
    project_skills: str
    binaries: tuple[str, ...]
    config_dirs: tuple[str, ...]

    def user_path(self) -> Path:
        return Path(os.path.expanduser(self.user_skills))

    def project_path(self, root: str | Path | None = None) -> Path:
        base = Path(root).expanduser() if root else Path.cwd()
        return (base / self.project_skills).resolve()

    def skill_path(self, scope: str = "user", root: str | Path | None = None) -> Path:
        base = self.project_path(root) if scope == "project" else self.user_path()
        return base / "automate"

    def detected(self, root: str | Path | None = None) -> bool:
        if any(shutil.which(binary) for binary in self.binaries):
            return True
        for folder in self.config_dirs:
            candidate = Path(os.path.expanduser(folder))
            if not candidate.is_absolute():
                base = Path(root).expanduser() if root else Path.cwd()
                candidate = base / candidate
            if candidate.exists():
                return True
        return False


_REGISTRY: dict[str, Agent] = {
    "opencode": Agent(
        id="opencode",
        name="OpenCode",
        user_skills="~/.config/opencode/skills",
        project_skills=".opencode/skills",
        binaries=("opencode",),
        config_dirs=("~/.config/opencode", ".opencode"),
    ),
    "claude": Agent(
        id="claude",
        name="Claude Code",
        user_skills="~/.claude/skills",
        project_skills=".claude/skills",
        binaries=("claude",),
        config_dirs=("~/.claude", ".claude"),
    ),
    "codex": Agent(
        id="codex",
        name="Codex",
        user_skills="~/.agents/skills",
        project_skills=".agents/skills",
        binaries=("codex",),
        config_dirs=("~/.codex", ".codex", "~/.agents"),
    ),
    "omp": Agent(
        id="omp",
        name="omp (oh-my-pi)",
        user_skills="~/.omp/agent/skills",
        project_skills=".omp/skills",
        binaries=("omp",),
        config_dirs=("~/.omp", ".omp"),
    ),
}


def registry() -> dict[str, Agent]:
    return dict(_REGISTRY)


def get_agent(agent_id: str) -> Agent:
    key = str(agent_id or "").strip().lower()
    try:
        return _REGISTRY[key]
    except KeyError as exc:
        raise ValueError(
            f"agente desconhecido: {agent_id!r} (suportados: {', '.join(SUPPORTED)})"
        ) from exc


def resolve_agents(
    value: str | None = None,
    *,
    root: str | Path | None = None,
    require_detected: bool = False,
) -> list[Agent]:
    """Resolve ``auto``, ``all`` ou uma lista separada por vírgula."""
    raw = str(value or "auto").strip().lower()
    if raw == "all":
        return [get_agent(name) for name in SUPPORTED]
    if raw == "auto":
        found = [agent for agent in _REGISTRY.values() if agent.detected(root)]
        if not found and require_detected:
            raise ValueError(
                "nenhum agente detectado; informe --agent "
                + ", ".join(SUPPORTED)
                + " ou --path"
            )
        return found
    result: list[Agent] = []
    for part in raw.split(","):
        name = part.strip()
        if name:
            result.append(get_agent(name))
    return result


__all__ = [
    "Agent",
    "SUPPORTED",
    "get_agent",
    "registry",
    "resolve_agents",
]
