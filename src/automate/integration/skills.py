"""Instalação da skill do Auto-Mate nos quatro agentes suportados."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

from automate import paths, version
from automate.integration.agents import Agent, get_agent

STATE_FILE = "agents.json"
SKILL_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
PACK_META_FILES = ("pack.json", "automate-pack.json")


def skill_source() -> Path:
    """Diretório canônico da skill dentro do pacote instalado."""
    source = Path(__file__).resolve().parents[1] / "skills" / "automate"
    if not (source / "SKILL.md").is_file():
        raise FileNotFoundError(f"skill não encontrada no pacote: {source}")
    return source


def _pack_roots() -> list[Path]:
    """Diretórios de packs instalados/detectados (store e ``AUTOMATE_PACKS``)."""
    roots: list[Path] = []
    candidates = [paths.packs_store_dir()]
    env = os.environ.get("AUTOMATE_PACKS")
    if env:
        candidates.extend(Path(item).expanduser() for item in env.split(os.pathsep) if item)
    seen: set[str] = set()
    for base in candidates:
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if not child.is_dir():
                continue
            key = str(child.resolve())
            if key not in seen:
                seen.add(key)
                roots.append(child)
    return roots


def _skills_from_root(root: Path) -> dict[str, Path]:
    """Skills extras declaradas (ou encontradas) em ``<pack>/skills``."""
    declared: list[str] = []
    for name in PACK_META_FILES:
        meta_file = root / name
        if not meta_file.is_file():
            continue
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            break
        raw = meta.get("skills") if isinstance(meta, dict) else None
        if isinstance(raw, str):
            raw = [raw]
        if isinstance(raw, list):
            declared = [str(item) for item in raw if str(item).strip()]
        break

    found: dict[str, Path] = {}
    if declared:
        for name in declared:
            if not (name.startswith("automate-") and SKILL_NAME_RE.match(name)):
                continue
            folder = root / "skills" / name
            if (folder / "SKILL.md").is_file():
                found[name] = folder
        return found

    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return found
    for folder in sorted(skills_dir.iterdir()):
        if (
            folder.is_dir()
            and folder.name.startswith("automate-")
            and SKILL_NAME_RE.match(folder.name)
            and (folder / "SKILL.md").is_file()
        ):
            found[folder.name] = folder
    return found


def pack_skill_sources() -> dict[str, Path]:
    """Mapeia ``nome -> diretório`` das skills extras dos packs instalados."""
    skills: dict[str, Path] = {}
    for root in _pack_roots():
        for name, folder in _skills_from_root(root).items():
            skills.setdefault(name, folder)
    return skills


def _state_file() -> Path:
    return paths.state_dir() / STATE_FILE


def _read_state() -> dict:
    try:
        data = json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_state(data: dict) -> None:
    paths.ensure_state_dir()
    _state_file().write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _record_key(agent_id: str, scope: str) -> str:
    return f"{agent_id}:{scope}"


def _link_tree(source: Path, target: Path) -> bool:
    try:
        if target.exists() or target.is_symlink():
            target.unlink() if target.is_symlink() else shutil.rmtree(target)
        os.symlink(source, target, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        return False


def _remove_tree(target: Path) -> None:
    if not (target.exists() or target.is_symlink()):
        return
    if target.is_symlink():
        target.unlink()
    else:
        shutil.rmtree(target)


def _copy_tree(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp-{os.getpid()}")
    backup = target.with_name(f".{target.name}.old-{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)
    try:
        shutil.copytree(source, tmp)
        if target.exists():
            try:
                target.rename(backup)
            except OSError:
                shutil.rmtree(target)
        tmp.replace(target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(backup, ignore_errors=True)


def install_skill(
    agent: Agent | str,
    *,
    scope: str = "user",
    root: str | Path | None = None,
    path: str | Path | None = None,
    link: bool = False,
    force: bool = False,
    dry_run: bool = False,
) -> dict:
    """Copia (ou linka) a skill para o diretório do agente."""
    target_agent = get_agent(agent) if isinstance(agent, str) else agent
    if scope not in ("user", "project"):
        raise ValueError("scope deve ser 'user' ou 'project'")
    source = skill_source()
    if path:
        dest = Path(path).expanduser().resolve() / "automate"
    else:
        dest = target_agent.skill_path(scope, root)
    extras = pack_skill_sources()
    state = _read_state()
    key = _record_key(target_agent.id, scope)
    previous = state.get(key) if isinstance(state.get(key), dict) else {}
    previous_extras = previous.get("extras")
    if isinstance(previous_extras, dict):
        previous_extras = sorted(previous_extras)
    elif not isinstance(previous_extras, list):
        previous_extras = []
    same = (
        dest.is_dir()
        and previous.get("version") == version.__version__
        and previous.get("path") == str(dest)
        and previous_extras == sorted(extras)
    )
    action = "update" if dest.exists() else "install"
    if same and not force:
        return {
            "id": target_agent.id,
            "scope": scope,
            "path": str(dest),
            "action": "skip",
            "extras": sorted(extras),
        }
    if dry_run:
        return {
            "id": target_agent.id,
            "scope": scope,
            "path": str(dest),
            "action": action,
            "extras": sorted(extras),
            "dry_run": True,
        }

    if link and _link_tree(source, dest):
        action = "link"
    else:
        _copy_tree(source, dest)

    previous_extras = previous.get("extras")
    if isinstance(previous_extras, dict):
        for name, extra_path in previous_extras.items():
            if name in extras:
                continue
            candidate = Path(str(extra_path))
            if candidate.parent == dest.parent and candidate.name.startswith("automate-"):
                _remove_tree(candidate)

    installed_extras: dict[str, str] = {}
    for name, extra_source in sorted(extras.items()):
        extra_dest = dest.parent / name
        _copy_tree(extra_source, extra_dest)
        installed_extras[name] = str(extra_dest)

    state[key] = {
        "id": target_agent.id,
        "name": target_agent.name,
        "scope": scope,
        "path": str(dest),
        "version": version.__version__,
        "installed_at": int(time.time()),
        "link": action == "link",
        "extras": installed_extras,
    }
    _write_state(state)
    return {
        "id": target_agent.id,
        "scope": scope,
        "path": str(dest),
        "action": action,
        "extras": sorted(installed_extras),
    }


def remove_skill(
    agent: Agent | str,
    *,
    scope: str = "user",
    root: str | Path | None = None,
    path: str | Path | None = None,
    dry_run: bool = False,
) -> dict:
    target_agent = get_agent(agent) if isinstance(agent, str) else agent
    dest = (
        Path(path).expanduser().resolve() / "automate"
        if path
        else target_agent.skill_path(scope, root)
    )
    state = _read_state()
    key = _record_key(target_agent.id, scope)
    previous = state.get(key) if isinstance(state.get(key), dict) else {}
    if dry_run:
        return {"id": target_agent.id, "scope": scope, "path": str(dest), "dry_run": True}
    _remove_tree(dest)
    extras = previous.get("extras")
    if isinstance(extras, dict):
        for extra_path in extras.values():
            candidate = Path(str(extra_path))
            if candidate.parent == dest.parent and candidate.name.startswith("automate-"):
                _remove_tree(candidate)
    state.pop(key, None)
    _write_state(state)
    return {"id": target_agent.id, "scope": scope, "path": str(dest), "removed": True}


def list_skills() -> list[dict]:
    state = _read_state()
    result = []
    for key, value in sorted(state.items()):
        if not isinstance(value, dict):
            continue
        path = Path(str(value.get("path") or ""))
        result.append({**value, "key": key, "exists": path.is_dir()})
    return result


def installed_agents() -> list[dict]:
    return [item for item in list_skills() if item.get("exists")]


def sync_pack_skills() -> list[dict]:
    """Reanexa as skills extras dos packs aos agentes já integrados.

    Chamado depois de instalar/remover um pack: mantém as skills dos plugins ao
    lado da skill principal sem exigir um novo ``setup``.
    """
    extras = pack_skill_sources()
    state = _read_state()
    changed = False
    updated: list[dict] = []
    for key, value in list(state.items()):
        if not isinstance(value, dict):
            continue
        main = Path(str(value.get("path") or ""))
        if not main.is_dir():
            continue
        previous = value.get("extras") if isinstance(value.get("extras"), dict) else {}
        for name in list(previous):
            if name not in extras and name.startswith("automate-"):
                candidate = Path(str(previous[name]))
                if candidate.parent == main.parent:
                    _remove_tree(candidate)
                previous.pop(name, None)
                changed = True
        for name, source in sorted(extras.items()):
            target = main.parent / name
            _copy_tree(source, target)
            if previous.get(name) != str(target):
                previous[name] = str(target)
                changed = True
        if value.get("extras") != previous:
            value["extras"] = previous
            changed = True
        updated.append({"key": key, "extras": sorted(previous)})
    if changed:
        _write_state(state)
    return updated


def remove_pack_skills(command: str) -> None:
    """Remove a skill extra ``automate-<pack>`` dos agentes integrados."""
    name = f"automate-{command}"
    state = _read_state()
    changed = False
    for value in state.values():
        if not isinstance(value, dict):
            continue
        extras = value.get("extras")
        if not isinstance(extras, dict) or name not in extras:
            continue
        candidate = Path(str(extras.pop(name)))
        main = Path(str(value.get("path") or ""))
        if candidate.parent == main.parent:
            _remove_tree(candidate)
        changed = True
    if changed:
        _write_state(state)


__all__ = [
    "STATE_FILE",
    "install_skill",
    "installed_agents",
    "list_skills",
    "pack_skill_sources",
    "remove_pack_skills",
    "remove_skill",
    "skill_source",
    "sync_pack_skills",
]
