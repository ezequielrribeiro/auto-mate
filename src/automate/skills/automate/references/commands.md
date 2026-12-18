# Comandos e receitas

Use `<cli> /help` (ou `<cli> <comando> --help`) para a assinatura completa.
Abaixo, os comandos mais usados por agentes. O MCP é opcional; a interface
padrão é o CLI.

Na integração com agentes, `<cli>` é `python scripts/mate.py`: o wrapper
desativa o clipboard (`AUTOMATE_NO_CLIPBOARD=1`).

## Descoberta e diagnóstico

```text
<cli> doctor [--json]
<cli> pack list [--json]
<cli> pack doctor
<cli> mapper projects
```

## Mapper (código e banco)

Leituras:

```text
<cli> /mapper run code:brief --path <dir>
<cli> /mapper run code:brief --symbol <nome>
<cli> /mapper run code:search --pattern <regex> [--glob <padrão>]
<cli> /mapper run code:read --file <rel> [--start N] [--end N]
<cli> /mapper run code:symbol --name <nome> [--kind def|ref|both]
<cli> /mapper run code:outline --path <dir>
<cli> /mapper run code:recall --query "<pergunta>"
<cli> /mapper run db:schema --table <tabela>
<cli> /mapper run db:query --sql "SELECT ..."
<cli> /mapper run knowledge:verify --json
```

Escritas:

```text
<cli> /mapper install --skip-docker
<cli> /mapper prepare [--full]
<cli> /mapper run code:skeleton [--full]
<cli> /mapper run db:snapshot
<cli> /mapper run db:links
```

## Packs

```text
<cli> /pack list
<cli> /pack install --ref <wheel|.matepack|dir|git+URL> [--force] [--offline]
<cli> /pack update --name <comando>
<cli> /pack update --all
<cli> /pack remove --name <comando> [--purge]
<cli> /pack doctor
```

## Dev

```text
<cli> /dev run --task <nome>
<cli> /dev run list                       # executa o runfile.py (aprovação)
<cli> /dev new --name <nome> [--root <dir>] [--deps]
<cli> /dev pack --name <dir>
<cli> /dev deps --name <dir> [--force]   # pack em desenvolvimento fora do store
```

## Docker, RAG, watcher e outros

```text
<cli> /docker env list [--running]
<cli> /docker logs --container <nome> [--lines N]
<cli> /rag list [--check]
<cli> /rag search --query "<texto>" [--source docs] [--top-k 5]
<cli> /watcher list
<cli> /watcher clip status
<cli> /watcher folder status
<cli> /playwright doctor
<cli> /playwright snapshot [--depth N]
```

## Saída

Comandos devolvem um bloco `automate-result`; o payload está em `details:`.
`[truncado: ...]` indica que há mais conteúdo: refine o escopo.
