"""Mede o custo de contexto da skill e do MCP.

Uso:
    python scripts/measure_context.py [--check] [--json]

Sem ``tiktoken`` instalado, usa a aproximação ``chars / 3.7``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "src" / "automate" / "skills" / "automate"
BUDGETS = {
    "skill_metadata": 120,
    "skill_body": 900,
    "skill_reference": 2000,
    "mcp_tools_full": 600,
    "mcp_tools_lite": 350,
}


def _encoder():
    try:
        import tiktoken

        return lambda text: len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:
        return lambda text: math.ceil(len(text) / 3.7)


def _frontmatter_and_body(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[:end], text[end + 4 :]
    return "", text


def measure() -> dict:
    count = _encoder()
    front, body = _frontmatter_and_body(SKILL / "SKILL.md")
    result = {
        "skill_metadata": count(front),
        "skill_body": count(body),
        "references": {},
    }
    for path in sorted((SKILL / "references").glob("*.md")):
        result["references"][path.name] = count(path.read_text(encoding="utf-8"))
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from automate.mcp import server

        full = json.dumps(server._tools(config={}, mode="full"), ensure_ascii=False)
        lite = json.dumps(server._tools(config={}, mode="lite"), ensure_ascii=False)
        result["mcp_tools_full"] = count(full)
        result["mcp_tools_lite"] = count(lite)
    except Exception as exc:  # noqa: BLE001 - medição não derruba
        result["mcp_error"] = str(exc)
    return result


def check(result: dict) -> list[str]:
    problems = []
    if result.get("skill_metadata", 0) > BUDGETS["skill_metadata"]:
        problems.append("skill metadata acima do orçamento")
    if result.get("skill_body", 0) > BUDGETS["skill_body"]:
        problems.append("skill body acima do orçamento")
    for name, tokens in (result.get("references") or {}).items():
        if tokens > BUDGETS["skill_reference"]:
            problems.append(f"reference {name} acima do orçamento")
    if result.get("mcp_tools_full", 0) > BUDGETS["mcp_tools_full"]:
        problems.append("schemas MCP full acima do orçamento")
    if result.get("mcp_tools_lite", 0) > BUDGETS["mcp_tools_lite"]:
        problems.append("schemas MCP lite acima do orçamento")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/measure_context.py")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = measure()
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"skill metadata: {result['skill_metadata']} tokens")
        print(f"skill body:     {result['skill_body']} tokens")
        for name, tokens in (result.get("references") or {}).items():
            print(f"  {name}: {tokens} tokens")
        if "mcp_tools_full" in result:
            print(f"mcp full:       {result['mcp_tools_full']} tokens")
            print(f"mcp lite:       {result['mcp_tools_lite']} tokens")
    if args.check:
        problems = check(result)
        for problem in problems:
            print(f"[!] {problem}", file=sys.stderr)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
