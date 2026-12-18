# Diagnóstico

## Instalação e uv

```text
<cli> doctor --json
uv --version
uv tool list
uv tool dir --bin
```

- `automate` não encontrado: abra um terminal novo; o instalador adiciona o
  `uv tool bin` ao PATH do usuário.
- `uv` ausente: rode `install.ps1` novamente.
- Dependências ausentes no checkout: `uv sync --extra dev`.

## Skills

- `auto-mate skill list` mostra as skills instaladas por agente/escopo.
- Skills extras de packs aparecem como `automate-<pack>` ao lado da skill
  principal.
- Para refazer: `auto-mate skill install --agent <id|auto> --force`.

## MCP (opcional)

Só use se você configurou o MCP explicitamente (`auto-mate mcp config`).

- Teste sem cliente: `<cli> mcp serve` ou `automate-mcp --selftest`.
- OpenCode: `opencode mcp list`; reconecte com `/mcps`.
- Claude Code: `claude mcp list`.
- Codex: `codex mcp list`.
- omp: `/mcp list` e `/mcp reload`.
- Log: `mcp.log` configurado em `mcp.log`; `AUTOMATE_MCP_DEBUG=1` escreve no
  stderr.
- Para desativar: `auto-mate mcp remove --agent all`.

## Mapper

- `/mapper run knowledge:verify --json` devolve `fresh|stale|dirty|unknown`.
- Sem `sqlglot`, `db:*` fica indisponível; `code:*` continua.
- `MAPPER_PROGRESS=off|log|stderr|auto` controla o progresso.

## Output

- `[truncado: ...]`: refine com `path`, `glob`, `max_results`, `max_lines` ou
  `budget`.
- `status: denied|error` no bloco é política/parâmetro, não falha de transporte.
