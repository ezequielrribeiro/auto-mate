"""Handlers de ``/pack``: listar, instalar, remover, atualizar e diagnosticar."""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import zipfile
from pathlib import Path

from automate import paths, uv
from automate.bootstrap.runtime import BootstrapError
from automate.packs import runtime as pack_runtime
from automate.plugins import (
    PackEntry,
    PackLoadError,
    PackMeta,
    PackMetaError,
    check_duplicates,
    discover_packs,
    satisfies,
)
from automate.version import API_VERSION

INDEX_FILE = "index.json"
_STORE = "store"
_ENTRYPOINT = "entrypoint"


# --------------------------------------------------------------------------- #
# índice (proveniência para update/remove; a verdade é sempre a descoberta)
# --------------------------------------------------------------------------- #
def _index_file() -> Path:
    return paths.packs_store_dir() / INDEX_FILE


def _read_index() -> dict:
    try:
        data = json.loads(_index_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_index(data: dict) -> None:
    paths.ensure_state_dir()
    target = _index_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _record(entry: PackEntry, install_ref: str) -> None:
    data = _read_index()
    data[entry.command] = {
        "origin": entry.origin,
        "source": entry.source,
        "version": entry.version,
        "install_ref": install_ref,
    }
    _write_index(data)


def _forget(command: str) -> None:
    data = _read_index()
    if data.pop(command, None) is not None:
        _write_index(data)


def _sync_pack_skills() -> None:
    """Anexa as skills extras do pack aos agentes já integrados (best effort)."""
    try:
        from automate.integration.skills import sync_pack_skills

        sync_pack_skills()
    except Exception:  # noqa: BLE001 - integração com agentes é opcional
        pass


def _remove_pack_skills(command: str) -> None:
    try:
        from automate.integration.skills import remove_pack_skills

        remove_pack_skills(command)
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- #
# utilitários
# --------------------------------------------------------------------------- #
def _purge_modules(package: str) -> None:
    if not package:
        return
    for name in list(sys.modules):
        if name == package or name.startswith(f"{package}."):
            del sys.modules[name]
    import importlib

    importlib.invalidate_caches()


def _rmtree(path: Path) -> None:
    """Remove árvores com arquivos read-only (comum em ``vendor/.git`` no Windows)."""
    def onerror(func, value, _exc):
        try:
            os.chmod(value, stat.S_IWRITE)
            func(value)
        except OSError:
            raise

    shutil.rmtree(path, onerror=onerror)


def _backup_dir(dest: Path) -> Path:
    # Fora do store: discovery não pode enxergar o backup como um pack extra.
    return paths.state_dir() / "updates" / "pack-backups" / dest.name


def _replace_dir(
    dest: Path, *, force: bool, writer, keep_backup: bool = False
) -> Path | None:
    if dest.exists() and not force:
        raise PackMetaError(f"/{dest.name} já instalado; use --force")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.name}.tmp")
    backup = _backup_dir(dest)
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        writer(tmp)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    if dest.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        dest.replace(backup)
    try:
        tmp.replace(dest)
    except Exception:
        if backup.exists() and not dest.exists():
            try:
                backup.replace(dest)
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    if backup.exists() and not keep_backup:
        shutil.rmtree(backup, ignore_errors=True)
        return None
    return backup if backup.exists() else None


def _discard_backup(backup: Path | None) -> None:
    if backup is not None:
        shutil.rmtree(backup, ignore_errors=True)


def _restore_backup(dest: Path, backup: Path | None) -> bool:
    if backup is None or not backup.exists():
        return False
    try:
        shutil.rmtree(dest, ignore_errors=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        backup.replace(dest)
    except OSError:
        return False
    importlib_invalidate()
    return True


def _confirm(command: str) -> PackEntry:
    entries = discover_packs()
    try:
        check_duplicates(entries)
    except ValueError as exc:
        raise PackMetaError(str(exc)) from exc
    for entry in entries:
        if entry.command == command:
            return entry
    raise PackMetaError(f"/{command} não apareceu na descoberta após instalar")


def _find(command: str) -> list[PackEntry]:
    return [entry for entry in discover_packs() if entry.command == command]


def _pack_root(entry: PackEntry) -> Path:
    """Pasta do pack: o próprio checkout (path) ou o store (store)."""
    return Path(entry.source) if entry.source else paths.packs_store_dir() / entry.command


def _prepare_runtime(entry: PackEntry, *, no_deps: bool, offline: bool) -> None:
    """Instala as dependências do pack quando o manifesto declara ``runtime: "uv"``."""
    meta = entry.meta
    if meta is None or meta.runtime != "uv" or no_deps:
        return
    if entry.origin == _ENTRYPOINT:
        # Instalação por pip já resolve as dependências da distribuição.
        return
    root = _pack_root(entry)
    requirements = root / meta.requirements if meta.requirements else None
    if requirements is not None and not requirements.is_file():
        raise PackMetaError(
            f"{meta.requirements} não encontrado no pack /{entry.command}"
        )
    pack_runtime.ensure_deps(entry.command, requirements, offline=offline)


def _install_archive(
    path: Path, *, force: bool, keep_backup: bool = False
) -> tuple[PackEntry, Path | None]:
    dest: Path | None = None
    backup: Path | None = None
    try:
        with zipfile.ZipFile(path) as archive:
            if "pack.json" not in archive.namelist():
                raise PackMetaError(f"{path.name} não tem pack.json na raiz")
            try:
                payload = json.loads(archive.read("pack.json"))
            except ValueError as exc:
                raise PackMetaError(f"{path.name}: pack.json inválido ({exc})") from exc
            meta = PackMeta.from_mapping(payload)
            dest = paths.packs_store_dir() / meta.command
            backup = _replace_dir(
                dest,
                force=force,
                writer=lambda tmp: archive.extractall(tmp),
                keep_backup=keep_backup,
            )
    except zipfile.BadZipFile as exc:
        raise PackMetaError(f"{path.name} não é um zip válido") from exc

    try:
        _purge_modules(meta.package)
        return _confirm(meta.command), backup
    except Exception:
        if dest is not None and not _restore_backup(dest, backup):
            shutil.rmtree(dest, ignore_errors=True)
            _discard_backup(backup)
        raise


def _install_source(
    src: Path, *, force: bool, keep_backup: bool = False
) -> tuple[PackEntry, Path | None]:
    meta = PackMeta.from_file(src / "automate-pack.json")
    root = (src / meta.source_root).resolve() if meta.source_root else src.resolve()
    if not root.is_dir():
        raise PackMetaError(f"source_root não existe: {root}")

    def write(tmp: Path) -> None:
        shutil.copytree(root, tmp, dirs_exist_ok=True)
        # Arquivos de apoio na raiz do pack (requirements.txt, README etc.)
        # ficam fora de ``source_root``; o .matepack os leva para a raiz do
        # store e a instalação por diretório precisa fazer o mesmo.
        for item in src.iterdir():
            if not item.is_file():
                continue
            if item.name in ("automate-pack.json", "pack.json"):
                continue
            if item.suffix in (".pyc", ".pyo"):
                continue
            shutil.copy2(item, tmp / item.name)
        # Skills extras ficam fora de ``source_root``; viajam no store para
        # serem anexadas à skill principal do Auto-Mate.
        skills_dir = src / "skills"
        if skills_dir.is_dir():
            shutil.copytree(skills_dir, tmp / "skills", dirs_exist_ok=True)
        # No store o conteúdo já está na raiz: source_root deixa de valer.
        store_meta = meta.to_dict()
        store_meta["source_root"] = ""
        (tmp / "pack.json").write_text(
            json.dumps(store_meta, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    dest = paths.packs_store_dir() / meta.command
    backup = _replace_dir(
        dest, force=force, writer=write, keep_backup=keep_backup
    )
    try:
        _purge_modules(meta.package)
        return _confirm(meta.command), backup
    except Exception:
        if not _restore_backup(dest, backup):
            shutil.rmtree(dest, ignore_errors=True)
            _discard_backup(backup)
        raise


def _uninstall_entrypoint(entry: PackEntry) -> None:
    """Remove a distribuição pip de um pack ``entrypoint`` (troca de origem)."""
    dist = (entry.source or "").split("==")[0].strip()
    if not dist:
        raise PackMetaError(f"não sei qual dist desinstalar para /{entry.command}")
    try:
        uv.pip_uninstall(sys.executable, dist)
    except uv.UvError as exc:
        raise PackMetaError(str(exc)[-800:]) from exc
    if entry.meta:
        _purge_modules(entry.meta.package)
    importlib_invalidate()


def _restore_entrypoint(entry: PackEntry, recorded: str) -> tuple[bool, str]:
    """Reinstala a distribuição antiga após uma troca entrypoint → store falhar."""
    dest = paths.packs_store_dir() / entry.command
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    importlib_invalidate()
    attempts: list[tuple[str, str]] = []
    if recorded and not recorded.startswith("release:"):
        attempts.append(("ref", recorded))
    if entry.source:
        attempts.append(("dist", entry.source))
    if not attempts:
        return False, f"origem anterior de /{entry.command} desconhecida"
    last_error = ""
    for kind, ref in attempts:
        try:
            if kind == "ref":
                _install_ref(ref, force=True, expected=entry.command)
            else:
                _uv_install(
                    ref,
                    no_deps=False,
                    offline=False,
                    expected=entry.command,
                    force=True,
                )
            if entry.meta:
                _purge_modules(entry.meta.package)
            return True, ""
        except (PackMetaError, PackLoadError, OSError) as exc:
            last_error = str(exc)
    return False, last_error or f"não foi possível reinstalar /{entry.command}"


def _uv_install(
    ref: str,
    *,
    no_deps: bool,
    offline: bool,
    expected: str | None = None,
    force: bool = False,
) -> PackEntry:
    before = {entry.command: entry.version for entry in discover_packs()}
    try:
        uv.pip_install(
            sys.executable,
            [ref],
            offline=offline,
            no_deps=no_deps,
        )
    except uv.UvError as exc:
        raise PackMetaError(str(exc)[-800:]) from exc

    importlib_invalidate()
    entries = discover_packs()
    new = [entry for entry in entries if entry.command not in before]
    if new:
        return new[0]
    # Reinstalação/atualização de pack já conhecido (update/--force): o comando
    # já estava em `before`, então procuramos pelo alvo esperado ou pela versão
    # que mudou.
    if expected:
        for entry in entries:
            if entry.command == expected:
                return entry
        raise PackMetaError(
            f"uv instalou {ref}, mas /{expected} não apareceu na descoberta"
        )
    if force:
        changed = [
            entry
            for entry in entries
            if before.get(entry.command) != entry.version
        ]
        if len(changed) == 1:
            return changed[0]
    raise PackMetaError("uv instalou, mas nenhum pack novo foi descoberto")


def importlib_invalidate() -> None:
    import importlib

    importlib.invalidate_caches()


def _install_ref(
    ref: str,
    *,
    force: bool = False,
    no_deps: bool = False,
    offline: bool = False,
    expected: str | None = None,
    keep_backup: bool = False,
) -> tuple[PackEntry, Path | None]:
    path = Path(ref).expanduser()
    if path.is_file() and path.suffix == ".matepack":
        return _install_archive(path, force=force, keep_backup=keep_backup)
    if path.is_dir() and (path / "automate-pack.json").is_file():
        return _install_source(path, force=force, keep_backup=keep_backup)
    if path.is_file() and path.suffix in (".whl", ".tar.gz"):
        return _uv_install(
            str(path), no_deps=no_deps, offline=offline, expected=expected, force=force
        ), None
    if ref.startswith(("git+", "http://", "https://")):
        return _uv_install(
            ref, no_deps=no_deps, offline=offline, expected=expected, force=force
        ), None
    raise PackMetaError(f"referência não reconhecida: {ref}")


# --------------------------------------------------------------------------- #
# handlers
# --------------------------------------------------------------------------- #
def list_(pack, parsed):
    try:
        entries = discover_packs()
        check_duplicates(entries)
    except (PackLoadError, ValueError) as exc:
        print(f"[red]{exc}[/red]")
        return False, {"error": str(exc)}

    ordered = sorted(entries, key=lambda item: item.command)
    if parsed.get("json"):
        payload = [
            {
                "command": entry.command,
                "version": entry.version,
                "origin": entry.origin,
                "source": entry.source,
                "api": entry.meta.api if entry.meta else "",
            }
            for entry in ordered
        ]
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return True, {"count": len(payload), "packs": payload}

    print(f"Packs descobertos ({len(ordered)}):")
    for entry in ordered:
        version = entry.version or "-"
        print(f"  /{entry.command:<14} {version:<10} {entry.origin:<10} {entry.source or '-'}")
    return True, {"count": len(ordered), "packs": [e.command for e in ordered]}


def install(pack, parsed):
    ref = str(parsed["ref"])
    try:
        entry, backup = _install_ref(
            ref,
            force=bool(parsed.get("force")),
            no_deps=bool(parsed.get("no_deps")),
            offline=bool(parsed.get("offline")),
            keep_backup=True,
        )
    except (PackMetaError, PackLoadError, OSError) as exc:
        print(f"[red]falha ao instalar: {exc}[/red]")
        return False, {"error": str(exc), "ref": ref}

    try:
        _prepare_runtime(
            entry,
            no_deps=bool(parsed.get("no_deps")),
            offline=bool(parsed.get("offline")),
        )
    except (BootstrapError, PackMetaError, OSError) as exc:
        if entry.origin == _STORE:
            if not _restore_backup(Path(entry.source), backup):
                _discard_backup(backup)
                shutil.rmtree(Path(entry.source), ignore_errors=True)
            if entry.meta:
                _purge_modules(entry.meta.package)
        print(f"[red]falha ao preparar as dependências do /{entry.command}: {exc}[/red]")
        return False, {"error": str(exc), "command": entry.command}

    _discard_backup(backup)
    _record(entry, ref)
    _sync_pack_skills()
    print(f"✅ /{entry.command} instalado ({entry.origin}: {entry.source})")
    return True, {
        "command": entry.command,
        "origin": entry.origin,
        "source": entry.source,
        "version": entry.version,
    }


def remove(pack, parsed):
    name = str(parsed["name"]).strip().lstrip("/")
    entries = _find(name)
    if not entries:
        message = f"pack não encontrado: /{name}"
        print(f"[red]{message}[/red]")
        return False, {"error": message, "command": name}

    entry = entries[0]
    try:
        if entry.origin == _STORE:
            _rmtree(Path(entry.source))
        elif entry.origin == _ENTRYPOINT:
            dist = (entry.source or "").split("==")[0]
            if not dist:
                raise PackMetaError(f"não sei qual dist desinstalar para /{name}")
            try:
                uv.pip_uninstall(sys.executable, dist)
            except uv.UvError as exc:
                raise PackMetaError(str(exc)[-800:]) from exc
        else:
            raise PackMetaError(
                f"/{name} é {entry.origin} e não pode ser removido por /pack"
            )
    except (PackMetaError, OSError) as exc:
        print(f"[red]falha ao remover: {exc}[/red]")
        return False, {"error": str(exc), "command": name}

    if entry.meta:
        _purge_modules(entry.meta.package)
    _forget(name)
    _remove_pack_skills(name)
    pack_runtime.remove_deps(name)
    if parsed.get("purge"):
        shutil.rmtree(paths.pack_state_dir(name), ignore_errors=True)

    print(f"🗑️  /{name} removido")
    return True, {"command": name, "origin": entry.origin}


def update(pack, parsed):
    from automate import update as update_cmd

    index = _read_index()
    if parsed.get("all"):
        targets = [
            entry
            for entry in discover_packs()
            if entry.command in index and entry.origin in (_STORE, _ENTRYPOINT)
        ]
    else:
        name = str(parsed.get("name") or "").strip().lstrip("/")
        if not name:
            print("[red]informe --name ou --all[/red]")
            return False, {"error": "informe --name ou --all"}
        targets = [
            entry for entry in _find(name) if entry.origin in (_STORE, _ENTRYPOINT)
        ]

    if not targets:
        print("[red]nenhum pack instalável para atualizar[/red]")
        return False, {"error": "nenhum pack instalável para atualizar"}

    packs_manifest: dict | None = None
    packs_base = ""
    manifest_error = ""
    try:
        packs_manifest, packs_base = update_cmd.load_packs_manifest()
    except update_cmd.UpdateError as exc:
        manifest_error = str(exc)

    download_dir = paths.state_dir() / "updates" / "packs"
    updated: list[str] = []
    failures: list[dict] = []
    for entry in targets:
        recorded = (index.get(entry.command) or {}).get("install_ref") or ""
        manifest_entry = None
        if packs_manifest is not None:
            raw = packs_manifest.get("packs") or {}
            manifest_entry = raw.get(entry.command) if isinstance(raw, dict) else None
        backup: Path | None = None
        entrypoint_removed = False
        try:
            if manifest_entry:
                artifact = update_cmd.download_pack(
                    manifest_entry, packs_base, download_dir
                )
                if entry.origin == _ENTRYPOINT:
                    # O .matepack vai para o store: remove a dist pip antes para
                    # não deixar dois packs com o mesmo comando (check_duplicates).
                    _uninstall_entrypoint(entry)
                    entrypoint_removed = True
                refreshed, backup = _install_ref(
                    str(artifact), force=True, keep_backup=True
                )
                ref = f"release:{entry.command}"
            elif recorded and not recorded.startswith("release:"):
                refreshed, backup = _install_ref(
                    recorded,
                    force=True,
                    expected=entry.command,
                    keep_backup=True,
                )
                ref = recorded
            else:
                reason = manifest_error or (
                    f"/{entry.command} não está no manifesto de releases"
                )
                raise PackMetaError(reason)
            _prepare_runtime(refreshed, no_deps=False, offline=False)
            _discard_backup(backup)
            _record(refreshed, ref)
        except (PackMetaError, PackLoadError, OSError, BootstrapError) as exc:
            message = str(exc)
            if entry.origin == _ENTRYPOINT and entrypoint_removed:
                restored, detail = _restore_entrypoint(entry, recorded)
                if not restored:
                    message += f"; rollback do entrypoint falhou: {detail}"
            elif backup is not None:
                dest = paths.packs_store_dir() / entry.command
                if _restore_backup(dest, backup) and entry.meta:
                    _purge_modules(entry.meta.package)
            failures.append({"command": entry.command, "error": message})
            print(f"[red]/{entry.command}: {message}[/red]")
            continue
        updated.append(refreshed.command)
        print(f"🔄 /{refreshed.command} atualizado")
        print(f"   versão: {refreshed.version or '-'}")

    if updated:
        _sync_pack_skills()
    return (not failures), {"updated": updated, "failures": failures}


def doctor(pack, parsed):
    problems: list[str] = []
    try:
        entries = discover_packs()
        check_duplicates(entries)
    except (PackLoadError, ValueError) as exc:
        print(f"[red]{exc}[/red]")
        return False, {"error": str(exc)}

    for entry in entries:
        meta = entry.meta
        if meta is None:
            continue
        try:
            if not satisfies(API_VERSION, meta.api):
                problems.append(
                    f"/{entry.command}: api {meta.api!r} incompatível com {API_VERSION}"
                )
        except PackMetaError as exc:
            problems.append(f"/{entry.command}: {exc}")
        if meta.platform and meta.platform != sys.platform:
            problems.append(
                f"/{entry.command}: exige {meta.platform} (atual {sys.platform})"
            )
        if meta.runtime == "uv":
            if entry.origin == _ENTRYPOINT:
                problems.append(
                    f"/{entry.command}: runtime='uv' não é suportado em "
                    "instalação por pip (use .matepack)"
                )
            else:
                requirements = (
                    _pack_root(entry) / meta.requirements
                    if meta.requirements
                    else None
                )
                if not pack_runtime.installed(entry.command):
                    problems.append(
                        f"/{entry.command}: dependências do pack ausentes; rode "
                        f"/dev deps --name {entry.command} (ou /pack install --force)"
                    )
                elif not pack_runtime.current(entry.command, requirements):
                    problems.append(
                        f"/{entry.command}: dependências desatualizadas; rode "
                        f"/dev deps --name {entry.command} --force"
                    )

    if parsed.get("rebuild"):
        _rebuild_index(entries)
        print("índice reconstruído")

    print(f"Packs: {len(entries)}; problemas: {len(problems)}")
    for problem in problems:
        print(f"  - {problem}")
    return not problems, {
        "count": len(entries),
        "problems": problems,
        "commands": [entry.command for entry in entries],
    }


def _rebuild_index(entries: list[PackEntry]) -> None:
    previous = _read_index()
    data = {
        entry.command: {
            "origin": entry.origin,
            "source": entry.source,
            "version": entry.version,
            "install_ref": (previous.get(entry.command) or {}).get("install_ref", ""),
        }
        for entry in entries
        if entry.origin in (_STORE, _ENTRYPOINT)
    }
    _write_index(data)
