# Auto-Mate

CLI extensível para Windows com TUI (Textual), task runner, MCP opcional e packs de
domínio. O nome brinca com **chimarrão** (erva-mate) e **automate**.

Este repositório entrega o núcleo; os packs oficiais ficam em
[`auto-mate-packs`](https://github.com/ezequielrribeiro/auto-mate-packs).

## Requisitos

| Item | Detalhe |
|---|---|
| Windows | 10/11; o instalador exige PowerShell 5.1+ |
| Internet | baixa `uv`, Python e os artefatos do release |
| `uv` e Python 3.12 | provisionados pelo instalador, não precisam existir antes |
| Docker, MySQL, Selenium | dependências de packs, nunca do núcleo |

## Instalação

```powershell
irm https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/install.ps1 | iex
```

| Opção | Efeito |
|---|---|
| `-NoPacks` | instala só o núcleo |
| `-NoCore` | não reinstala o núcleo (útil para só atualizar packs) |
| `-NoSkill` | não integra a skill dos agentes |
| `-Agents <auto\|all\|lista>` | agentes alvo da integração (padrão `auto`) |
| `-Mcp <off\|lite\|full>` | MCP é opcional (padrão `off`) |
| `-From <dir\|url>` | manifesto em bundle local em vez do último release |
| `-Version <x>` | exige do manifesto a versão informada |
| `-Update` | guarda a versão anterior para rollback |
| `-Rollback` | reinstala a versão guardada em `updates/previous/` |
| `-DryRun` | mostra o que faria, sem alterar nada |
| `-StatusFile <arquivo>` | status final (padrão `updates/last-status.json`) |

O instalador executa, nesta ordem: `uv` → Python 3.12 → wheel do release →
`uv tool install` → PATH → `release.json` de `auto-mate-packs` → cada `.matepack` com
`/pack install` → `auto-mate migrate` → `auto-mate setup` → `auto-mate doctor`.

### Conferir a instalação

```powershell
auto-mate --version
auto-mate doctor
auto-mate /help
```

### Instalação local

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -NoPacks
```

## Primeiros passos

```powershell
auto-mate                # abre a TUI
auto-mate /help          # comandos registrados pelos packs
auto-mate /pack list     # comando avulso, sem abrir a TUI
auto-mate --list-skins   # skins disponíveis
```

Skins são JSONs carregados de `automate/skins` (embutidas), de `<state_dir>/skins` e de
cada diretório de `--skin-dir`/`AUTOMATE_SKINS`:

```powershell
auto-mate --skin crivonansky
auto-mate --skin-dir .\skins --skin minha-skin
```

Sem `--skin`, a precedência é `--skin` → `AUTOMATE_SKIN` → `ui.skin` do
`automate.json`/overlay → `auto-mate`.

### Atalhos da TUI

| Tecla / ação | Efeito |
|---|---|
| arrastar na saída | seleciona o texto do painel |
| `Ctrl+C` | copia a seleção (do log ou do prompt) |
| duplo clique na saída | seleciona o log inteiro |
| `Ctrl+F` | busca no log (Enter = próxima ocorrência, Esc = fecha) |
| `Ctrl+S` | salva o log em `automate-output-*.txt` |
| `Ctrl+X` | cancela a task em execução |
| `Ctrl+L` | limpa o log |
| `F2` | volta ao fim do log e retoma o auto-scroll |
| `F4` | liga/desliga a quebra de linha |
| `Ctrl+Q` | sai |

## Comandos

| Comando | Efeito |
|---|---|
| `auto-mate` | abre a TUI |
| `auto-mate <comando>` | executa um comando avulso (ex.: `/pack list`) |
| `auto-mate --version` / `--list-skins` | versão do núcleo / inventário de skins |
| `auto-mate /help` | lista os comandos disponíveis |
| `auto-mate doctor [--json]` | diagnóstico da instalação |
| `auto-mate migrate [--dry-run\|--force\|--quiet]` | cria/atualiza a config base |
| `auto-mate setup [--agents\|--mcp\|--scope\|--no-skill\|--dry-run]` | integra agentes |
| `auto-mate skill list\|install\|remove` | gerencia a skill principal |
| `auto-mate mcp config\|remove\|serve` | configura ou sobe o MCP |
| `auto-mate update --check\|--core\|--packs\|--all\|--rollback` | atualização |
| `auto-mate /pack list\|install\|update\|remove\|doctor` | gerencia packs |

Comandos `/...` vêm dos packs; sem o pack instalado, o `/help` simplesmente não os lista.

## Configuração

`state_dir()` é `%LOCALAPPDATA%\automate`, ou `AUTOMATE_HOME` quando definida.

| Caminho | Conteúdo |
|---|---|
| `automate.json` | config base |
| `automate.local.json` | overlay da máquina |
| `packs/<nome>` | packs instalados |
| `workspace/<pack>/` | dados de cada pack (runs, knowledge, índices) |
| `skins/` | skins do usuário |
| `updates/` | manifestos, artefatos baixados, logs, PID e versão anterior |
| `agents.json` | skill instalada por agente |

A base vem de `AUTOMATE_CONFIG` ou `<state_dir>/automate.json`; o overlay local é
aplicado por cima com merge profundo. `auto-mate migrate` cria a base copiando
`automate.example.json`. Mínimo útil:

```json
{
  "version": 1,
  "ui": { "skin": "auto-mate" },
  "docker": { "environments": {} },
  "rag": { "default": "" }
}
```

O núcleo lê `ui` e `mcp`; `docker`, `rag`, `brain`, `mapper` e as demais seções são
lidas pelos packs — cada README de pack documenta as suas.

| Variável | Efeito |
|---|---|
| `AUTOMATE_HOME` | troca o `state_dir()` |
| `AUTOMATE_CONFIG` | aponta a config base |
| `AUTOMATE_SKIN` | skin padrão da TUI |
| `AUTOMATE_SKINS` | diretórios extras de skins (`;`) |
| `AUTOMATE_PACKS_RELEASE` | manifesto alternativo do release de packs |
| `AUTOMATE_NO_CLIPBOARD` | desliga o clipboard (usado pela skill) |
| `AUTOMATE_ALLOW_WRITE` / `AUTOMATE_ALLOW_DESTRUCTIVE` | sobrescrevem `mcp.allow_write`/`allow_destructive` no processo do MCP |
| `AUTOMATE_CWD`, `AUTOMATE_TIMEOUT`, `AUTOMATE_MAX_CHARS`, `AUTOMATE_MCP_DEBUG`, `AUTOMATE_MCP_MODE` | ajustes do servidor MCP nativo |
| `AUTOMATE_API_TOKEN` | token Bearer do `api_server.py` (shim de dev); obrigatório fora do loopback |

## Packs

```text
auto-mate /pack list
auto-mate /pack install --ref <wheel|.matepack|diretório|git+URL> [--force]
auto-mate /pack update --all
auto-mate /pack doctor
auto-mate /pack remove --name <comando> [--purge]
```

Um pack declara `api = ">=3,<4"`; com dependências próprias, declara `runtime = "uv"` e
elas são instaladas no interpretador do CLI (`uv pip install --python <CLI>`) — não há
venv por pack. Se a instalação ou atualização falhar, o pack anterior é restaurado
(backup no store ou reinstalação da origem do entrypoint). Packs oficiais e seus comandos:
[`auto-mate-packs`](https://github.com/ezequielrribeiro/auto-mate-packs).

## Atualização

```powershell
auto-mate update --check
auto-mate update --core
auto-mate update --packs
auto-mate update --all
auto-mate update --rollback
```

`--core` troca só o núcleo, `--packs` reinstala só os packs e `--all` faz os dois. No
Windows, `--core` e `--all` rodam o instalador em segundo plano (o `auto-mate.exe` em uso
não pode ser substituído) e registram PID, log e `updates/last-status.json`; `--packs`
roda no próprio processo. O `update` só aceita URLs HTTPS e exige `sha256` para wheel e
`.matepack`; o instalador PowerShell só roda após conferir o `installer_sha256` do
manifesto. Detalhes e troubleshooting em [`docs/instalacao.md`](docs/instalacao.md).

## Integração com agentes

A integração padrão é **CLI + skill**; MCP é opcional.

```powershell
auto-mate setup --agents auto --mcp off
auto-mate skill list
auto-mate mcp config --agent opencode --mode lite
```

A skill chama o wrapper `scripts/mate.py`, que roda com `AUTOMATE_NO_CLIPBOARD=1`.

## Desenvolvimento

```powershell
uv sync --extra dev
uv run python -m pytest tests -q
uv run python -m build
uv run python scripts/release.py --clean
```

Para desenvolver packs, clone os dois repositórios lado a lado:

```text
C:\projetos\auto-mate
C:\projetos\auto-mate-packs
```

```text
src/automate/
  cli/         # TUI, skins, entrypoints
  commands/    # /help e /pack
  packs/       # infraestrutura de packs
  run/         # task runner
  mcp/         # servidor MCP
  integration/ # agentes e skills
  matepack.py  # formato .matepack
```

## Licença

MIT.
