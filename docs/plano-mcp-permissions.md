# Plano — comando de permissões de escrita do MCP

> **Documento hist?rico (planejamento).** Pode citar comandos, flags e caminhos antigos; a refer?ncia atual s?o README, `docs/instalacao.md`, `docs/task-runner.md` e as skills.

**Status:** proposta (sem implementação)
**Base:** branch `dev` (`783a2a1`)
**Objetivo:** dar ao usuário um comando de CLI para consultar, habilitar e
desabilitar comandos de escrita no MCP sem editar JSON à mão, com auditoria,
dry-run e mensagens de reinício.

---

## 1. Situação atual

Hoje **existe** como habilitar escrita, mas não há comando dedicado no CLI:

- `mcp.allow_write: true` no `automate.json` (ou no overlay
  `automate.local.json`) libera comandos classificados como `write`.
- `mcp.allow_destructive: true` libera também os `destructive`.
- `AUTOMATE_ALLOW_WRITE=1` e `AUTOMATE_ALLOW_DESTRUCTIVE=1` sobrescrevem a
  config no processo do MCP.
- O servidor lê a config no boot e mantém cache (`_CONFIG`); mudanças exigem
  reiniciar/reconectar o MCP.

O usuário precisa editar o JSON manualmente, saber qual arquivo é o efetivo e
lembrar de reiniciar o agente. Não há `show`, `dry-run`, auditoria nem um
`reset` seguro.

---

## 2. Comando proposto

```text
auto-mate mcp permissions show [--json] [--config CAMINHO]

auto-mate mcp permissions set --write on|off
                            [--destructive on|off]
                            [--yes] [--dry-run] [--config CAMINHO]

auto-mate mcp permissions reset [--yes] [--dry-run] [--config CAMINHO]
```

Aliases de conveniência:

```text
auto-mate mcp allow-write [--destructive] [--yes]
auto-mate mcp deny-write
```

### `show`

Mostra os valores efetivos e a origem:

```text
mcp.allow_write       on    (automate.local.json)
mcp.allow_destructive off   (padrão)
env AUTOMATE_ALLOW_WRITE  não definido
env AUTOMATE_ALLOW_DESTRUCTIVE  não definido
config efetiva: C:\Users\...\auto-mate.json
overlay:        C:\Users\...\auto-mate.local.json
```

Com `--json`, devolve `{write, destructive, sources, config, overlay, env}`.
Nunca imprime segredos.

### `set`

- `--write on` exige `--yes` e grava `mcp.allow_write=true` no **overlay local**
  (`automate.local.json`), preservando as demais seções.
- `--write off` grava `false` (não remove a chave; assim o valor é explícito).
- `--destructive on` exige `--yes` e **liga write junto**, avisando.
- `--destructive off` grava `false`.
- `--dry-run` mostra o diff planejado sem gravar.
- Se `AUTOMATE_ALLOW_WRITE=1` estiver definido no ambiente, o comando avisa
  que o env vence a config e que desligar no JSON não terá efeito até remover a
  variável.
- Ao final, imprime: “reinicie/reconecte o MCP para aplicar”.

### `reset`

- Grava `mcp.allow_write=false` e `mcp.allow_destructive=false` no overlay.
- Não apaga outras chaves de `mcp` nem outras seções.
- `--yes` obrigatório; `--dry-run` disponível.

### Escopo

- **v1:** permissão global no overlay local da config efetiva.
- **v2 (opcional):** `--agent opencode|claude|codex|omp` grava a variável
  `AUTOMATE_ALLOW_WRITE=1` no bloco `env` do servidor MCP daquele agente,
  permitindo habilitar escrita só em um agente. Exige atualizar
  `integration/mcp_config.py` para incluir `env` por agente.
- **v3 (opcional):** `--ttl 30m` com `mcp.allow_write_until` verificado pelo
  servidor; não entra no v1 para não aumentar a superfície de segurança.

---

## 3. Segurança e auditoria

- `on` exige `--yes`; `reset` também. `off` não exige, mas informa o que mudou.
- O comando nunca escreve no pacote instalado; só no overlay do state dir.
- Toda alteração grava uma linha JSON em
  `state_dir()/mcp-permissions.log`:
  ```json
  {"ts":"...","action":"set_write","old":false,"new":true,
   "source":"automate.local.json","user":"...","config":"..."}
  ```
- `show` e `doctor` exibem o estado efetivo. `doctor` ganha um check
  `mcp escrita: on/off (origem)`.
- A skill continua exigindo aprovação para writes; habilitar `allow_write` não
  transforma writes em leituras.
- `--yes` não é aceito pelo MCP (é uma ação local, feita pelo humano).
- O comando não deve ser exposto como ferramenta MCP; é operação de CLI.

---

## 4. Implementação

| Arquivo | Mudança |
|---|---|
| `src/automate/integration/permissions.py` | núcleo: `show`, `set`, `reset`, auditoria e merge no overlay |
| `src/automate/cli/run.py` | rota `mcp permissions` (e aliases) |
| `src/automate/integration/setup_cmd.py` | subparser `permissions` no comando `mcp` |
| `src/automate/packs/config.py` | usar `set_section`/`local_path` para gravar o overlay |
| `src/automate/doctor.py` | check de `mcp.allow_write`/`allow_destructive` com origem |
| `tests/test_mcp_permissions.py` | show/set/reset/dry-run/env/auditoria/merge |
| `docs/instalacao.md`, `README.md`, `AGENTS.md` | documentação do comando |

Fluxo de `set`:

1. Ler config efetiva + overlay.
2. Validar flags (`--write`/`--destructive` exigem valor `on|off`).
3. Se `on` e `not --yes`, abortar com instrução.
4. Montar o patch apenas com as chaves pedidas.
5. `--dry-run`: mostrar o JSON/diff e sair.
6. `set_section("mcp", patch, path=config, force=True)`.
7. Gravar auditoria.
8. Mostrar valores efetivos e pedir reinício do MCP.

---

## 5. Testes

- `show` com config padrão, com overlay e com env.
- `set --write on` sem `--yes` falha; com `--yes` grava e preserva outras seções.
- `set --write off` desliga; `reset` desliga ambos.
- `--destructive on` liga write junto e avisa.
- `--dry-run` não escreve.
- Env `AUTOMATE_ALLOW_WRITE=1` vence o JSON e aparece em `show`.
- Auditoria contém uma linha por alteração, sem segredos.
- `doctor` mostra o estado efetivo.
- Config inválida/ausente não corrompe o arquivo.

---

## 6. Critérios de aceite

- [ ] `auto-mate mcp permissions show` mostra write/destructive e origem.
- [ ] `auto-mate mcp permissions set --write on --yes` habilita sem editar JSON.
- [ ] `auto-mate mcp permissions reset --yes` volta ao padrão somente leitura.
- [ ] `--dry-run` e `--json` funcionam.
- [ ] Env vars são exibidas e respeitadas; o comando não promete desligar o que o
      env mantém ligado.
- [ ] Auditoria e `doctor` refletem a mudança.
- [ ] Documentação explica o reinício do MCP.
- [ ] Nenhuma alteração no pacote instalado; tudo no state dir.

---

## 7. Fases e esforço

| Fase | Entrega | Esforço |
|---|---|---:|
| 1 | `permissions.py` com show/set/reset, overlay, auditoria e dry-run | 1 dia |
| 2 | Subcomando CLI + aliases + `doctor` | 1 dia |
| 3 | Testes e documentação | 1 dia |
| 4 | Opcional: `--agent` (env por agente) e `--ttl` | 2–3 dias |

Total v1: **~3 dias**.

---

## 8. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Usuário habilita escrita e esquece | `doctor` mostra estado, auditoria, `reset` e aviso explícito |
| Env var mantém escrita ligada | `show`/`set` detectam e avisam; não tentam “desligar” o env |
| MCP mantém config em cache | mensagem obrigatória de reinício/reconexão |
| Escrita acidental no arquivo errado | sempre overlay local; `--dry-run` e backup atômico |
| `--destructive` ligado sem write | o comando liga write junto e avisa |
| Exposição via MCP | comando é CLI-only; não entra no catálogo de ferramentas |

---

## 9. Questões em aberto

- Nome: `mcp permissions` (recomendado) ou `mcp allow-write`/`deny-write` como
  comandos de primeira classe?
- Exigir `--yes` também para `off`? (Recomendação: não; desligar é seguro.)
- v2 com `--agent` desde o início ou só depois do v1?
- TTL (`--ttl`) agora ou em fase separada?
- Retenção do `mcp-permissions.log`: rotação por tamanho ou manual?
