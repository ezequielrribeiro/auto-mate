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
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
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


def _safe_name(name: str) -> str:
    """Nome de artefato do manifesto: só nome simples, sem caminho."""
    text = str(name or "")
    if (
        not text
        or text in (".", "..")
        or len(text) > 160
        or any(ch in text for ch in ('/', "\\", ":", "\x00"))
        or text != text.strip()
    ):
        raise UpdateError(f"nome de artefato inválido no manifesto: {name!r}")
    return text


def _safe_component(value: str, fallback: str = "latest") -> str:
    """Componente de caminho seguro para versão (``updates/<versão>``, logs)."""
    text = re.sub(r"[^0-9A-Za-z._-]+", "_", str(value or "")).strip("._-")
    return text or fallback


def _require_https(url: str, *, label: str) -> None:
    if _is_url(url) and not url.lower().startswith("https://"):
        raise UpdateError(f"{label} precisa usar HTTPS: {url}")


def _manifest_base(source: str) -> str:
    if _is_url(source):
        return source.rsplit("/", 1)[0]
    path = Path(source).expanduser()
    return str(path if path.is_dir() else path.parent)


def _read_manifest(source: str, *, label: str = "manifesto") -> tuple[dict, str]:
    _require_https(source, label=label)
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
    name = _safe_name(name)
    _require_https(base, label="origem dos artefatos")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if _is_url(base):
        url = base.rstrip("/") + "/" + urllib.parse.quote(name)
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
    return _safe_name(name), str(entry.get("sha256") or "")


def _verify(path: Path, expected: str) -> None:
    if not expected:
        raise UpdateError(f"manifesto sem sha256 para {path.name}")
    actual = _sha256(path)
    if actual.lower() != expected.lower():
        raise UpdateError(f"hash inválido para {path.name}: {actual}")


def _update_folder(version_name: str) -> Path:
    folder = paths.state_dir() / "updates" / _safe_component(version_name)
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


def download_pack(entry: dict, base: str, folder: Path) -> Path:
    """Baixa e valida um ``.matepack`` de uma entrada do manifesto de packs."""
    file_name, file_sha = _artifact(entry, "file")
    target = _download(file_name, base, folder / file_name)
    _verify(target, file_sha)
    return target


def _download_packs(manifest: dict, base: str, folder: Path) -> list[Path]:
    packs: list[Path] = []
    for _name, entry in sorted((manifest.get("packs") or {}).items()):
        packs.append(download_pack(entry, base, folder))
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
    """Guarda o bundle da versão atualmente instalada para rollback.

    ``folder`` é a pasta da versão nova; nunca copiamos o manifesto/artefatos
    dela para ``previous``. O que vale é a pasta ``updates/<versão atual>``,
    que pode conter o wheel e os manifests usados na instalação anterior.
    """
    previous = paths.state_dir() / "updates" / "previous"
    current = paths.state_dir() / "updates" / version.__version__
    try:
        if current.resolve() == folder.resolve():
            return
    except OSError:
        pass
    shutil.rmtree(previous, ignore_errors=True)
    previous.mkdir(parents=True, exist_ok=True)
    if not current.is_dir():
        return
    for name in ("release.json", "packs-release.json"):
        source = current / name
        if source.is_file():
            shutil.copy2(source, previous / name)
    for item in current.iterdir():
        if item.is_file() and item.suffix in (".whl", ".matepack"):
            shutil.copy2(item, previous / item.name)
    installer = next(
        (path for path in (current / "install.ps1", folder / "install.ps1") if path.is_file()),
        None,
    )
    if installer is not None:
        saved = previous / "install.ps1"
        shutil.copy2(installer, saved)
        manifest_path = previous / "release.json"
        if manifest_path.is_file():
            try:
                previous_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except ValueError:
                previous_manifest = {}
            if isinstance(previous_manifest, dict):
                previous_manifest["installer"] = saved.name
                previous_manifest["installer_sha256"] = _sha256(saved)
                manifest_path.write_text(
                    json.dumps(previous_manifest, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )


def _apply(manifest: dict, base: str, *, core: bool, packs: bool, dry_run: bool) -> int:
    if dry_run:
        print(f"atualizaria para {manifest['version']} (core={core}, packs={packs})")
        return 0

    folder = _update_folder(str(manifest["version"]))
    wheel: Path | None = None
    if core:
        folder, wheel = _download_core(manifest, base)
    pack_files: list[Path] = []
    if packs:
        packs_manifest, packs_base = load_packs_manifest(manifest)
        pack_files = _download_packs(packs_manifest, packs_base, folder)

    if core:
        _save_previous(folder)
    if core and wheel is not None:
        _install_core(wheel, manifest)
    if packs:
        _install_packs(pack_files)

    # Reaplica skill/MCP e valida com o CLI novo.
    cli = _cli()
    setup = subprocess.run(
        [cli, "setup", "--agents", "auto", "--mcp", "off", "--force"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if setup.returncode != 0:
        detail = (setup.stderr or setup.stdout or "").strip()[-800:]
        raise UpdateError(f"setup falhou após atualizar: {detail or setup.returncode}")
    doctor = subprocess.run(
        [cli, "doctor"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if doctor.returncode != 0:
        detail = (doctor.stderr or doctor.stdout or "").strip()[-800:]
        raise UpdateError(f"doctor falhou após atualizar: {detail or doctor.returncode}")
    target = "Auto-Mate" if core else "Packs"
    print(f"{target} atualizado(s) para {manifest['version']} ({folder})")
    return 0


def _spawn_flags() -> int:
    """Flags do processo do instalador.

    ``DETACHED_PROCESS`` não serve: nesta build do Windows o filho sai com 0
    sem executar o script (log de 0 byte). ``CREATE_NO_WINDOW`` cria o processo
    sem janela e ele sobrevive ao exit do CLI.
    """
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _delegate_command(
    installer: Path,
    folder: Path,
    *,
    core: bool,
    packs: bool,
    version: str | None = None,
) -> list[str]:
    """Comando do ``install.ps1`` com o escopo pedido (``--core``/``--packs``)."""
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
    if not packs:
        command.append("-NoPacks")
    if not core:
        command.append("-NoCore")
    if version:
        command += ["-Version", str(version)]
    return command


def _needs_windows_delegate(
    *, core: bool, dry_run: bool, nt: bool | None = None
) -> bool:
    """Só a troca do núcleo precisa de processo separado (o exe fica travado)."""
    if nt is None:
        nt = os.name == "nt"
    return bool(nt and core and not dry_run)


def _log_tail(path: Path, limit: int = 1200) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    return text[-limit:]


def _mcp_processes() -> list[dict]:
    """Lista processos do servidor MCP em execução (Windows)."""
    if os.name != "nt":
        return []
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$p = Get-CimInstance Win32_Process | Where-Object { "
        "$_.Name -ieq 'automate-mcp.exe' -or "
        "($_.Name -ieq 'python.exe' -and $_.CommandLine -match '(-m\\s+automate\\.mcp)')"
        "} | ForEach-Object { [pscustomobject]@{ pid=[int]$_.ProcessId; name=[string]$_.Name } };"
        "if ($p) { @($p) | ConvertTo-Json -Compress }"
    )
    try:
        process = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    raw = (process.stdout or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    result: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            pid = int(item.get("pid"))
        except (TypeError, ValueError):
            continue
        if pid == os.getpid():
            continue
        result.append({"pid": pid, "name": str(item.get("name") or "automate-mcp.exe")})
    return result


def _warn_mcp_termination(processes: list[dict]) -> None:
    """Avisa o usuário que os servidores MCP serão encerrados no update."""
    if not processes:
        return
    print(
        "Aviso: o(s) servidor(es) MCP do Auto-Mate em execução serão encerrados "
        "para atualizar o núcleo:"
    )
    for item in processes:
        print(f"  - {item['name']} (PID {item['pid']})")
    print(
        "Os agentes reconectam o MCP na próxima chamada; se necessário, "
        "reinicie o agente."
    )


def _windows_delegate(
    manifest: dict,
    base: str,
    *,
    core: bool = True,
    packs: bool = True,
    version_arg: str | None = None,
    rollback: bool = False,
) -> int:
    """Delega a substituição do núcleo a um processo separado e supervisiona.

    O stdin vai para ``DEVNULL`` porque um handle inválido (agente/GUI) faz o
    ``Popen`` falhar com ``WinError 50``. O comando aguarda o helper concluir
    (acompanhando log/status) e devolve o exit code real; o ``install.ps1``
    encerra os servidores MCP que estejam travando o ambiente do uv tool.
    """
    if rollback:
        folder = Path(base)
        installer_name = _safe_name(str(manifest.get("installer") or "install.ps1"))
        installer = folder / installer_name
        if not installer.is_file():
            raise UpdateError(f"instalador da versão anterior ausente: {installer}")
        expected_installer = str(manifest.get("installer_sha256") or "")
        if expected_installer:
            _verify(installer, expected_installer)
        command = [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(installer),
            "-Rollback",
        ]
        if not packs:
            command.append("-NoPacks")
    else:
        folder, _wheel = _download_core(manifest, base)
        installer_name = _safe_name(str(manifest.get("installer") or "install.ps1"))
        installer = _download(installer_name, base, folder / installer_name)
        expected_installer = str(manifest.get("installer_sha256") or "")
        if expected_installer:
            _verify(installer, expected_installer)
        elif _is_url(base):
            raise UpdateError("manifesto sem installer_sha256 para o instalador")
        command = _delegate_command(
            installer, folder, core=core, packs=packs, version=version_arg
        )
    updates = paths.state_dir() / "updates"
    updates.mkdir(parents=True, exist_ok=True)
    version_name = _safe_component(str(manifest.get("version") or "latest"))
    prefix = "rollback" if rollback else "update"
    log = updates / f"{prefix}-{version_name}.log"
    pid_file = updates / f"{prefix}-{version_name}.pid"

    _warn_mcp_termination(_mcp_processes())

    try:
        with log.open("a", encoding="utf-8") as handle:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=handle,
                stderr=subprocess.STDOUT,
                creationflags=_spawn_flags(),
                close_fds=True,
            )
    except OSError as exc:
        raise UpdateError(f"não foi possível iniciar o instalador: {exc}") from exc

    pid_file.write_text(str(process.pid), encoding="utf-8")
    print(f"instalador iniciado (PID {process.pid}); log: {log}")

    try:
        timeout = float(os.environ.get("AUTOMATE_UPDATE_TIMEOUT") or 900)
    except ValueError:
        timeout = 900.0
    deadline = time.monotonic() + max(timeout, 5.0)
    code = None
    while time.monotonic() < deadline:
        time.sleep(0.1)
        code = process.poll()
        if code is not None:
            break

    if code is None:
        print(
            f"falha: o instalador ainda está em execução após {timeout:g}s; "
            f"acompanhe o log em {log}"
        )
        return 1

    detail = _log_tail(log)
    if code != 0 or not detail:
        print(
            f"falha: o instalador terminou com código {code} sem concluir "
            f"({detail or 'log vazio'})"
        )
        return code if isinstance(code, int) and code > 0 else 1
    print(detail)
    return 0


def _rollback(dry_run: bool = False) -> int:
    previous = paths.state_dir() / "updates" / "previous"
    manifest_path = previous / "release.json"
    if not manifest_path.is_file():
        raise UpdateError("nenhuma versão anterior guardada")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UpdateError(f"release.json anterior inválido: {exc}") from exc
    if not isinstance(manifest, dict):
        raise UpdateError("release.json anterior inválido: esperado um objeto JSON")
    if dry_run:
        print(f"reverteria para {manifest.get('version')}")
        return 0
    wheel = next(previous.glob("*.whl"), None)
    if wheel is None:
        raise UpdateError("wheel da versão anterior ausente")
    if os.name == "nt":
        return _windows_delegate(
            manifest,
            str(previous),
            core=True,
            packs=True,
            version_arg=str(manifest.get("version")),
            rollback=True,
        )
    _install_core(wheel, manifest)
    _install_packs(sorted(previous.glob("*.matepack")))
    cli = _cli()
    setup = subprocess.run(
        [cli, "setup", "--agents", "auto", "--mcp", "off", "--force"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if setup.returncode != 0:
        detail = (setup.stderr or setup.stdout or "").strip()[-800:]
        raise UpdateError(f"setup falhou após rollback: {detail or setup.returncode}")
    doctor = subprocess.run(
        [cli, "doctor"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if doctor.returncode != 0:
        detail = (doctor.stderr or doctor.stdout or "").strip()[-800:]
        raise UpdateError(f"doctor falhou após rollback: {detail or doctor.returncode}")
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
        if _needs_windows_delegate(core=core, dry_run=args.dry_run):
            return _windows_delegate(
                manifest, base, core=core, packs=packs, version_arg=args.version
            )
        return _apply(manifest, base, core=core, packs=packs, dry_run=args.dry_run)
    except (UpdateError, uv.UvError) as exc:
        print(f"[red]{exc}[/red]")
        return 1


__all__ = [
    "DEFAULT_MANIFEST",
    "DEFAULT_PACKS_MANIFEST",
    "UpdateError",
    "download_pack",
    "load_manifest",
    "load_packs_manifest",
    "run",
]
