---
name: automate
description: Operate the Auto-Mate CLI (TUI, skins, task runner, MCP and packs) for automation, code navigation, pack authoring, agent integration, configuration and diagnostics.
license: MIT
compatibility: Requires uv (Python comes with uv); Docker/MySQL optional; /desktop on Windows.
metadata:
  version: "1.0"
  homepage: https://github.com/ezequielrribeiro/auto-mate
---

# Auto-Mate

Integre pelo **CLI**. O MCP é opcional e só entra quando o usuário pedir para
conectar um agente/sistema que fale MCP.

## 1. Descobrir

Execute `python scripts/discover.py` e leia `cli`, `python`, `state_dir` e
`config`. Nunca presuma caminho de máquina. Em seguida:

```text
<cli> --version
<cli> doctor
<cli> /pack list
```

## 2. Trabalhar

- Leia antes de escrever: `doctor`, `pack list` e o comando específico.
- Os packs oficiais vivem no repositório `auto-mate-packs` e são instalados
  com `/pack install`. Sem packs, o núcleo expõe apenas `/help` e `/pack`.
- Escritas (`/pack install`, `/docker env start`, `/rag import`, `/rag ingest`,
  `/rag reset`, `/watcher clip start`, `/watcher folder start`) e `/dev run`
  (inclusive `run list`, que carrega e executa o `runfile.py`) exigem aprovação
  do usuário. Não contorne isso pelo shell.
- A saída é um bloco `automate-result`; leia `details:`. `[truncado: ...]`
  pede refino com `path`, `glob`, `max_results`, `max_lines` ou `budget`.

## 3. TUI e skins

Na TUI, arraste sobre a saída e use `Ctrl+C` para copiar a seleção (duplo
clique seleciona o log inteiro). `Ctrl+F` busca, `Ctrl+S` salva o log,
`Ctrl+X` cancela a task atual e `Ctrl+Q` sai.

A TUI aceita skin por arquivo JSON:

```text
<cli> --skin crivonansky
<cli> --skin-dir ./skins --skin minha-skin
<cli> --list-skins
```

Skins embutidas: `auto-mate` (padrão) e `crivonansky` (visual antigo). Skins
do usuário ficam em `<state_dir>/skins` ou em `AUTOMATE_SKINS`.

## 4. Skills adicionais

Packs podem publicar skills extras (`automate-<pack>`). Elas são instaladas
ao lado desta skill principal por `auto-mate skill install`/`setup` e por
`/pack install`. Carregue a skill do pack quando a tarefa for daquele domínio
(ex.: `automate-mapper`).

## 5. Referências

Carregue só quando precisar:

- `references/commands.md` — catálogo e receitas.
- `references/policy.md` — intents, config e permissões.
- `references/pack-development.md` — criar/instalar/distribuir packs.
- `references/troubleshooting.md` — runtime, MCP e erros comuns.

## 6. Execução

Na integração com agentes, execute **sempre** pelo wrapper:

```text
python scripts/mate.py /pack list
python scripts/mate.py /help
```

O wrapper resolve o binário em runtime e define
`AUTOMATE_NO_CLIPBOARD=1`: comandos executados pelo agente **nunca copiam
para o clipboard** do usuário. Se precisar chamar o binário diretamente,
exporte a mesma variável antes.

Use o exit code para decidir sucesso/falha e leia o bloco
`automate-result` em `details:`.

## 7. MCP (opcional)

Não configure MCP por padrão. Se o usuário pedir integração com um agente ou
sistema MCP, ofereça:

```text
<cli> mcp config --agent <id|all> --mode lite
<cli> mcp remove --agent <id|all>
```

O MCP aplica a política `read`/`write`/`destructive`/`denied`; a skill continua
funcionando sem ele.
