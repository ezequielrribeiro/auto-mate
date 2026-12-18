"""Migração única do layout antigo para o state dir (W5).

Idempotente: copia o ``automate.example.json`` na primeira execução, mescla
config/overlay que ainda estejam na raiz do repositório e move os workspaces
legados de ``commands/complements/*/workspace``.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from automate import paths
from automate.packs.config import merge

LOCAL_NAME = f"{Path(paths.CONFIG_NAME).stem}.local.json"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auto-mate migrate")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument(
        "--repo",
        default=None,
        help="raiz do repositório antigo (default: pai do pacote)",
    )
    args = parser.parse_args(argv)

    def log(message: str) -> None:
        if not args.quiet:
            print(message)

    state = paths.state_dir()
    repo = Path(args.repo).resolve() if args.repo else paths.app_dir().parent
    target = state / paths.CONFIG_NAME
    actions: list[str] = []

    if not target.exists():
        source = paths.example_file()
        if source.is_file():
            if not args.dry_run:
                paths.ensure_state_dir()
                shutil.copy2(source, target)
            actions.append(f"config inicial: {source.name} -> {target}")

    legacy_base = repo / paths.CONFIG_NAME
    if legacy_base.is_file() and legacy_base.resolve() != target.resolve():
        # O estado atual vence: o legado só preenche o que ainda não existe.
        merged = merge(_read(legacy_base), _read(target))
        if not args.dry_run:
            _write(target, merged)
        actions.append(f"config antiga mesclada: {legacy_base}")

    legacy_local = repo / LOCAL_NAME
    if legacy_local.is_file():
        dest = state / LOCAL_NAME
        if not dest.exists():
            if not args.dry_run:
                paths.ensure_state_dir()
                shutil.copy2(legacy_local, dest)
            actions.append(f"overlay: {legacy_local} -> {dest}")
        elif args.force:
            merged = merge(_read(legacy_local), _read(dest))
            if not args.dry_run:
                _write(dest, merged)
            actions.append(f"overlay mesclado: {legacy_local}")

    legacy_workspaces = {
        "mapper": repo / "src" / "commands" / "complements" / "mapper" / "workspace",
        "rag": repo / "src" / "commands" / "complements" / "rag" / "workspace",
        "watcher": repo / "src" / "commands" / "complements" / "watcher" / "workspace",
    }
    for name, source in legacy_workspaces.items():
        dest = paths.pack_state_dir(name)
        if source.is_dir() and not dest.exists():
            if not args.dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(dest))
            actions.append(f"workspace: {source} -> {dest}")
        elif not args.dry_run:
            dest.mkdir(parents=True, exist_ok=True)

    if actions:
        for line in actions:
            log(line)
    else:
        log("Nada a migrar.")

    return 0
