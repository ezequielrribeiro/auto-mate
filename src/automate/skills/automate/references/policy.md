# Política e configuração

## Intents

| Intent | Comportamento |
|---|---|
| `read` | executa direto |
| `write` | exige aprovação do usuário |
| `destructive` | exige aprovação explícita |
| `denied` | nunca executa |

A política é aplicada pelo MCP quando ele está configurado. Sem MCP, a skill
continua exigindo aprovação antes de qualquer escrita pelo CLI.

## Config e estado

- `automate.json` é a base; `automate.local.json` é o overlay da máquina.
- `AUTOMATE_CONFIG` aponta outro arquivo; `AUTOMATE_HOME` muda o estado.
- O pacote é read-only. Escrita sempre em `<state_dir>`: `packs/`, `workspace/`,
  `runtime/` e `updates/`.
- Mapper por projeto: `knowledge/` e `runs/` em
  `<state_dir>/workspace/mapper/<slug>`. Não edite `knowledge/`; regenere.
- Hooks do mapper são instalados no git do workspace.

## Clipboard

Execuções pelo agente não copiam para o clipboard do usuário. O wrapper da
skill e o MCP definem `AUTOMATE_NO_CLIPBOARD=1`; chamadas não interativas com
stdout em pipe também desativam a cópia automaticamente.

## MCP (opcional)

A integração padrão é **CLI + skill**. O `setup` não configura MCP. Para conectar
um agente/sistema que fale MCP:

```text
<cli> mcp config --agent <id|all> --mode lite   # execute + help
<cli> mcp config --agent <id|all> --mode full   # acrescenta o catálogo
<cli> mcp remove --agent <id|all>               # desativa
```

Chaves de `mcp` no `automate.json`:

- `allow_write` / `allow_destructive` (padrão `false`); env
  `AUTOMATE_ALLOW_WRITE` / `AUTOMATE_ALLOW_DESTRUCTIVE` vencem a config.
- `default_intent` (`write|destructive|denied`): comando sem classificação
  nunca é `read`.
- `commands`: regras por comando (`default`, `read_when`, `write_when`,
  `destructive_when`, `denied_when`, `reason`); a primeira regra que casa vence,
  na ordem negado → destrutivo → leitura → escrita.
- `deny_patterns` (regex na linha), `allowed_roots`/`cwd` (subprocesso),
  `timeout`/`max_timeout`, `max_chars`, `log`, `shortcuts`, `redact`.

Classificações que fogem do óbvio: `/dev run` (inclusive `list`/`--tasks`) é
`write` e `run --watch*` é negado sempre; `/desktop` é `denied` por padrão
(`metrics` grava arquivo); `/playwright` classifica pelo comando efetivo (mesmo
após `run`/`-s`/`--session`/`--config`), com `run-code`/`state-*`/cookies e
storage de leitura `denied`, `eval`/mutações/instalação `destructive` e
`--filename` em comando de leitura como `write`; `/watcher` começa `denied`
(`start`/`run` são bloqueios fixos). No `/mapper`, `--set` e `--config` são
`destructive`: uma tarefa `read` com `--config` apontaria para outro
`repo_path`/workspace e escaparia das raízes permitidas; para usá-la via MCP,
libere `/mapper` explicitamente em `mcp.commands`.
