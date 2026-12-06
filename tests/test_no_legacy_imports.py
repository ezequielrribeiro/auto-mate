"""Guarda-corpo do rename: nenhum módulo do SDK volta a importar ``core``."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPORT = re.compile(r"^\s*(?:from|import)\s+core\b", re.M)
SKIP = {".venv", "vendor", "__pycache__"}


def test_nada_em_src_importa_core():
    offenders = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "src").rglob("*.py")
        if not (SKIP & set(path.parts))
        and IMPORT.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders
