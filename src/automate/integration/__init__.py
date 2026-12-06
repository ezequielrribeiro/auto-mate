"""Integração do Auto-Mate com agentes de código."""

from automate.integration.agents import Agent, get_agent, registry, resolve_agents
from automate.integration.skills import (
    install_skill,
    installed_agents,
    list_skills,
    pack_skill_sources,
    remove_pack_skills,
    remove_skill,
    skill_source,
    sync_pack_skills,
)

__all__ = [
    "Agent",
    "get_agent",
    "install_skill",
    "installed_agents",
    "list_skills",
    "pack_skill_sources",
    "registry",
    "remove_pack_skills",
    "remove_skill",
    "resolve_agents",
    "skill_source",
    "sync_pack_skills",
]
