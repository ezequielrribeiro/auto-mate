"""Atualização do núcleo e dos packs via ``release.json``.

O núcleo e os packs têm releases separados. O ``release.json`` do núcleo aponta
para o manifesto dos packs (``packs_release``); ``auto-mate update --packs`` lê
esse manifesto e instala os ``.matepack``.

No Windows o núcleo é substituído por um helper PowerShell destacado, porque o
próprio ``auto-mate.exe``/MCP pode manter arquivos abertos. Nos demais sistemas
a atualização roda em processo.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from automate import paths, uv, version

DEFAULT_MANIFEST = (
    "https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/release.json"
)
DEFAULT_PACKS_MANIFEST = (
    "https://github.com/ezequielrribeiro/auto-mate-packs/releases/latest/download/release.json"
)
ENV_MANIFEST = "AUTOMATE_RELEASE_URL"
ENV_PACKS_MANIFEST = "AUTOMATE_PACKS_RELEASE"


class UpdateError(RuntimeError):
    """Falha de atualização."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_url(value: str) -> bool:
    return value.startswith(("http://", "https://"))


def _manifest_base(source: str) -> str:
    if _is_url(source):
        return source.rsplit("/", 1)[0]
    path = Path(source).expanduser()
    return str(path if path.is_dir() else path.parent)


def _read_manifest(source: str, *, label: str = "manifesto") -> tuple[dict, str]:
    base = _manifest_base(source)
    if _is_url(source):
        try:
            with urllib.request.urlopen(source, timeout=30) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - mensagem amigável
            raise UpdateError(f"falha ao ler o {label} {source}: {exc}") from exc
    else:
        path = Path(source).expanduser()
        if path.is_dir():
            path = path / "release.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise UpdateError(f"{label} inválido ({path}): {exc}") from exc
    if not isinstance(data, dict):
        raise UpdateError(f"{label} inválido: esperado um objeto JSON")
    return data, base


def load_manifest(source: str | None = None) -> tuple[dict, str]:
    """Lê o ``release.json`` do núcleo e devolve (dados, base)."""
    source = source or os.environ.get(ENV_MANIFEST) or DEFAULT_MANIFEST
    data, base = _read_manifest(source, label="manifesto do núcleo")
    if not data.get("version"):
        raise UpdateError("manifesto do núcleo sem 'version'")
    return data, base


def load_packs_manifest(
    core_manifest: dict | None = None,
    source: str | None = None,
) -> tuple[dict, str]:
    """Lê o ``release.json`` dos packs (do core ou de uma URL explícita)."""
    core_manifest = core_manifest or {}
    source = (
        source
        or os.environ.get(ENV_PACKS_MANIFEST)
        or str(core_manifest.get("packs_release") or "")
        or DEFAULT_PACKS_MANIFEST
    )
    data, base = _read_manifest(source, label="manifesto dos packs")
    if not isinstance(data.get("packs"), dict):
        raise UpdateError("manifesto dos packs sem 'packs'")
    return data, base


def _download(name: str, base: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if _is_url(base):
        url = base.rstrip("/") + "/" + name
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                dest.write_bytes(response.read())
        except Exception as exc:  # noqa: BLE001
            raise UpdateError(f"falha ao baixar {url}: {exc}") from exc
    else:
        source = Path(base) / name
        if not source.is_file():
            raise UpdateError(f"artefato ausente: {source}")
        shutil.copy2(source, dest)
    return dest


def _artifact(entry: dict, key: str) -> tuple[str, str]:
    name = str(entry.get(key) or "")
    if not name:
        raise UpdateError(f"manifesto sem {key}")
    return name, str(entry.get("sha256") or "")


def _verify(path: Path, expected: str) -> None:
    if not expected:
        return
    actual = _sha256(path)
    if actual.lower() != expected.lower():
        raise UpdateError(f"hash inválido para {path.name}: {actual}")


def _update_folder(version_name: str) -> Path:
    folder = paths.state_dir() / "updates" / version_name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _download_core(manifest: dict, base: str) -> tuple[Path, Path]:
    folder = _update_folder(str(manifest["version"]))
    core = manifest.get("core") or {}
    wheel_name, wheel_sha = _artifact(core, "wheel")
    wheel = _download(wheel_name, base, folder / wheel_name)
    _verify(wheel, wheel_sha)
    (folder / "release.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return folder, wheel


def _download_packs(manifest: dict, base: str, folder: Path) -> list[Path]:
    packs: list[Path] = []
    for _name, entry in sorted((manifest.get("packs") or {}).items()):
        file_name, file_sha = _artifact(entry, "file")
        target = _download(file_name, base, folder / file_name)
        _verify(target, file_sha)
        packs.append(target)
    (folder / "packs-release.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return packs


def _download_version(manifest: dict, base: str) -> tuple[Path, Path, list[Path]]:
    """Compatibilidade: baixa núcleo + packs do manifesto legado."""
    folder, wheel = _download_core(manifest, base)
    packs = _download_packs(manifest, base, folder) if manifest.get("packs") else []
    return folder, wheel, packs


def _install_core(wheel: Path, manifest: dict) -> None:
    if os.name == "nt":
        # Chamado pelo helper depois que o processo atual sair.
        pass
    python = str(manifest.get("python") or "3.12")
    uv.tool_install(wheel, python=python, force=True)


def _cli() -> str:
    path = uv.cli_path()
    if path is not None:
        return str(path)
    return sys.executable


def _install_packs(packs: list[Path]) -> None:
    if not packs:
        return
    cli = _cli()
    names = {"auto-mate", "auto-mate.exe", "auto-mate.cmd", "mate", "mate.exe", "mate.cmd"}
    base = (
        [cli, "/pack", "install"]
        if Path(cli).name.lower() in names
        else [sys.executable, "-m", "automate", "/pack", "install"]
    )
    for pack in packs:
        process = subprocess.run(
            [*base, "--ref", str(pack), "--force"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if process.returncode != 0:
            detail = (process.stderr or process.stdout or "").strip()[-800:]
            raise UpdateError(f"falha ao instalar {pack.name}: {detail}")


def _save_previous(folder: Path) -> None:
    previous = paths.state_dir() / "updates" / "previous"
    shutil.rmtree(previous, ignore_errors=True)
    previous.mkdir(parents=True, exist_ok=True)
    for name in ("release.json", "packs-release.json"):
        source = folder / name
        if source.is_file():
            shutil.copy2(source, previous / name)
    for item in folder.iterdir():
        if item.is_file() and item.suffix in (".whl", ".matepack"):
            shutil.copy2(item, previous / item.name)


def _apply(manifest: dict, base: str, *, core: bool, packs: bool, dry_run: bool) -> int:
    if dry_run:
        print(f"atualizaria para {manifest['version']} (core={core}, packs={packs})")
        return 0

    folder, wheel = _download_core(manifest, base)
    pack_files: list[Path] = []
    if packs:
        packs_manifest, packs_base = load_packs_manifest(manifest)
        pack_files = _download_packs(packs_manifest, packs_base, folder)

    _save_previous(folder)
    if core:
        _install_core(wheel, manifest)
    if packs:
        _install_packs(pack_files)

    # Reaplica skill/MCP e valida com o CLI novo.
    cli = _cli()
    subprocess.run(
        [cli, "setup", "--agents", "auto", "--mcp", "off", "--force"],
        capture_output=True,
        text=True,
    )
    subprocess.run([cli, "doctor"], capture_output=True, text=True)
    print(f"Auto-Mate atualizado para {manifest['version']} ({folder})")
    return 0


def _windows_delegate(manifest: dict, base: str, *, version_arg: str | None) -> int:
    """Baixa o instalador e delega a substituição para um processo separado."""
    folder, _wheel = _download_core(manifest, base)
    installer_name = str(manifest.get("installer") or "install.ps1")
    installer = _download(installer_name, base, folder / installer_name)
    log = paths.state_dir() / "updates" / f"update-{manifest['version']}.log"
    command = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(installer),
        "-Update",
        "-From",
        str(folder),
    ]
    if version_arg:
        command += ["-Version", version_arg]
    with log.open("a", encoding="utf-8") as handle:
        subprocess.Popen(
            command,
            stdout=handle,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
    print(f"atualização iniciada em segundo plano; log: {log}")
    print("feche o terminal atual e abra outro ao final.")
    return 0


def _rollback(dry_run: bool = False) -> int:
    previous = paths.state_dir() / "updates" / "previous"
    manifest_path = previous / "release.json"
    if not manifest_path.is_file():
        raise UpdateError("nenhuma versão anterior guardada")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if dry_run:
        print(f"reverteria para {manifest.get('version')}")
        return 0
    wheel = next(previous.glob("*.whl"), None)
    if wheel is None:
        raise UpdateError("wheel da versão anterior ausente")
    if os.name == "nt":
        return _windows_delegate(
            manifest, str(previous), version_arg=str(manifest.get("version"))
        )
    _install_core(wheel, manifest)
    _install_packs(sorted(previous.glob("*.matepack")))
    cli = _cli()
    subprocess.run([cli, "setup", "--agents", "auto", "--mcp", "off", "--force"])
    subprocess.run([cli, "doctor"])
    print(f"rollback para {manifest.get('version')} concluído")
    return 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auto-mate update")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--core", action="store_true")
    parser.add_argument("--packs", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--version", default=None)
    parser.add_argument("--from", dest="source", default=None)
    parser.add_argument("--rollback", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.rollback:
            return _rollback(dry_run=args.dry_run)
        manifest, base = load_manifest(args.source)
        latest = str(manifest.get("version"))
        if args.version:
            if latest != args.version:
                raise UpdateError(
                    f"manifesto aponta {latest}, mas --version pediu {args.version}"
                )
        if args.check:
            same = latest == version.__version__
            print(f"atual: {version.__version__}; disponível: {latest}")
            return 0 if same else 2
        core = args.core or args.all or not args.packs
        packs = args.packs or args.all or not args.core
        if os.name == "nt" and not args.dry_run:
            return _windows_delegate(manifest, base, version_arg=args.version)
        return _apply(manifest, base, core=core, packs=packs, dry_run=args.dry_run)
    except (UpdateError, uv.UvError) as exc:
        print(f"[red]{exc}[/red]")
        return 1


__all__ = [
    "DEFAULT_MANIFEST",
    "DEFAULT_PACKS_MANIFEST",
    "UpdateError",
    "load_manifest",
    "load_packs_manifest",
    "run",
]
