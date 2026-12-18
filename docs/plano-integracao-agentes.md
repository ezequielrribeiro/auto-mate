# Plano — skills, integração com agentes, runtime e packs sob demanda

> **Documento hist?rico (planejamento).** Pode citar comandos, flags e caminhos antigos; a refer?ncia atual s?o README, `docs/instalacao.md`, `docs/task-runner.md` e as skills.

**Status:** implementado na v0.4.3 (05/12/2026); revisado na v0.6.0 — a
integração padrão passou a ser **CLI + skill**, com o MCP opcional e skills
extras de packs anexadas à skill principal.
**Base analisada:** worktree `tidy-circuit` (commit `063766d`) + mapa do projeto
`auto-mate` no `/mapper` (frescor `fresh`)
**Objetivo:** tornar o Auto-Mate instalável e integrável a vários agentes com
uma skill portátil, reduzir o custo de contexto, simplificar o runtime e permitir
criar packs sob demanda na versão de distribuição.

**Entregue na v0.4.3:** skill Agent Skills enxuta (543 tokens) com referências;
`auto-mate setup`/`skill` para OpenCode, Claude Code, Codex e omp; MCP lite
padrão; `install.ps1` do zero (uv + Python + wheel + packs + PATH);
`auto-mate update` com `release.json` e rollback de uma versão; runtime uv
obrigatório; portable/exe removidos; `references/plugin-development.md` sempre
instalado. A skill usa **MCP lite primeiro** e CLI apenas como fallback.

---

## 0. Resumo executivo

1. **Skill + CLI, com MCP lite por padrão.** A skill ensina o agente a descobrir
   e executar o CLI; o MCP lite (`execute` + `help`) é instalado por padrão para
   manter a política de leitura/escrita. `--mcp off` continua possível.
2. **Skill enxuta.** O `SKILL.md` principal cai de ~4.035 tokens para ~600–900
   tokens; catálogo, mapper, política e autoria de packs vão para `references/`
   carregadas sob demanda. O maior custo atual não é o MCP: é o `AGENTS.md`
   (~10.067 tokens) e o corpo gordo da skill.
3. **Padrão Agent Skills de verdade.** `name: Auto-Mate` é inválido (maiúscula
   e não bate com a pasta); corrigir para `automate`, adicionar `license`,
   `compatibility` e validar em teste.
4. **Um instalador.** `auto-mate setup --agents auto` instala runtime, skill e
   MCP lite nos agentes detectados. Uma tabela de agentes no código concentra
   caminhos e formatos; nada de copiar pasta manualmente.
5. **uv obrigatório, sem compatibilização.** O projeto ainda não tem usuários:
   o runtime passa a ser uv (`uv tool`, `uv venv`, `uv pip`, `uv python`), e o
   bootstrap antigo com `venv` + `pip` é removido. O instalador instala o uv
   automaticamente e pode baixar o Python; não há fallback para pip.
6. **Packs sob demanda.** Referência carregada sob demanda
   (`references/plugin-development.md`) dentro da skill principal, sempre
   instalada junto da skill. Inclui template, fluxo de scaffold/build/install e
   regras para a distribuição (sem checkout, sem escrever no pacote).
7. **Escopo de agentes desta versão.** Apenas OpenCode, Claude Code, Codex e omp
   (oh-my-pi). Nenhum adaptador adicional nesta versão; `--path` fica como
   escape hatch manual, não como suporte oficial.

---

## 1. O que existe hoje (análise)

### 1.1 Superfícies

| Superfície | Onde | Observação |
|---|---|---|
| Skill | `.opencode/skills/automate/SKILL.md` | 333 linhas, 14.655 bytes, frontmatter inválido para o padrão |
| Script de descoberta | `.opencode/skills/automate/scripts/discover.ps1` | 225 linhas, só Windows/PowerShell |
| MCP | `mcp_server.py` → `src/automate/mcp/server.py` | 3 ferramentas: `commands`, `help`, `execute` |
| Runtime do núcleo | `src/automate/bootstrap/runtime.py` | cria `state/runtime/venv` quando faltam deps base |
| Runtime portátil | `scripts/setup_portable.ps1` | cria `.venv` na raiz e instala `requirements-portable.txt` |
| Runtime por pack | `src/automate/packs/runtime.py` | venv em `state/packs/<cmd>/venv` |
| Instalação de packs | `src/automate/commands/pack.py` | `.matepack`, wheel, diretório e git |
| Scaffold de pack | `packs/dev/src/automate_pack_dev/handlers/plugin.py` | gera `pyproject.toml`, manifesto e handler |
| Build de pack | `src/automate/matepack.py` | zip `pack.json` + package |
| Release | `scripts/release.py` | wheel/sdist, `.matepack`, exe e portátil; **não inclui skill** |

### 1.2 Problemas encontrados

- **Frontmatter fora do padrão.** `name: Auto-Mate` tem maiúscula e não bate
  com a pasta `automate`. Claude Code, Codex, Cursor, Copilot e Gemini
  validam `name` em minúsculas e/ou igual à pasta; a skill pode nem ser carregada.
- **Skill não é distribuída.** O wheel e o zip portátil não levam a skill; o
  `docs/instalacao.md` manda copiar a pasta à mão para
  `~/.config/opencode/skills`, o que não escala para outros agentes.
- **Skill acoplada ao MCP.** O protocolo em 6 passos assume o servidor MCP como
  entrada; o CLI (que existe e funciona sem MCP) fica em segundo plano.
- **Custo de contexto alto.** O corpo da skill é reenviado em todo turno depois
  de ativado; o `AGENTS.md` do repositório soma ~10k tokens em todo turno.
- **MCP com catálogo caro.** `automate_commands` devolve ~2.134 tokens por
  chamada; o agente costuma chamá-lo no início de cada sessão.
- **Runtime duplicado e frágil.** O portátil usa `.venv` na raiz; o bootstrap usa
  `state/runtime/venv`; o mapper tem outro venv e um `install.ps1` de 657 linhas.
  Três caminhos, três lógicas de pip.
- **Sem provider de runtime.** Tudo é `python -m venv` + `pip`; uv não é
  detectado nem usado, mesmo quando instalado.
- **Desenvolvimento de pack depende do checkout.** O fluxo documentado assume
  `packs/<nome>` no repositório; na distribuição o usuário não tem esse árvore.
  Falta um template e um fluxo “copie e edite” para quem só tem o wheel/portátil.

---

## 2. Medição de tokens (base para a decisão)

Método: `tiktoken` (`o200k_base`), conteúdo real do repositório. O número é uma
aproximação do tokenizer do agente; serve para comparar alternativas, não para
prever a fatura exata.

| Componente | Tokens | Quando entra no contexto |
|---|---:|---|
| Metadados da skill (`name` + `description`, estimativa) | 90 | todo turno, se a skill estiver instalada |
| Corpo atual da skill | 4.035 | ao ativar; permanece nos turnos seguintes |
| `AGENTS.md` do repositório | 10.067 | todo turno em agentes que o leem |
| Instruções do servidor MCP | 189 | todo turno, se o MCP estiver conectado |
| Schemas das 3 ferramentas MCP (compacto) | 325 | todo turno |
| Saída de `automate_commands` (catálogo completo) | 2.134 | uma vez por sessão, mas permanece |
| `automate_help /mapper` | 275 | sob demanda |
| `automate_help /pack install` | 115 | sob demanda |
| `code:brief` de exemplo | 243 | por chamada |
| `discover.ps1` (se o agente ler o script) | 2.414 | sob demanda |

### 2.1 Comparativo por estratégia

Cenário ilustrativo de **30 turnos**, com a skill ativada no começo e uma chamada
de catálogo/help. O conteúdo estático é reenviado a cada turno; cache de prompt
reduz o custo cobrado, mas **não** reduz a ocupação da janela de contexto.

| Estratégia | Custo por turno | Custo único | Total em 30 turnos | Leitura |
|---|---:|---:|---:|---|
| MCP completo (atual) | 514 | 2.134 + help | ~17.700 | barato em tokens, mas exige servidor e configuração por agente |
| MCP lite (`execute` + `help`) | ~390 | ~300 | ~12.000 | mais barato; perde o catálogo pronto |
| Skill atual (4k) | 4.125 | referências | ~124.000 | caro; o corpo gordo domina |
| Skill enxuta (~0,6k) + CLI | ~620 | help/refs sob demanda | ~19.000 | competitivo com MCP e sem servidor |
| Skill enxuta + MCP lite | ~1.010 | ~300 | ~30.600 | melhor isolamento, mas paga os dois lados |
| `AGENTS.md` como integração | 10.067 | — | ~302.000 | inviável como mecanismo de integração |
| MCP + skill atual + `AGENTS.md` | ~14.700 | 2.134 | ~443.000 | pior caso; evitar |

**Conclusão:** o MCP em si é barato (~514 tokens/turno); o problema é a soma de
instruções duplicadas e conteúdo sempre presente. A configuração escolhida é
**skill enxuta + CLI + MCP lite**, que mantém a política e ainda fica em
~30.600 tokens em 30 turnos — cerca de 14 vezes menos que o pior caso atual.
O `AGENTS.md` continua sendo documentação de desenvolvimento do repositório,
**não** mecanismo de integração para projetos de terceiros.

### 2.2 Orçamento proposto (CI)

| Item | Limite |
|---|---:|
| Metadados da skill (`name` + `description`) | ≤ 120 tokens |
| `SKILL.md` principal | ≤ 900 tokens e ≤ 120 linhas |
| Cada arquivo de `references/` | ≤ 2.000 tokens |
| Schemas MCP completos | ≤ 600 tokens |
| Schemas MCP lite | ≤ 300 tokens |
| Saída resumida de `commands` | ≤ 400 tokens |

Implementar `scripts/measure_context.py` com `tiktoken` opcional (fallback
`chars/3,7`) e `--check` para falhar a CI quando estourar.

---

## 3. Arquitetura-alvo

```text
Agente (skill enxuta)
        │  shell
        ▼
  automate CLI ──────► packs (/mapper, /docker, /dev, /rag, ...)
        │                        │
        │                        └── state/workspace/<pack>
        └── config, packs instalados (uv tool env)

Padrão:
Agente ── MCP lite (execute/help, política) ──► CLI
```

Princípios:

- O **CLI é a única superfície de execução**. MCP lite é o adaptador padrão de
  política; `--mcp off` remove o servidor.
- A skill não conhece caminho de máquina: descobre em runtime.
- O pacote instalado é read-only; tudo grava em `state_dir()`.
- Uma skill canônica, quatro destinos de agente via registro.
- O núcleo roda em um ambiente gerenciado pelo uv (`uv tool`); o Python e o uv
  são provisionados pelo instalador.

---

## 4. Item 1 — Adequar a skill ao padrão Agent Skills

### 4.1 Frontmatter

```yaml
---
name: automate
description: >-
  Operate the Auto-Mate CLI and its packs (mapper, docker, dev, rag, watcher,
  db, web, desktop, llm, pack). Use for code or database mapping, project
  context, pack authoring, agent integration, configuration or diagnostics.
license: MIT
compatibility: Requires uv; Python is provisioned by uv; Docker/MySQL optional; /desktop requires Windows.
metadata:
  version: "0.3"
  homepage: https://github.com/ezequielrribeiro/auto-mate
---
```

Regras atendidas: `name` minúsculo, 1–64, hífen simples, igual à pasta;
`description` ≤ 1.024; `license`/`compatibility` opcionais; nenhum campo
vendor-specific no topo.

### 4.2 Estrutura

```text
src/automate/skills/automate/
├── SKILL.md                     # ≤ 900 tokens, fluxo principal
├── references/
│   ├── commands.md              # catálogo e receitas por pack
│   ├── mapper.md                # projeto, tarefas, frescor, brief
│   ├── policy.md                # intents, config, state, permissões
│   ├── plugin-development.md    # packs na distribuição
│   └── troubleshooting.md       # runtime, MCP, erros comuns
├── scripts/
│   ├── discover.py              # descoberta cross-platform (JSON)
│   └── mate.py                 # wrapper opcional: acha o CLI e executa
└── assets/
    └── pack-template/           # template mínimo de pack
        ├── automate-pack.json
        ├── pyproject.toml
        ├── README.md
        └── src/automate_pack_exemplo/{__init__.py,pack.py,handlers/main.py}
```

- `.opencode/skills/automate` no repositório passa a ser uma cópia gerada
  (ou um link) da fonte canônica, com teste de sincronia. Evita duas verdades.
- O wheel inclui `automate/skills/**` via `package-data`.
- O zip portátil sai da distribuição; o caminho oficial é o wheel instalado por
  `uv tool`.

### 4.3 Conteúdo do `SKILL.md` principal

Ordem e tamanho-alvo:

1. Quando usar (2–3 linhas).
2. Descobrir a instalação: rodar `scripts/discover.py`; ler `cli`, `python`,
   `state_dir`, `config`; nunca presumir caminho.
3. Executar: `<cli> /<pack> <sub> --opcao=valor`; `/` opcional fora da TUI.
4. Ler antes de escrever; pedir aprovação para `write`/`destructive`.
5. Mapper: âncora do `code:brief`, frescor, `code:search`/`code:read`.
6. Referências sob demanda (tabela).
7. MCP lite: usar por padrão; `--mcp off` só quando o usuário pedir.

Exemplo medido: o rascunho usado na medição (36 linhas) custou **528 tokens**.
É o alvo.

### 4.4 Validação

- `tests/test_skills.py`: frontmatter, nome/pasta, descrição, limites de linhas e
  tokens, links de referência existentes, ausência de caminho absoluto.
- `scripts/validate_skill.py` (ou `skills-ref validate` quando disponível).
- Rodar em CI em Windows e Linux.

---

## 5. Item 2 + 5 — Instalação e integração por comando

### 5.1 Comandos propostos

```text
auto-mate setup [--agents auto|all|opencode|claude|codex|omp]
                  [--scope user|project] [--mcp lite|off|full]
                  [--root DIR] [--dry-run] [--force] [--no-skill]

auto-mate skill install --agent <id|auto|all> [--scope user|project]
                           [--root DIR] [--path DIR] [--link] [--force] [--dry-run]
auto-mate skill list [--json]
auto-mate skill remove --agent <id|all> [--scope user|project] [--dry-run]
```

- `setup` é o caminho único para quem já tem o CLI instalado: `migrate` + skill +
  MCP lite + `doctor`. Ele **não recria** o ambiente uv; isso é papel do
  instalador.
- `skill install` serve para integrar sem repetir `setup`.
- `--path` é escape hatch manual (teste ou agente não suportado); não é um quinto
  adaptador oficial.
- `--link` usa symlink quando suportado; o padrão é cópia atômica (Windows sem
  privilégio de symlink).
- Estado em `state_dir()/agents.json` (destinos, versão, escopo, data).

### 5.2 Registro de agentes (somente os quatro)

Fonte única em `src/automate/integration/agents.py`:

| Agente | `--agent` | User | Project | MCP |
|---|---|---|---|---|
| OpenCode | `opencode` | `~/.config/opencode/skills` | `.opencode/skills` | `opencode.json[c]` → `mcp.servers` |
| Claude Code | `claude` | `~/.claude/skills` | `.claude/skills` | `claude mcp add` / `.mcp.json` |
| Codex | `codex` | `~/.agents/skills` | `.agents/skills` | `~/.codex/config.toml` (`[mcp_servers.*]`) |
| omp (oh-my-pi) | `omp` | `~/.omp/agent/skills` | `.omp/skills` | `~/.omp/agent/mcp.json` / `.omp/mcp.json` |

Notas:

- **Nenhum adaptador adicional nesta versão.** Gemini, Cursor, Copilot, Amp,
  goose, Cline, Roo, Continue, Windsurf, Zed e demais ficam fora do escopo; só
  entram por `--path` manual, sem promessa de suporte.
- `auto` detecta binário no PATH e/ou pasta de configuração existente. Se nada
  for detectado, **não instala em um diretório genérico**: lista os quatro IDs e
  pede `--agent <id>` ou `--path`.
- `all` grava nos quatro destinos de usuário; evitar duplicatas por nome.
- `--scope project` grava o diretório nativo de cada um dos quatro.
- Caminhos mudam com frequência: a tabela tem `metadata` de versão e um teste de
  contrato por agente; o `doctor` mostra o que foi instalado.

### 5.3 MCP lite por padrão

- `--mcp lite` é o **padrão**: servidor com `execute` + `help` apenas.
- `--mcp full` mantém as três ferramentas para quem precisa do catálogo.
- `--mcp off` remove o servidor; a skill continua funcionando via CLI.
- Novo entry point `automate-mcp` (`automate.mcp.server:main`) para o
  cliente MCP não depender de `python mcp_server.py` nem do Python do tool env.
- O `setup` configura o MCP nos quatro agentes detectados:
  - OpenCode: `opencode mcp add` (ou merge em `opencode.json[c]`).
  - Claude Code: `claude mcp add`.
  - Codex: `codex mcp add ... --`.
  - omp: `/mcp add` ou `.omp/mcp.json`.
- Para JSON/JSONC (OpenCode e omp), fazer merge conservador ou imprimir o
  snippet quando houver comentários; nunca reescrever o arquivo inteiro sem
  backup.
- `auto-mate mcp config --agent <id> --mode lite|full` pode ser um subcomando
  separado para quem quer só o snippet.

### 5.4 Instalação “do zero” no Windows

O usuário final não precisa ter Python nem uv. O instalador resolve tudo em
**dois passos**: rodar o instalador e abrir um terminal novo.

```powershell
# 1. instala uv, Python, CLI, packs, skill e MCP lite
irm https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/install.ps1 | iex

# 2. em um terminal novo
auto-mate --version
```

Ou, a partir do zip da release:

```powershell
Expand-Archive .\auto-mate-<versao>.zip -DestinationPath .\Auto-Mate
cd .\Auto-Mate
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

Passos internos do `install.ps1`:

1. **Instalar o uv** se não existir:
   - `winget install --id astral-sh.uv -e` quando winget estiver disponível;
   - senão `powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
2. **Provisionar Python**: `uv python install 3.12` (ou a versão escolhida).
3. **Baixar os artefatos** da release (wheel do núcleo + `.matepack` dos packs)
   para uma pasta temporária ou usar os arquivos locais do bundle de instalação.
4. **Instalar o núcleo** em ambiente gerenciado:
   `uv tool install --python 3.12 --force <automate-<versao>-py3-none-any.whl>`
   (com as deps do mapper via `--with`/`--with-requirements`, quando aplicável).
5. **Garantir o PATH**: o binário `automate` fica no `uv tool bin`
   (`%USERPROFILE%\.local\bin` no Windows). O instalador adiciona essa pasta ao
   PATH do usuário e ao processo atual.
6. **Preparar config**: `auto-mate migrate --quiet`.
7. **Instalar os packs**: `auto-mate /pack install --ref <cada .matepack>`.
8. **Integrar**: `auto-mate setup --agents auto --mcp lite`.
9. **Validar**: `auto-mate doctor` e `auto-mate --version`.

Resultado: abrir um terminal novo e chamar `automate` diretamente. Sem PyPI,
sem `pip`, sem `.venv` na raiz, sem bootstrap na primeira execução.

Observações:

- O wheel é instalado por caminho local; publicar no PyPI fica para depois.
- O `install.ps1` é idempotente: se já houver instalação, detecta a versão e
  delega para `auto-mate update` (ou `-Update`) em vez de reinstalar do zero.
- Se o PATH não puder ser alterado, o instalador cria um shim em
  `%LOCALAPPDATA%\automate\bin\auto-mate.cmd` e informa o caminho.
- `install.sh` pode existir para CI/desenvolvimento em Linux/macOS, mas o alvo
  desta versão é Windows.
- **A versão portable (zip + `.venv` + `Auto-Mate.exe` stub) sai da
  distribuição.** Ela exigia Python no PATH, criava um runtime paralelo e não
  levava a skill. O instalador uv + wheel é o caminho oficial.
- `docs/instalacao.md` vira uma página única com o quickstart, a tabela dos quatro
  agentes e o trade-off de tokens.

### 5.5 Artefatos da release

| Artefato | Papel |
|---|---|
| `automate-<versao>-py3-none-any.whl` | núcleo instalado por `uv tool install` |
| `automate-<versao>.tar.gz` | sdist (opcional, para build/auditoria) |
| `<pack>-<versao>.matepack` | packs instalados por `/pack install` |
| `install.ps1` | instalador Windows do zero (uv + Python + wheel + packs + setup) |
| `SHA256SUMS` | integridade |

O wheel é o **pacote instalável do núcleo**: contém o código, os metadados, as
dependências, a skill e os entry points `auto-mate`/`automate-mcp`. É o que
o `uv tool install` consome; sem ele, o instalador teria de baixar o fonte e
construir no PC do usuário (mais lento, exige backend de build e é menos
reproduzível). Os packs continuam separados em `.matepack`.

Fora da release: `automate-<versao>-portable.zip`, `Auto-Mate.exe` e
`requirements-portable.txt`. Se houver necessidade de instalação offline, o
substituto é um **bundle de instalação** (zip com `install.ps1` + wheel +
`.matepack` + uv/Python em cache), não um runtime portátil.

### 5.6 Rotina de atualização

Atualização é um fluxo separado da instalação, mas usa os mesmos artefatos e o
mesmo manifesto. O comando de entrada é:

```text
auto-mate update [--check] [--yes] [--core] [--packs] [--all]
                   [--version <versao>] [--from <dir|manifest>]
                   [--rollback] [--dry-run]
```

- `--check` não escreve nada; compara a versão atual com o manifesto remoto e
  devolve `0` (atualizado) ou `2` (atualização disponível).
- `--core` atualiza só o núcleo; `--packs` só os packs; `--all` (padrão) os dois.
- `--version` fixa uma versão; sem ele, usa a última release estável.
- `--from` permite atualização offline a partir de um bundle local.
- `--rollback` reinstala a última versão funcional guardada.

#### Manifesto da release

Cada release publica um `release.json` (além do `SHA256SUMS`):

```json
{
  "schema": 1,
  "version": "0.4.0",
  "python": "3.12",
  "core": {
    "wheel": "automate-0.4.0-py3-none-any.whl",
    "sha256": "..."
  },
  "packs": {
    "mapper": {
      "version": "0.2.0",
      "file": "mapper-0.2.0.matepack",
      "sha256": "..."
    }
  },
  "notes": "Principais mudanças desta versão"
}
```

O `install.ps1` e o `auto-mate update` leem esse manifesto; o `SHA256SUMS`
continua para verificação manual. Se o manifesto não existir, o atualizador cai
para a API de releases do GitHub e avisa.

#### Fluxo do `auto-mate update`

1. **Preflight**: `doctor`, versão atual, espaço em disco, uv disponível,
   manifesto e hashes.
2. **Backup**: salva `automate.json`, overlay, `agents.json`, `index.json` e o
   manifesto da versão atual em `state_dir()/updates/<versao>/`.
3. **Core**: baixa o wheel para `updates/<versao>/`, confere o SHA-256 e roda
   `uv tool install --python <pin> --force <wheel>` (com as deps do mapper via
   `--with-requirements`).
4. **Packs**: baixa apenas os `.matepack` alterados, confere o hash e roda
   `/pack install --ref <arquivo> --force`; `state/workspace/<pack>` é preservado.
5. **Migrate**: `auto-mate migrate --quiet` (idempotente).
6. **Skill + MCP**: `auto-mate setup --agents auto --mcp <modo> --force`
   reaplica a skill nos destinos registrados e atualiza a config MCP, sem mexer
   no ambiente uv.
7. **Doctor**: valida versão, packs, agentes, MCP e runtime.
8. **Resumo**: mostra versão anterior/nova, packs atualizados e notas.

#### Windows: processo destacado

No Windows, o `auto-mate update` não pode substituir o próprio `.exe`/ambiente
enquanto está rodando, e o MCP pode manter arquivos abertos. Por isso o core é
atualizado por um **helper destacado**:

- o CLI baixa e valida os artefatos, grava `updates/pending.json` e inicia
  `powershell -File automate-update.ps1` em processo separado;
- o CLI termina; o helper espera o processo liberar os arquivos, roda
  `uv tool install`, packs, `setup` e `doctor`, e grava o log em
  `state_dir()/updates/update-<timestamp>.log`;
- se houver `automate-mcp` rodando, o helper avisa que o agente precisa
  reconectar/reiniciar após a atualização.

Em Linux/macOS o fluxo pode ser direto, sem helper.

#### Rollback

- Guardar o wheel e os `.matepack` **apenas da última versão anterior** em
  `state_dir()/updates/<versao>/`; a atualização seguinte substitui esse backup.
- `auto-mate update --rollback` reinstala o wheel anterior e os packs daquela
  versão, roda `migrate`/`setup`/`doctor` e restaura o backup de config se a
  migração falhar.
- O rollback não apaga `state/workspace/`; dados de mapper, RAG e logs ficam
  intactos.

#### Segurança e idempotência

- HTTPS + SHA-256 obrigatório; hash divergente aborta antes de instalar.
- `--dry-run` mostra o plano completo sem baixar/instalar.
- `--yes` só pula confirmação; não ignora hash nem política.
- Atualização é idempotente: rodar de novo na mesma versão não altera nada.
- Sem checagem automática de rede na inicialização; `doctor` pode mostrar
  “atualização disponível” apenas se houver cache local de `--check`.
- O instalador também é idempotente: `install.ps1 -Update` reusa o fluxo do
  `auto-mate update` em vez de duplicar lógica.

---

## 6. Item 3 — Migração para uv (sem compatibilização)

### 6.1 Decisão

O projeto ainda não tem usuários, então o runtime antigo (`python -m venv` +
`pip`, bootstrap em `state/runtime/venv`, `.venv` do portátil) será **removido**,
não mantido em paralelo. O uv passa a ser o único gerenciador de ambiente:

| Uso | Comando |
|---|---|
| Instalar o CLI no PC | `uv tool install --python 3.12 <wheel>` |
| Provisionar Python | `uv python install 3.12` |
| Criar venv de pack | `uv venv --python 3.12 state/packs/<cmd>/venv` |
| Instalar deps do pack | `uv pip install --python <pack-python> -r requirements.txt` |
| Adicionar deps ao ambiente do CLI | `uv tool install <wheel> --with-requirements <requirements>` |
| Desenvolvimento | `uv sync --extra dev` + `uv run pytest` |
| Rodar sem instalar | `uv run --project . automate ...` |

### 6.2 O que muda no código

- **Núcleo**: o CLI instalado roda no ambiente do `uv tool`; não há mais
  `ensure_runtime`/re-execução no `state/runtime/venv`.
- **`bootstrap/runtime.py` e `bootstrap/deps.py`**: remover o bootstrap de venv e
  a lista `BASE_REQUIREMENTS` (o `pyproject.toml` + `uv.lock` passam a ser a
  verdade).
- **`packs/runtime.py`**: trocar `python -m venv` e `pip install` por
  `uv venv` + `uv pip install --python`; o marker continua comparando o hash do
  `requirements.txt`.
- **`/mapper install`**: instalar as deps do mapper no ambiente do CLI via
  `uv pip install --python <sys.executable> -r requirements.txt` ou, no
  instalador, `uv tool install <wheel> --with-requirements <mapper requirements>`.
  O `install.ps1` de 657 linhas do mapper pode ser reduzido a um wrapper fino.
- **`scripts/setup_portable.ps1` / `requirements-portable.txt`**: substituir por
  `install.ps1` + `pyproject.toml`/`uv.lock`.
- **Launcher `auto-mate.cmd`/`automate.ps1`**: manter apenas como shim de
  desenvolvimento apontando para `uv run`; o usuário final usa o binário do
  `uv tool`.
- **Configuração**: `UV_CACHE_DIR=<state>/runtime/uv-cache` e
  `UV_PYTHON_INSTALL_DIR=<state>/runtime/python` para não poluir o cache global.
- **Offline**: `uv pip install --offline` / `--find-links`; o
  `AUTOMATE_WHEELHOUSE` pode mapear para `--find-links`.
- **`doctor`**: passa a reportar `uv --version`, o Python do tool env, o caminho
  do binário `automate` e o venv de cada pack.

### 6.3 Desenvolvimento e CI

- Adicionar `uv.lock`; CI usa `uv sync --frozen --extra dev` e
  `uv run pytest`.
- `pyproject.toml` ganha `[dependency-groups]` (ou mantém `[project.optional-dependencies]`)
  para `dev`, `exe` etc.
- Remover instruções de `pip install -e ".[dev]"` da documentação; o comando
  único é `uv sync`.
- O build da release continua com `python -m build` (ou `uv build`), mas a
  instalação do usuário final é `uv tool install <wheel>`.

### 6.4 O que remover (sem camada de compatibilidade)

- `src/automate/bootstrap/` (runtime e deps) e o re-exec.
- `state/runtime/venv`, marker e locks antigos.
- `requirements-portable.txt`, `setup_portable.ps1`, `scripts/setup_portable.ps1`.
- `Auto-Mate.exe` stub e o zip portátil (a versão portable sai da
  distribuição).
- Qualquer opção `--runtime`, `AUTOMATE_NO_BOOTSTRAP` e fallback de pip.

---

## 7. Item 4 — Desenvolvimento de packs sob demanda

### 7.1 Onde fica

**Decisão:** apenas uma referência na skill principal, sem skill separada. O
conteúdo fica em `references/plugin-development.md`, **sempre instalado junto**
da skill principal, e só é lido quando o usuário pede para criar/editar um pack.
Assim não há um segundo `SKILL.md` para instalar, versionar e testar, e o
desenvolvimento de packs está disponível em qualquer instalação.

```text
src/automate/skills/automate/
├── SKILL.md
├── references/
│   ├── plugin-development.md   # contrato, distribuição e exemplos
│   └── ...
└── assets/
    └── pack-template/...
```

Se o volume crescer muito, a referência pode ser dividida em
`references/pack-contract.md` e `references/pack-distribution.md`; a skill
principal continua apontando para o arquivo de entrada.

### 7.2 Fluxo na distribuição (sem checkout)

1. Confirmar que o usuário quer criar um pack; não scaffoldar sem pedido.
2. Descobrir a instalação (`discover.py`) e verificar `/pack list` e `/dev`.
3. Se `/dev` não estiver instalado, instalar o `.matepack` do pack `dev` a partir
   da release (com aprovação) **ou** usar o template da skill.
4. Escolher uma pasta de trabalho fora do pacote (ex.: `~/automate-packs`).
5. Scaffold: `auto-mate /dev plugin --name <nome> --root <dir>` ou copiar
   `assets/pack-template`.
6. Implementar `pack.py` (manifesto) e `handlers/` (contrato
   `(sucesso, dados | None)`), usando `API_VERSION` (`>=3,<4`).
7. Validar: `/pack install --ref <dir> --force` (ou `--dry-run` quando houver),
   `/pack doctor`, `/help` e um comando de fumaça.
8. Empacotar: `auto-mate /dev pack --name <dir>` (ou
   `python -m automate.matepack <dir>`); instalar o `.matepack` em outra
   máquina com `/pack install --ref`.
9. Se usar deps extras: `runtime: "venv"` + `requirements.txt` +
   `pack_python("<nome>")`; nunca importar dep pesada no `pack.py` de descoberta.

### 7.3 Regras para a skill

- Não escrever em `state/`, no pacote instalado ou em `knowledge/` sem pedido.
- Não instalar nem remover packs sem aprovação explícita.
- Sempre testar em um diretório temporário/workspace antes de publicar.
- Documentar versão em `pyproject.toml` **e** `automate-pack.json`.
- Explicar que `.matepack` não resolve dependências; o runtime é do pack.

---

## 8. Item 5 — Integração com os principais agentes

### 8.1 Escopo desta versão: exatamente quatro agentes

**MVP**, aqui, é o conjunto de agentes com **suporte oficial, adaptador
dedicado, instalação automática, teste e `doctor`** nesta versão. Não há fase 2
nesta entrega e não há adaptador genérico: são exatamente quatro.

| Adaptador | User | Project | Por que está no MVP |
|---|---|---|---|
| `opencode` | `~/.config/opencode/skills` | `.opencode/skills` | pedido explícito; diretório próprio + compatibilidade |
| `claude` | `~/.claude/skills` | `.claude/skills` | único que **não** lê `.agents/skills`; precisa de caminho próprio |
| `codex` | `~/.agents/skills` | `.agents/skills` | usa o diretório neutro; valida esse caminho |
| `omp` | `~/.omp/agent/skills` | `.omp/skills` | pedido explícito; lê múltiplas origens |

Níveis de suporte nesta versão:

| Nível | O que garante |
|---|---|
| **Oficial** | os quatro acima: instalação, detecção, `skill list/remove`, `doctor` e teste em HOME temporário |
| **Manual** | `--path <dir>` para qualquer outro diretório; sem teste automatizado e sem promessa de compatibilidade |

O que **não** entra nesta versão:

- Gemini, Cursor, Copilot/VS Code, Amp, goose, Cline, Roo, Continue, Windsurf,
  Zed, Kiro, OpenHands, Hermes, OpenClaw e qualquer outro agente;
- adaptador genérico `agents` (não haverá “quinto destino”);
- configurar MCP em agentes fora dos quatro;
- comandos nativos de instalação de terceiros (`gemini skills install`,
  `amp skill add` etc.);
- `--scope project` para agentes não suportados.

Critério de aceite do MVP:

- `auto-mate skill install --agent auto` detecta e instala nos quatro
  presentes na máquina; se nenhum for detectado, falha com a lista de IDs.
- `auto-mate skill install --agent all` grava nos quatro, no máximo uma cópia
  por agente, e é idempotente.
- `auto-mate skill list` e `doctor --json` mostram os destinos.
- Teste automatizado em HOME temporário cobre os quatro adaptadores.
- Documentação mostra o caminho e o comando de cada um dos quatro.

### 8.2 Detecção

- Binário no PATH: `opencode`, `claude`, `codex`, `omp`.
- Pasta de configuração existente: `~/.config/opencode`, `~/.claude`,
  `~/.codex`, `~/.omp`.
- `--agent auto` instala só nos detectados; `--agent all` nos quatro.
- `auto-mate doctor --json` inclui `agents: [{id, detected, installed, path,
  scope, version}]` apenas para os quatro.

### 8.3 Formato de instalação

- Cópia atômica: `tmp` + `rename`, backup do destino anterior.
- `--link` para symlink (quando o SO permitir); documentar que Windows pode
  exigir modo desenvolvedor.
- Remover entradas antigas com segurança; nunca apagar a pasta inteira do agente.
- Registrar em `state_dir()/agents.json`; `skill list` lê daí e confere o disco.
- `--dry-run` obrigatório em testes; `--force` para sobrescrever versão.

### 8.4 Comandos nativos

- OpenCode: `opencode mcp add` (MCP); skill é cópia.
- Claude Code: `claude mcp add` (MCP); skill é cópia em `~/.claude/skills`.
- Codex: `codex mcp add ... --` (MCP); skill em `~/.agents/skills`.
- omp: `/mcp add` (MCP); skill em `~/.omp/agent/skills`.
- Quando o comando nativo não existir ou for interativo, imprimir o snippet e
  pedir confirmação; não editar JSONC com comentários às cegas.

---

## 9. MCP — o que manter e o que enxugar

O MCP lite passa a ser o caminho padrão; o CLI continua funcionando sem ele.

1. **`mcp.mode`**: `lite` (padrão, `execute` + `help`), `full` (atual) e `off`.
2. **`commands` resumido**: parâmetro `detail=summary` (ou ferramenta separada)
   devolve uma linha por pack (~107–363 tokens) em vez de 2.134; o detalhe fica
   para `help`.
3. **Instruções menores**: apontar para a skill e para o CLI; não repetir o
   protocolo inteiro.
4. **Anotações de ferramenta** (`readOnlyHint`, `destructiveHint`) para clientes
   que exibem aprovação.
5. **Config gerada** por `auto-mate mcp config` com `--mode lite|full`.
6. **Modo**: o `setup` instala `lite` por padrão; `full` é opt-in e o servidor
   aceita os dois modos.

---

## 10. Fases, entregáveis e esforço

| Fase | Entrega | Esforço |
|---|---|---:|
| 0 | `scripts/measure_context.py`, baseline e orçamento na CI | 0,5 dia |
| 1 | Skill padrão Agent Skills, enxuta, referências, `discover.py`, validador e teste | 2 dias |
| 2 | Empacotar skill no wheel, sincronizar `.opencode`, release | 1 dia |
| 3 | `automate integration` (registro + `skill install/list/remove` + `setup`) dos quatro agentes | 3 dias |
| 4 | Migração completa para uv (núcleo, packs, `/mapper install`, instalador) | 3–4 dias |
| 5 | `references/plugin-development.md` + template + fluxo de distribuição | 2 dias |
| 6 | MCP lite/summary + configuração dos quatro + testes | 1–2 dias |
| 7 | Instalador Windows do zero, PATH, docs, release e smoke | 2 dias |
| 8 | Rotina de atualização, `release.json`, rollback e helper Windows | 2–3 dias |

Total estimado: **14–18 dias** de desenvolvimento, com testes.

### 10.1 Commits sugeridos

1. `test: mede custo de contexto e fixa orçamento`
2. `feat(skill): adota Agent Skills e divide referências`
3. `build: inclui skill no wheel e no instalador`
4. `feat(integration): registro dos quatro agentes e skill install`
5. `feat(setup): instalação única e doctor de agentes`
6. `feat(runtime): migra núcleo e packs para uv`
7. `feat(installer): instala uv/python/tool e publica no PATH`
8. `feat(skill): autoria de packs sob demanda`
9. `feat(mcp): modo lite e catálogo resumido`
10. `feat(update): check, atualização de core/packs e rollback`
11. `feat(update): helper destacado para Windows e release.json`
12. `docs: guia de integração, atualização e desenvolvimento de packs`
13. `chore(release): valida artefatos e smoke`

---

## 11. Testes e critérios de aceite

### 11.1 Testes

- `tests/test_skills.py`: frontmatter, nome/pasta, descrição, tokens/linhas,
  referências existentes, nenhum caminho absoluto.
- `tests/test_integration_agents.py`: tabela dos quatro, detecção, dry-run,
  cópia atômica, idempotência, `--path`, `--scope project`, remoção.
- `tests/test_setup.py`: `setup --dry-run`, ordem das etapas, `--no-skill`,
  `--mcp lite|off|full`.
- `tests/test_runtime_uv.py`: comandos uv esperados, `uv tool install`,
  `uv venv`/`uv pip install` dos packs, ausência de pip, marker, offline.
- `tests/test_installer.py`: instalação em HOME temporário com `uv` fake,
  PATH/shim, wheel local, packs e `setup`.
- `tests/test_update.py`: `--check`, manifesto, hash inválido, atualização só de
  core/packs, idempotência, `--dry-run`, rollback e preservação de workspace.
- `tests/test_update_windows.py`: helper destacado, lock de arquivo, log e
  detecção de MCP em execução.
- `tests/test_pack_template.py`: template instala e executa; `/pack doctor` ok.
- `tests/test_context_budget.py`: limites da seção 2.2.
- `tests/test_mcp_lite.py`: tools/list, `commands` summary, política intacta e
  entry point `automate-mcp`.
- Smoke de release: wheel contém skill; instalador instala e `automate
  --version` responde em terminal novo.

### 11.2 Aceite

- [ ] Skill válida no `skills-ref validate` (ou validador próprio) e carregada
      por OpenCode, Claude Code, Codex e omp.
- [ ] `install.ps1` em uma máquina Windows sem Python/uv instala uv, Python,
      wheel, packs, skill e MCP lite; `auto-mate --version` funciona em um
      terminal novo.
- [ ] `auto-mate setup --dry-run` mostra skill e MCP sem alterar nada.
- [ ] `auto-mate setup --agents auto` instala nos quatro detectados e é
      idempotente.
- [ ] `auto-mate skill install --agent all --scope project` grava apenas os
      quatro diretórios esperados.
- [ ] `auto-mate doctor --json` reporta uv, Python, binário, packs e agentes.
- [ ] Nenhum caminho de execução usa `python -m venv`/`pip`; só uv.
- [ ] Skill principal ≤ 900 tokens; referências ≤ 2.000; CI falha se estourar.
- [ ] Pack criado pelo template instala, aparece em `/help`, executa e gera
      `.matepack`.
- [ ] MCP `lite` é o padrão; `full` funciona quando solicitado.
- [ ] `auto-mate update --check` detecta versão nova sem escrever nada.
- [ ] `auto-mate update --all` atualiza core, packs, skill e MCP preservando
      `state/workspace`; rodar de novo não altera nada.
- [ ] Hash inválido aborta antes de instalar; `--rollback` volta à versão
      anterior e `doctor` fica verde.
- [ ] `uv run pytest` verde em Windows e Linux.

---

## 12. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Caminhos de agentes mudam | registro versionado, `doctor`, teste por agente, `--path` |
| Symlink no Windows falha | cópia atômica por padrão; `--link` opcional |
| JSONC com comentários | usar comando nativo; senão imprimir snippet; backup antes de merge |
| uv ausente/offline | instalador instala uv; se offline, aceita uv local no PATH e falha com instruções |
| PATH não atualiza na sessão | adicionar ao PATH do usuário e imprimir instrução para abrir terminal novo; criar shim de fallback |
| uv tool env alterado por `--with` | reinstalar com `uv tool install --force`; documentar que deps extras ficam no tool env |
| Skill sem MCP burla política | skill exige aprovação; MCP lite é o padrão |
| Regressão de tokens | orçamento na CI e `measure_context.py` |
| Duas cópias da skill | fonte canônica + sincronização/teste |
| Runtime duplicado | uv tool para o núcleo + venv por pack; `doctor` mostra os caminhos |
| Instalação/atualização parcial | tmp + rename, marker, `release.json`, rollback e `--dry-run` |
| Arquivo travado no Windows durante update | helper destacado após o CLI sair; aviso para reconectar MCP |
| Atualização quebra dados | backup de config/índice; migração idempotente; workspace intocado |
| Manifesto/asset indisponível | fallback para API de releases; erro claro e versão atual preservada |
| Pack quebra a descoberta | template importa pesado só no handler; teste de import limpo |

---

## 13. Decisões aprovadas

1. **Default de integração:** `setup --agents auto --scope user --mcp lite`.
2. **MCP:** `lite` é o padrão; `full` fica disponível por opção.
3. **Skill de packs:** apenas `references/plugin-development.md`, sempre
   instalado junto da skill principal, sem skill separada.
4. **Runtime:** uv obrigatório, sem fallback pip/venv; o instalador provisiona uv
   e Python.
5. **Fonte canônica da skill:** `src/automate/skills/` com cópia sincronizada
   em `.opencode/skills/` para o checkout.
6. **Escopo desta versão:** exatamente OpenCode, Claude Code, Codex e omp; sem
   adaptador genérico e sem fases adicionais.
7. **Distribuição:** sem PyPI nesta versão; `uv tool install` a partir do wheel
   local da release.
8. **`AGENTS.md`:** não faz parte da integração; continua documentação do
   repositório (e pode ser enxugado em plano separado).
9. **Atualização:** comando `auto-mate update` (com `--check`); o rollback
   mantém apenas a última versão anterior.

---

## 14. Referências consultadas

- Agent Skills — especificação: https://agentskills.io/specification
- uv — instalação: https://docs.astral.sh/uv/getting-started/installation/
- uv — tool install: https://docs.astral.sh/uv/concepts/tools/
- OpenCode — skills: https://opencode.ai/docs/skills
- OpenCode — MCP: https://opencode.ai/docs/mcp/
- Claude Code — skills: https://code.claude.com/docs/en/skills
- Claude Code — MCP: https://code.claude.com/docs/en/mcp
- Codex — skills: https://developers.openai.com/codex/skills
- Codex — MCP: https://developers.openai.com/codex/mcp
- omp (oh-my-pi) — skills: https://omp.sh/docs/skills
- omp — MCP: https://omp.sh/docs/mcp

---

## 15. Questões em aberto (menores)

- Versão padrão do Python provisionado pelo uv: 3.12, 3.13 ou a mais nova com
  wheels estáveis? (Recomendação: 3.12.)
- Instalar uv via `winget` quando disponível e cair para o script oficial, ou
  sempre usar o script oficial para comportamento uniforme?
- Se haverá um bundle offline (`install.ps1` + wheel + `.matepack` + cache de
  uv/Python) para máquinas sem internet.
- Quais packs instalar automaticamente no `install.ps1`: todos os da release ou
  um conjunto mínimo (`mapper`, `dev`, `pack`)?
- Nome do comando de integração: `setup` (recomendado) ou `install`?
- Formato do `release.json`: incluir também um campo `min_installer` para
  bloquear atualizações em instaladores muito antigos?
