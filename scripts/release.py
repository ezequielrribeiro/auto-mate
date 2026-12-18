"""Monta a release do núcleo: wheel/sdist, instalador e release.json.

Os packs são publicados pelo repositório ``auto-mate-packs``. O manifesto do
núcleo aponta para o ``release.json`` mais recente dos packs em
``packs_release``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from automate.version import __version__  # noqa: E402

PYTHON_PIN = "3.12"
REPO = "ezequielrribeiro/auto-mate"
PACKS_REPO = "ezequielrribeiro/auto-mate-packs"
PACKS_RELEASE = f"https://github.com/{PACKS_REPO}/releases/latest/download/release.json"


def _run(command: list[str], cwd: Path) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=str(cwd), check=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_core(python: str, dest: Path) -> None:
    _run([python, "-m", "build", "--outdir", str(dest)], ROOT)


def build_manifest(dest: Path) -> Path:
    wheel = dest / f"automate-{__version__}-py3-none-any.whl"
    if not wheel.is_file():
        candidates = sorted(dest.glob("automate-*.whl"))
        if not candidates:
            raise SystemExit(f"wheel não encontrado em {dest}")
        wheel = candidates[-1]
    installer = dest / "install.ps1"
    source_installer = ROOT / "install.ps1"
    if source_installer.is_file():
        shutil.copy2(source_installer, installer)
    manifest = {
        "schema": 2,
        "version": __version__,
        "python": PYTHON_PIN,
        "installer": "install.ps1",
        "installer_sha256": _sha256(installer) if installer.is_file() else "",
        "core": {
            "wheel": wheel.name,
            "sha256": _sha256(wheel),
        },
        "packs_release": PACKS_RELEASE,
        "notes": "",
    }
    target = dest / "release.json"
    target.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"release.json: {target.name}", flush=True)
    return target


def checksums(dest: Path) -> Path:
    lines = []
    for path in sorted(dest.iterdir()):
        if path.is_file() and path.name != "SHA256SUMS":
            digest = _sha256(path)
            lines.append(f"{digest}  {path.name}")
    target = dest / "SHA256SUMS"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/release.py")
    parser.add_argument("--python", default=sys.executable, help="interpretador do build")
    parser.add_argument("--out", default="dist", help="diretório de artefatos")
    parser.add_argument("--clean", action="store_true", help="limpa o destino antes")
    parser.add_argument("--skip-core", action="store_true")
    args = parser.parse_args(argv)

    dest = (ROOT / args.out).resolve()
    if args.clean and dest.is_dir():
        for item in dest.iterdir():
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    dest.mkdir(parents=True, exist_ok=True)

    print(f"auto-mate {__version__} -> {dest}", flush=True)
    if not args.skip_core:
        build_core(args.python, dest)
    build_manifest(dest)
    sums = checksums(dest)
    print(f"checksums: {sums}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
