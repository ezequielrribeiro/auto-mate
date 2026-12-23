"""Política global do servidor MCP (intents e restrições).

Funções puras: não importam handlers nem o registro de comandos. A ordem de
resolução (a primeira que casar vence) é:

1. bloqueio fixo (``/docker shell``, ``/dev run watch`` e equivalentes), que
   nenhuma configuração de pack libera;
2. ``mcp.commands`` do ``automate.json`` (com overlay local);
3. padrões embutidos (somente comandos versionados no repositório);
4. ``mcp.default_intent`` (padrão ``write``; comando desconhecido nunca é
   ``read``).

Intents: ``read``, ``write``, ``destructive`` e ``denied``. Escrita só executa
com ``mcp.allow_write``; ``destructive`` exige também ``mcp.allow_destructive``.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

INTENTS = ("read", "write", "destructive", "denied")

DEFAULT_TIMEOUT = 900.0
DEFAULT_MAX_TIMEOUT = 1800.0
DEFAULT_MAX_CHARS = 60_000

_RULE_KEYS = (
    ("denied_when", "denied"),
    ("destructive_when", "destructive"),
    ("read_when", "read"),
    ("write_when", "write"),
)

_RELEASE_HINT = "negado por padrão; libere em mcp.commands do automate.json"

# Tarefas de leitura do catálogo (inclui as que geram artefatos do mapa).
_READ_RUNS = (
    "run code:skeleton",
    "run code:search",
    "run code:read",
    "run code:outline",
    "run code:symbol",
    "run code:brief",
    "run code:recall",
    "run code:callers",
    "run code:blast",
    "run code:notes",
    "run db:snapshot",
    "run db:schema",
    "run db:query",
    "run db:links",
    "run context:pack",
    "run knowledge:verify",
    "run knowledge:evals",
    "run audit:verify",
    "run graph:stats",
    "run env:check",
    "run prompt",
)

# Classificações embutidas. Comandos privados de cada instalação entram só pelo
# ``mcp.commands``, nunca aqui.
BUILTIN = {
    "/help": {"default": "read"},
    "/pack": {
        "default": "write",
        "read_when": ["list", "doctor"],
        "destructive_when": ["remove"],
    },
    "/brain": {
        "default": "write",
        "read_when": [
            "resume",
            "search",
            "note list",
            "note show",
            "links",
            "verify",
            "projects",
        ],
        "destructive_when": ["note delete"],
    },
    "/docker": {
        "default": "write",
        "read_when": ["env list", "logs"],
    },
    "/dev": {
        # `run list` carrega e executa o runfile.py (código Python arbitrário) e
        # `run` executa tasks: nada disso é leitura.
        "default": "write",
        "denied_when": ["run watch"],
        "reason": "`watch` bloqueia até ser interrompido",
    },
    "/desktop": {
        # `metrics` reescreve o arquivo JSON de métricas; não é leitura pura.
        "default": "denied",
        "reason": f"abre janelas na área de trabalho; {_RELEASE_HINT}",
    },
    "/mapper": {
        "default": "write",
        "read_when": [
            *_READ_RUNS,
            "tasks",
            "projects",
            "prompt",
            "runs",
            "config",
            "ask",
            "hooks status",
        ],
        # --config aponta o mapper para outra config (outro repo_path/workspace):
        # numa chamada read isso escaparia das raízes permitidas configuradas.
        "destructive_when": ["--set", "--config"],
    },
    "/playwright": {
        "default": "write",
        "read_when": [
            "list",
            "snapshot",
            "find",
            "console",
            "requests",
            "route-list",
            "tab-list",
            "config-print",
            "doctor",
            "version",
            "commands",
            "help-command",
        ],
        "denied_when": [
            "request",
            "request-headers",
            "request-body",
            "response-headers",
            "response-body",
            "cookie-list",
            "cookie-get",
            "localstorage-list",
            "localstorage-get",
            "sessionstorage-list",
            "sessionstorage-get",
            "state-save",
            "state-load",
            "run-code",
        ],
        "destructive_when": [
            "eval",
            "delete-data",
            "close-all",
            "kill-all",
            "install",
            "install-browser",
            "cookie-set",
            "cookie-delete",
            "cookie-clear",
            "localstorage-set",
            "localstorage-delete",
            "localstorage-clear",
            "sessionstorage-set",
            "sessionstorage-delete",
            "sessionstorage-clear",
            "route",
            "unroute",
            "network-state-set",
        ],
        "reason": "eval/run-code executam JS/código; cookies, storage e requests expõem credenciais; libere por mcp.commands",
    },
    "/rag": {
        "default": "write",
        "read_when": ["list", "search"],
        "destructive_when": ["reset"],
    },
    "/watcher": {
        "default": "denied",
        "read_when": ["list", "clip status", "folder status"],
        "write_when": ["clip stop", "folder stop"],
        "reason": "observa clipboard/pasta e executa blocos; só o usuário inicia",
    },
}

FIXED_REASONS = {
    "docker-shell": "terminal interativo: só o usuário",
    "dev-watch": "`watch` bloqueia até ser interrompido",
    "watcher-start": "inicia um observador que executa conteúdo externo; só o usuário",
    "watcher-run": "executa blocos externos uma vez; use o MCP para comandos pontuais",
}


@dataclass(frozen=True)
class Classification:
    """Intent efetivo de uma chamada e sua origem."""

    intent: str  # read | write | destructive | denied
    reason: str = ""
    source: str = ""  # bloqueio fixo | automate.json | padrão


def _norm(name: str) -> str:
    return "/" + str(name or "").strip().lstrip("/").lower()


# Opções globais do playwright-cli que consomem o token seguinte.
_PLAYWRIGHT_VALUE_OPTIONS = ("-s", "--session", "--config")


def _bool_value(text: str) -> bool:
    return str(text).strip().lower() not in ("0", "false", "no", "off", "n", "")


def _flag_on(tokens: list[str], name: str) -> bool:
    """A flag ``--name`` está ligada em ``tokens``?

    Aceita ``--name``, ``--name=valor``, ``--no-name`` e ``--no-name=valor``.
    Espelha o parser dos packs (``--flag=false`` desliga; ``--no-flag=true``
    também liga, porque o ``=valor`` prevalece sobre o prefixo ``no-``).
    """
    wanted = name.lower()
    for token in tokens:
        if not token.startswith("--"):
            continue
        flag, sep, value = token[2:].partition("=")
        negative = flag.startswith("no-")
        if negative:
            flag = flag[3:]
        if flag != wanted:
            continue
        on = _bool_value(value) if sep else not negative
        if on:
            return True
    return False


def _playwright_args(args: list[str] | None) -> list[str]:
    """Argumentos efetivos do playwright: pula ``run`` e opções globais.

    ``/playwright run eval x``, ``/playwright -s demo eval x`` e
    ``/playwright eval x`` classificam igual (pelo comando ``eval``).
    """
    raw = list(args or [])
    index = 0
    while index < len(raw):
        token = str(raw[index]).lower()
        if token in ("run", "--"):
            index += 1
            continue
        if token in _PLAYWRIGHT_VALUE_OPTIONS:
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        return [token, *raw[index + 1 :]]
    return raw


def _playwright_writes_file(args: list[str]) -> bool:
    """``--filename`` (ou ``--filename=...``) grava arquivo no comando."""
    for token in args:
        text = str(token).lower()
        if text == "--filename" or text.startswith("--filename="):
            return True
    return False


def _fixed_denial(key: str, args: list[str] | None = None) -> str | None:
    lowered = [str(arg).lower() for arg in (args or [])]
    if key == "/docker" and lowered[:1] == ["shell"]:
        return FIXED_REASONS["docker-shell"]
    if key == "/dev" and lowered[:1] == ["run"]:
        if len(lowered) >= 2 and lowered[1] == "watch":
            return FIXED_REASONS["dev-watch"]
        if _flag_on(lowered, "watch") or _flag_on(lowered, "watch-background"):
            return FIXED_REASONS["dev-watch"]
    if key == "/watcher":
        if lowered[:1] == ["run"]:
            return FIXED_REASONS["watcher-run"]
        if (
            len(lowered) >= 2
            and lowered[0] in ("clip", "folder")
            and lowered[1] == "start"
        ):
            return FIXED_REASONS["watcher-start"]
    return None


def _num(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _flag(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _env_flag(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return None
    return _flag(raw)


def settings(config: dict | None) -> dict:
    """Valores efetivos de ``mcp.*`` (única leitura da seção, com padrões)."""
    node = (config or {}).get("mcp")
    node = node if isinstance(node, dict) else {}

    max_timeout = _num(node.get("max_timeout"), DEFAULT_MAX_TIMEOUT)
    timeout = min(_num(node.get("timeout"), DEFAULT_TIMEOUT), max_timeout)

    default_intent = str(node.get("default_intent") or "write").strip().lower()
    if default_intent not in ("write", "destructive", "denied"):
        default_intent = "write"  # comando desconhecido nunca é leitura

    env_write = _env_flag("AUTOMATE_ALLOW_WRITE")
    env_destructive = _env_flag("AUTOMATE_ALLOW_DESTRUCTIVE")

    commands = node.get("commands")
    return {
        "enabled": bool(node.get("enabled", True)),
        "allow_write": (
            env_write if env_write is not None else bool(node.get("allow_write", False))
        ),
        "allow_destructive": (
            env_destructive
            if env_destructive is not None
            else bool(node.get("allow_destructive", False))
        ),
        "timeout": timeout,
        "max_timeout": max_timeout,
        "max_chars": int(_num(node.get("max_chars"), DEFAULT_MAX_CHARS)),
        "cwd": str(node.get("cwd") or "."),
        "default_intent": default_intent,
        "deny_patterns": [str(item) for item in (node.get("deny_patterns") or [])],
        "allowed_roots": [str(item) for item in (node.get("allowed_roots") or ["."])],
        "log": str(node.get("log") or ""),
        "local_commands": len(commands) if isinstance(commands, dict) else 0,
        "shortcuts": node.get("shortcuts") if isinstance(node.get("shortcuts"), dict) else {},
    }


def _tokens(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return []


def _matches(tokens: list[str], args: list[str]) -> bool:
    """Token = subcomando (``env``), par de subcomandos (``env list``) ou flag.

    Com packs, o primeiro argumento é o subcomando e o verbo vem depois; por isso
    o par ``"<sub> <verbo>"`` também é comparado.
    """
    lowered = [str(arg).lower() for arg in args]
    first = lowered[0] if lowered else None
    pair = " ".join(lowered[:2]) if len(lowered) >= 2 else None
    flags = {arg.split("=", 1)[0] for arg in lowered if arg.startswith("--")}
    for token in tokens:
        token = token.lower()
        if token.startswith("--"):
            if token in flags:
                return True
        elif first == token or (pair is not None and token == pair):
            return True
    return False


def _normalize(spec) -> dict:
    if isinstance(spec, str):
        return {"default": spec}
    if isinstance(spec, dict):
        return spec
    return {"default": str(spec)}


def _lookup(key: str, config: dict) -> tuple[dict | None, str]:
    commands = ((config or {}).get("mcp") or {}).get("commands")
    if isinstance(commands, dict):
        for name, spec in commands.items():
            if _norm(name) == key:
                return _normalize(spec), "automate.json"
    if key in BUILTIN:
        return BUILTIN[key], "padrão"
    return None, ""


def _intent(value) -> str | None:
    text = str(value or "write").strip().lower()
    return text if text in INTENTS else None


def _resolve(spec: dict, args: list[str], source: str) -> Classification:
    reason = str(spec.get("reason") or "")
    default = _intent(spec.get("default"))
    invalid = default is None
    if invalid:
        default = "write"

    chosen = default
    for rule, intent in _RULE_KEYS:
        if _matches(_tokens(spec.get(rule)), args):
            chosen = intent
            break

    if chosen == "denied":
        reason = reason or f"negado pela classificação ({source})"
    elif chosen == "destructive":
        reason = reason or "comando destrutivo"
    else:
        reason = ""
    if invalid and chosen == default:
        reason = f"classificação inválida ({spec.get('default')!r}); tratado como write"
    return Classification(chosen, reason, source)


def classify(name: str, args: list[str], config: dict | None = None) -> Classification:
    """Classificação efetiva de ``name`` chamado com ``args``."""
    key = _norm(name)
    fixed = _fixed_denial(key, args)
    if fixed:
        return Classification("denied", fixed, "bloqueio fixo")

    spec, source = _lookup(key, config or {})
    if spec is not None:
        argv = list(args or [])
        if key == "/playwright":
            argv = _playwright_args(argv)
            decision = _resolve(spec, argv, source)
            if decision.intent == "read" and _playwright_writes_file(argv):
                return Classification(
                    "write",
                    "gera arquivo (--filename); exige permissão de escrita",
                    source,
                )
            return decision
        return _resolve(spec, argv, source)

    return Classification(
        settings(config)["default_intent"], "comando sem classificação", "padrão"
    )


def describe(name: str, config: dict | None = None) -> tuple[str, str]:
    """(rótulo, nota) de um comando para o catálogo e para o prompt.

    O rótulo começa pelo intent padrão e acrescenta as regras por argumento,
    ex.: ``write; read: list; destructive: --install``.
    """
    key = _norm(name)
    fixed = _fixed_denial(key)
    if fixed:
        return "denied", fixed

    spec, source = _lookup(key, config or {})
    if spec is None:
        base = classify(name, [], config)
        return base.intent, base.reason

    base = _resolve(spec, [], source)
    parts = [base.intent]
    for rule, intent in _RULE_KEYS:
        tokens = _tokens(spec.get(rule))
        if tokens:
            parts.append(f"{intent}: {', '.join(tokens)}")
    note = base.reason
    if not note and any(
        _tokens(spec.get(rule)) for rule in ("denied_when", "destructive_when")
    ):
        note = str(spec.get("reason") or "")
    return "; ".join(parts), note


def deny_reason(command_line: str, config: dict | None = None) -> str | None:
    """Motivo quando a linha completa casa com ``mcp.deny_patterns``."""
    for pattern in settings(config)["deny_patterns"]:
        try:
            if re.search(pattern, command_line):
                return f"padrão proibido: {pattern}"
        except re.error:
            continue
    return None
