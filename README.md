# Auto-Mate

[![CI](https://github.com/ezequielrribeiro/auto-mate/actions/workflows/ci.yml/badge.svg)](https://github.com/ezequielrribeiro/auto-mate/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Windows](https://img.shields.io/badge/Windows-10%2F11-0078D6)
[![Licença MIT](https://img.shields.io/badge/licença-MIT-green)](LICENSE)

**CLI extensível para Windows que reúne suas automações num lugar só** — interface
TUI (Textual), task runner, servidor MCP opcional e *packs* de domínio instaláveis.
O nome brinca com **chimarrão** (erva-mate) e **automate**.

A ideia: em vez de dezenas de scripts soltos, um núcleo pequeno e estável que
descobre comandos a partir de packs versionados (Docker, RAG, notas, desktop,
mapper de código…), executa com timeout/cancelamento e pode ser dirigido tanto
por você no terminal quanto por agentes de IA — com política de permissões.

Este repositório entrega o núcleo; os packs oficiais ficam em
[`auto-mate-packs`](https://github.com/ezequielrribeiro/auto-mate-packs).

![TUI do Auto-Mate listando os packs instalados](docs/assets/auto-mate.png)

## Destaques

- **TUI + comando avulso** — `auto-mate` abre a interface; `auto-mate /pack list`
  executa direto, sem abrir a TUI (bom para scripts e agentes).
- **Packs versionados** — formato `.matepack`, contrato de API (`api = ">=3,<4"`),
  instalação/atualização com **rollback automático** se algo falhar.
- **Integração com agentes** — skill para agentes de código e servidor MCP
  opcional (`off`/`lite`/`full`), com comandos destrutivos classificados e
  bloqueados por política (`allow_write` / `allow_destructive`).
- **Distribuição pensada** — instalador PowerShell de uma linha que provisiona
  `uv` + Python, confere SHA-256 dos artefatos, guarda a versão anterior e
  suporta `--rollback`; `doctor` diagnostica a instalação.
- **CI de verdade** — testes em Windows com matriz de versões do Python, build
  de sdist/wheel e *smoke test* do wheel instalado.

## Arquitetura

```mermaid
flowchart LR
    U[Usuário] --> TUI[TUI Textual]
    U --> CLI[Comando avulso]
    A[Agente de IA] --> SKILL[Skill / wrapper]
    A --> MCP[Servidor MCP]
    TUI --> REG[Registry + parser]
    CLI --> REG
    SKILL --> REG
    MCP --> POL[Política de permissões]
    POL --> REG
    REG --> EX[Executor / task runner<br/>timeout · cancelamento]
    EX --> PACKS[Packs instalados<br/>/docker · /rag · /brain · /mapper …]
    PACKS --> STATE[(state_dir<br/>config · workspace · updates)]
    UPD[Update via release<br/>HTTPS + SHA-256] --> STATE
```

O núcleo não conhece os domínios: ele lê `ui`/`mcp` da configuração, descobre os
comandos que os packs registram e executa. Dependências pesadas (Docker, MySQL,
Selenium) são sempre dos packs, nunca do núcleo.

## Decisões de engenharia

- **Núcleo e packs em repositórios separados**, com release e versionamento
  próprios — o núcleo muda pouco; os packs evoluem rápido sem quebrar a CLI.
- **Sem venv por pack**: pack com dependências declara `runtime = "uv"` e elas
  são instaladas no interpretador do CLI; se a instalação falhar, o pack
  anterior é restaurado.
- **MCP é opcional e nasce desligado**; a integração padrão com agentes é
  CLI + skill. Comandos são classificados (leitura/escrita/destrutivo) e a
  política decide o que o agente pode executar.
- **Update só via HTTPS com SHA-256 conferido** (wheel, `.matepack` e o próprio
  instalador), com a versão anterior guardada para rollback.
- **Windows-first de propósito**: é onde o fluxo roda; o CI testa em
  `windows-latest` em vez de fingir portabilidade.

## Instalação

Requisitos: Windows 10/11 com PowerShell 5.1+ e internet (o instalador baixa
`uv`, Python 3.12 e os artefatos do release — nada precisa existir antes).

```powershell
irm https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/install.ps1 | iex
auto-mate doctor   # confere a instalação
auto-mate          # abre a TUI
```

Opções do instalador:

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

Instalação local, a partir do checkout:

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
cada diretório de `--skin-dir`/`AUTOMATE_SKINS`. Sem `--skin`, a precedência é
`--skin` → `AUTOMATE_SKIN` → `ui.skin` do `automate.json`/overlay → `auto-mate`.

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

## Packs

```text
auto-mate /pack list
auto-mate /pack install --ref <wheel|.matepack|diretório|git+URL> [--force]
auto-mate /pack update --all
auto-mate /pack doctor
auto-mate /pack remove --name <comando> [--purge]
```

Packs oficiais e seus comandos:
[`auto-mate-packs`](https://github.com/ezequielrribeiro/auto-mate-packs).

## Configuração

`state_dir()` é `%LOCALAPPDATA%\automate`, ou `AUTOMATE_HOME` quando definida.

| Caminho | Conteúdo |
|---|---|
| `automate.json` | config base |
| `automate.local.json` | overlay da máquina (merge profundo sobre a base) |
| `packs/<nome>` | packs instalados |
| `workspace/<pack>/` | dados de cada pack (runs, knowledge, índices) |
| `skins/` | skins do usuário |
| `updates/` | manifestos, artefatos baixados, logs, PID e versão anterior |
| `agents.json` | skill instalada por agente |

`auto-mate migrate` cria a base copiando `automate.example.json`. O núcleo lê
`ui` e `mcp`; as demais seções (`docker`, `rag`, `brain`, `mapper`…) são lidas
pelos packs — cada README de pack documenta as suas.

Variáveis de ambiente principais: `AUTOMATE_HOME`, `AUTOMATE_CONFIG`,
`AUTOMATE_SKIN`, `AUTOMATE_SKINS`, `AUTOMATE_PACKS_RELEASE`,
`AUTOMATE_NO_CLIPBOARD`, `AUTOMATE_ALLOW_WRITE` / `AUTOMATE_ALLOW_DESTRUCTIVE`
(sobrescrevem a política do MCP no processo).

## Atualização

```powershell
auto-mate update --check
auto-mate update --all        # núcleo + packs
auto-mate update --rollback
```

No Windows, atualizar o núcleo roda o instalador em segundo plano (o
`auto-mate.exe` em uso não pode ser substituído) e registra PID, log e
`updates/last-status.json`. Detalhes e troubleshooting em
[`docs/instalacao.md`](docs/instalacao.md).

## Integração com agentes

A integração padrão é **CLI + skill**; MCP é opcional.

```powershell
auto-mate setup --agents auto --mcp off
auto-mate skill list
auto-mate mcp config --agent opencode --mode lite
```

## Desenvolvimento

```powershell
uv sync --extra dev
uv run python -m pytest tests -q
uv run python -m build
uv run python scripts/release.py --clean
```

Para desenvolver packs, clone os dois repositórios lado a lado
(`auto-mate` e `auto-mate-packs`).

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

## Limitações atuais

- Windows 10/11 apenas (instalador, TUI e packs assumem o ambiente).
- Sem venv por pack: dependências de packs dividem o interpretador do CLI —
  simples e rápido, mas exige disciplina de versões entre packs.
- A API REST (`api_server.py`) é um shim de desenvolvimento, não uma interface
  pública suportada.

## Licença

MIT.
