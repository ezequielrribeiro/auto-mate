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
