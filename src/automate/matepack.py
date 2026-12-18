"""Formato ``.matepack``: pacote de plugin instalável sem pip.

O arquivo é um zip com ``pack.json`` na raiz (metadados com ``source_root``
vazio) e o conteúdo da package do pack. ``/pack install --ref x.matepack``
extrai direto no store.
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

STORE_FILE = "pack.json"
META_FILE = "automate-pack.json"
SKIP_PARTS = {"__pycache__", "build", "dist", ".venv", "vendor", ".pytest_cache"}


def _skip(path: Path, base: Path) -> bool:
    """Ignora lixo de build usando só as partes *relativas* a ``base``.

    O caminho absoluto do checkout pode conter ``build``/``dist``/``vendor``
    (ex.: ``C:\\ci\\build\\pack``) e não pode descartar o pack inteiro.
    """
    if path.suffix in (".pyc", ".pyo"):
        return True
    try:
        parts = path.relative_to(base).parts
    except ValueError:
        parts = path.parts
    if SKIP_PARTS & set(parts):
        return True
    return any(part.endswith((".egg-info", ".dist-info")) for part in parts)


def build(source_dir: str | Path, out_path: str | Path | None = None) -> Path:
    """Empacota ``packs/<nome>`` num ``.matepack`` e devolve o caminho."""
    source = Path(source_dir).resolve()
    meta_file = source / META_FILE
    if not meta_file.is_file():
        raise ValueError(f"{source} não tem {META_FILE}")

    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or not meta.get("command"):
        raise ValueError(f"{META_FILE} inválido em {source}")

    root = source / (meta.get("source_root") or ".")
    if not root.is_dir():
        raise ValueError(f"source_root não existe: {root}")

    meta = dict(meta)
    meta["source_root"] = ""
    version = meta.get("version") or "0.0.0"
    if out_path is None:
        out_path = source / "dist" / f"{meta['command']}-{version}.matepack"
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            STORE_FILE,
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        )
        for path in sorted(root.rglob("*")):
            if not path.is_file() or _skip(path, root):
                continue
            archive.write(path, path.relative_to(root).as_posix())
        # Arquivos de apoio na raiz do pack (requirements.txt, install.ps1,
        # README, licenças...). O store os mantém ao lado do pack.json.
        for path in sorted(source.iterdir()):
            if not path.is_file() or path.name in (META_FILE, STORE_FILE):
                continue
            if path.suffix in (".pyc", ".pyo"):
                continue
            archive.write(path, path.name)
        # Skills extras do pack: viajam no .matepack e são instaladas ao lado
        # da skill principal do Auto-Mate.
        skills_dir = source / "skills"
        if skills_dir.is_dir():
            for path in sorted(skills_dir.rglob("*")):
                if not path.is_file() or _skip(path, source):
                    continue
                archive.write(path, path.relative_to(source).as_posix())

    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="automate-matepack")
    parser.add_argument("source", help="diretório do pack (ex.: packs/dev)")
    parser.add_argument("-o", "--out", default=None, help="arquivo .matepack")
    args = parser.parse_args(argv)

    target = build(args.source, args.out)
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
