"""Conversão de páginas HTML em Markdown.

As dependências (``beautifulsoup4``/``markdownify``) são importadas sob demanda:
sem elas, o CLI continua carregando e só o handler que usa a conversão falha.
"""

from __future__ import annotations

import re
from datetime import datetime

REMOVED_TAGS = ("script", "style", "nav", "footer", "aside")


def page_to_markdown(
    html: str, *, fallback_title: str = ""
) -> tuple[str, str] | None:
    """Devolve ``(title, markdown)`` ou ``None`` quando a página não tem body."""
    try:
        from bs4 import BeautifulSoup
        from markdownify import markdownify as md
    except ImportError as exc:
        raise RuntimeError(
            "conversão HTML→Markdown exige 'uv pip install -r requirements-web.txt'"
        ) from exc

    soup = BeautifulSoup(html or "", "html.parser")

    title = (
        soup.title.string.strip()
        if soup.title and soup.title.string
        else fallback_title
    )

    for tag in soup.find_all(list(REMOVED_TAGS)):
        tag.decompose()

    body = soup.body
    if not body:
        return None

    return title, md(str(body), heading_style="ATX")


def sanitize_filename(text: str) -> str:
    """Nome de arquivo estável a partir do título da página."""
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9\u00c0-\u024f\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-+", "-", text)
    return text.strip("-") or "pagina"


def save_markdown(title: str, markdown_text: str, fmt: str = "md") -> str:
    """Grava ``# titulo`` + conteúdo no diretório atual e devolve o caminho."""
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    filepath = f"{sanitize_filename(title)}-{timestamp}.{fmt}"
    with open(filepath, "w", encoding="utf-8") as fh:
        fh.write(f"# {title}\n\n{markdown_text}")
    return filepath
