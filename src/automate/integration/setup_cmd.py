"""Comandos ``auto-mate setup``, ``skill`` e ``mcp config``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from automate import paths
from automate.integration import mcp_config
from automate.integration.agents import SUPPORTED, get_agent, resolve_agents
from automate.integration.skills import (
    install_skill,
    list_skills,
    remove_skill,
)


def _migrate_if_needed() -> None:
    if paths.config_file().is_file():
        return
    from automate import migrate

    migrate.run(["--quiet"])


def setup(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="auto-mate setup")
    parser.add_argument("--agents", default="auto", help="auto, all ou lista")
    parser.add_argument("--scope", default="user", choices=("user", "project"))
    parser.add_argument(
        "--mcp",
        default="off",
        choices=("lite", "full", "off"),
        help="MCP é opcional; o padrão ('off') integra só via CLI",
    )
    parser.add_argument("--root", default=None, help="raiz do projeto (scope=project)")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-skill", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    try:
        agents = resolve_agents(
            args.agents, root=args.root, require_detected=args.agents == "auto"
        )
    except ValueError as exc:
        print(f"[red]{exc}[/red]")
        return 1
    if not agents:
        print("[red]nenhum agente detectado[/red]")
        return 1

    _migrate_if_needed()
    results = []
    for agent in agents:
        item = {}
        try:
            if not args.no_skill:
                item["skill"] = install_skill(
                    agent,
                    scope=args.scope,
                    root=args.root,
                    force=args.force,
                    dry_run=args.dry_run,
                )
            if args.mcp != "off":
                item["mcp"] = mcp_config.configure(
                    agent,
                    mode=args.mcp,
                    scope=args.scope,
                    root=args.root,
                    dry_run=args.dry_run,
                )
        except mcp_config.JsoncError as exc:
            print(f"[red]{exc}[/red]")
            return 1
        results.append(item)

    for item in results:
        skill = item.get("skill")
        mcp = item.get("mcp")
        if skill:
            print(
                f"  skill {skill['id']}: {skill['action']} -> {skill['path']}"
            )
            for name in skill.get("extras") or []:
                print(f"  skill {skill['id']}: + {name}")
        if mcp:
            print(f"  mcp   {mcp['agent']}: {mcp['action']} -> {mcp['path']}")
    if args.dry_run:
        print("dry-run: nada foi alterado")
    return 0


def _skill_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="auto-mate skill")
    sub = parser.add_subparsers(dest="action", required=True)

    install = sub.add_parser("install")
    install.add_argument("--agent", default="auto", help="auto, all ou lista")
    install.add_argument("--scope", default="user", choices=("user", "project"))
    install.add_argument("--root", default=None)
    install.add_argument("--path", default=None, help="diretório de skills alternativo")
    install.add_argument("--link", action="store_true")
    install.add_argument("--force", action="store_true")
    install.add_argument("--dry-run", action="store_true")

    listing = sub.add_parser("list")
    listing.add_argument("--json", action="store_true")

    remove = sub.add_parser("remove")
    remove.add_argument("--agent", default="all")
    remove.add_argument("--scope", default="user", choices=("user", "project"))
    remove.add_argument("--root", default=None)
    remove.add_argument("--path", default=None)
    remove.add_argument("--dry-run", action="store_true")
    return parser


def skill(argv: list[str]) -> int:
    args = _skill_parser().parse_args(argv)
    if args.action == "list":
        items = list_skills()
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        else:
            if not items:
                print("nenhuma skill instalada")
            for item in items:
                state = "ok" if item.get("exists") else "ausente"
                print(
                    f"  {item.get('id'):<8} {item.get('scope'):<7} "
                    f"{state:<7} {item.get('version'):<8} {item.get('path')}"
                )
        return 0

    if args.action == "install":
        if args.path:
            agents = [get_agent(args.agent)] if args.agent not in ("auto", "all") else resolve_agents(args.agent, root=args.root)
        else:
            agents = resolve_agents(
                args.agent, root=args.root, require_detected=args.agent == "auto"
            )
        if not agents:
            print("[red]nenhum agente detectado[/red]")
            return 1
        for agent in agents:
            result = install_skill(
                agent,
                scope=args.scope,
                root=args.root,
                path=args.path,
                link=args.link,
                force=args.force,
                dry_run=args.dry_run,
            )
            print(f"  {result['id']}: {result['action']} -> {result['path']}")
        return 0

    agents = resolve_agents(args.agent, root=args.root)
    for agent in agents:
        result = remove_skill(
            agent,
            scope=args.scope,
            root=args.root,
            path=args.path,
            dry_run=args.dry_run,
        )
        print(f"  {result['id']}: removido -> {result['path']}")
    return 0


def mcp(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="auto-mate mcp")
    sub = parser.add_subparsers(dest="action", required=True)
    config = sub.add_parser("config")
    config.add_argument("--agent", default="all", help="all ou lista")
    config.add_argument("--mode", default="lite", choices=("lite", "full", "off"))
    config.add_argument("--scope", default="user", choices=("user", "project"))
    config.add_argument("--root", default=None)
    config.add_argument("--dry-run", action="store_true")

    remove = sub.add_parser("remove")
    remove.add_argument("--agent", default="all", help="all ou lista")
    remove.add_argument("--scope", default="user", choices=("user", "project"))
    remove.add_argument("--root", default=None)
    remove.add_argument("--dry-run", action="store_true")

    sub.add_parser("serve")
    args = parser.parse_args(argv)

    if args.action == "serve":
        from automate.mcp.server import main as mcp_main

        return mcp_main([])

    agents = resolve_agents(args.agent, root=args.root)
    if not agents:
        print("[red]nenhum agente encontrado[/red]")
        return 1
    for agent in agents:
        try:
            if args.action == "remove":
                result = mcp_config.remove(
                    agent,
                    scope=args.scope,
                    root=args.root,
                    dry_run=args.dry_run,
                )
            else:
                result = mcp_config.configure(
                    agent,
                    mode=args.mode,
                    scope=args.scope,
                    root=args.root,
                    dry_run=args.dry_run,
                )
        except mcp_config.JsoncError as exc:
            print(f"[red]{exc}[/red]")
            return 1
        print(f"  {result['agent']}: {result['action']} -> {result['path']}")
    return 0


__all__ = ["mcp", "setup", "skill"]
