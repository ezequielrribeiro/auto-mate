# Plano — Distribuição do Auto-Mate (SDK, pacotes de plugin e execução autônoma)

> **Documento hist?rico (planejamento).** Pode citar comandos, flags e caminhos antigos; a refer?ncia atual s?o README, `docs/instalacao.md`, `docs/task-runner.md` e as skills.

**Status:** todas as ondas concluídas (W0–W7, 01/12/2026). Release validada com
`scripts/release.py` e documentada em `docs/instalacao.md`. Detalhe da W1 em `docs/plano-distribuicao-w1.md`.
**Objetivo:** transformar o repositório num **produto instalável**: um núcleo
(`automate`) publicável, plugins como **pacotes independentes** (wheel/`.matepack`)
instaláveis e removíveis, e um launcher que na **primeira execução** prepara as
dependências sozinho.
**Fora do escopo:** reescrever a lógica de negócio de qualquer pack, publicar em
índice público (PyPI) já na primeira entrega, suportar Linux/macOS além do que os
packs já declaram (`PLATFORM`), e multi-tenant.

---

## 1. Princípios

1. **O núcleo não conhece plugin por caminho de arquivo.** Descobre por *entry point*
   (instalado) ou por *store* de pacotes (sem pip). Zero `commands/packs/*/pack.py`
   hardcoded no loader.
2. **Plugin não conhece a estrutura do repositório.** Nada de `commands/complements/...`,
   nada de `Path(__file__).parents[N]` chegando na raiz do repo, nada de
   `PROJECT_ROOT`. Só o que está em `automate.api` + `importlib.resources`.
3. **Estado do usuário é do usuário.** Workspace, runs, knowledge, venvs de pack e
   config local vivem num *state dir* (`%LOCALAPPDATA%\automate`), nunca dentro do
   pacote instalado (que é read-only e versionado).
4. **Falhar cedo e alto.** Manifesto inválido, API incompatível, plataforma errada ou
   dependência ausente são detectados na descoberta, com mensagem acionável — não no
   meio de um subcomando.
5. **Instalação idempotente e atômica.** Reexecutar não corrompe; interromper no meio
   não deixa estado parcial (mesmo padrão que o `mapper/install.ps1` já usa).

---

## 2. Diagnóstico (evidências no código atual)

| Fato | Evidência |
|---|---|
| Plugins e bibliotecas são pastas do repo | 9 packs em `commands/packs/` + 7 libs em `commands/complements/` e `work_analysis.py` |
| Acoplamento por nome de módulo | 43 imports `commands.complements.*` dentro de `commands/packs/` |
| Acoplamento interno entre libs | 86 imports `commands.complements.*` dentro de `commands/complements/` |
| Libs importam o núcleo por caminho | 24 imports `from core.*` nos complements |
| Descoberta é varredura de diretório | `core/packs/registry.py:31` (`os.listdir` de `commands/packs`) |
| Loader injeta a raiz no `sys.path` | `core/loader.py:17-18` |
| Raiz do projeto calculada por `__file__` | `core/loader.py:11`, `core/packs/config.py:20`, `core/mcp/runner.py:14`, `rag_core/sources.py:15`, `watcher_core/config.py:15`, `mapper_core/paths.py:6` |
| Config aponta para caminho do repo | `automate.json`: `commands/complements/mapper/fixture/exemplo-locadora/docker-compose.yml` e `watcher.workspace: commands/complements/watcher/workspace` |
| Binário não versionado dentro do repo | `desktop/handlers/apps.py:16` → `commands/complements/load_app_plugin/VirtualDesktop11.exe` (pasta **não existe** mais) |
| MCP depende do layout | `core/mcp/catalog.py:17` chama `discover("commands.packs")`; `core/mcp/runner.py` monta `.venv` e `automate.py` a partir de `ROOT` |
| Deps do núcleo e dos packs no mesmo lugar | `requirements*.txt` na raiz; `requirements-mapper.txt` mistura deps do CLI e do venv do mapper |
| Instalação de pack já existe, mas só para um pack | `commands/complements/mapper/install.ps1` + `/mapper install` |
| Volume do mapper domina | 1,18 MB de arquivos (fora vendor/workspace) contra 492 KB de todo o resto dos complements |

Consequências: não dá para instalar só `/docker`; não dá para atualizar um pack sem
mexer no repo; não dá para o usuário final rodar sem clonar e sem saber qual
`requirements*.txt` escolher; e qualquer empacotamento (pyinstaller, wheel) congela
caminhos inválidos.

---

## 3. Arquitetura alvo

```
automate/                        # repositório
├─ pyproject.toml                   # dist "automate" (SDK + builtins)
├─ src/automate/
│  ├─ __init__.py                   # __version__, API_VERSION
│  ├─ __main__.py                   # python -m automate
│  ├─ bootstrap/                    # primeira execução (§4.6)
│  │  ├─ runtime.py                 # resolve venv/python, re-exec
│  │  └─ deps.py                    # hash do requirements, lock, marker
│  ├─ cli/                          # app.py, log.py, logo.py (ex-tui_*)
│  ├─ plugins/                      # descoberta (§4.3)
│  │  ├─ entrypoints.py             # importlib.metadata, grupo "automate.packs"
│  │  ├─ store.py                   # state/packs/*/pack.json
│  │  └─ loader.py                  # registro final + check_duplicates
│  ├─ api/                          # superfície pública p/ plugins (§4.1)
│  ├─ packs/                        # manifesto, args, dispatch, helpers
│  ├─ commands/                     # builtins: help, pack
│  ├─ security/, mcp/, run/
│  └─ paths.py                      # app_dir, state_dir, config, pack_data
├─ packs/                           # plugins como dists independentes
│  ├─ docker/    pyproject.toml  src/automate_pack_docker/{pack.py,handlers/,resources/}
│  ├─ web/ db/ dev/ llm/ desktop/   (idem)
│  ├─ rag/ watcher/                 (idem, libs absorvidas)
│  └─ mapper/                       (idem, fixture em resources/, venv de runtime declarado)
├─ tests/
├─ scripts/
└─ docs/
```

Estado em disco (fora do repo):

```
%LOCALAPPDATA%\automate\
├─ automate.json               # config efetiva do usuário
├─ automate.local.json         # overlays (paths da máquina)
├─ runtime\
│  ├─ venv\                       # deps do núcleo (criado na 1ª execução)
│  └─ marker.json                 # hash/versão → invalidação
├─ packs\
│  ├─ index.json                  # registro de instalados
│  └─ docker\1.2.0\               # store sem pip (modo frozen/offline)
├─ workspace\<pack>\              # knowledge, runs, logs
└─ logs\
```

### 3.1 Modelo de distribuição

| Canal | Artefato | Quando usar |
|---|---|---|
| Fonte | clone + `auto-mate.cmd` | desenvolvimento (hoje) |
| pip/pipx | `automate-<ver>-py3-none-any.whl` | usuário com Python 3.10+ |
| Executável | `Auto-Mate.exe` (stub launcher) + runtime venv | usuário sem Python “sabido” (ver D3) |
| Packs | `automate_pack_<nome>-<ver>-py3-none-any.whl` e `.matepack` (zip offline) | instalação/remoção por `/pack` |

Todos convergem para o mesmo `state_dir` e a mesma descoberta — o pack instalado por
`pip install` e por `auto-mate /pack install arquivo.matepack` é o mesmo objeto.

---

## 4. Contratos

### 4.1 Superfície pública do SDK

`automate/api/__init__.py` reexporta **apenas** o que um pack pode usar:

```python
from automate.api import (
    # manifesto
    PackManifest, SubCommand, Option, Action,
    # execução
    Args,
    # config/estado
    get_config, config_section, state_dir, pack_state_dir, pack_data, resource_path,
    # utilidades
    escape, redact, result_block, ps_launch, run_capture,
)
```

Regras:

- **`automate.api` é estável dentro de `API_VERSION`.** Internos (`automate.mcp`,
  `automate.run`, `automate.packs.dispatch`) podem mudar a qualquer release.
- `API_VERSION: int` em `automate/__init__.py`. O pack declara
  `api = ">=3,<4"`. Descoberta recusa pack fora da faixa com mensagem clara.
- Todo acesso a recurso embarcado é por `pack_data(pkg, "resources/fixture/x.yml")`
  (`importlib.resources.files`), **nunca** `__file__`.
- Todo acesso a escrita é por `pack_state_dir("mapper")` (`state_dir/packs/mapper`),
  criado sob demanda.

Rename `core` → `automate` (D2): mecânico, mas com **shim de depreciação**
(`core/__init__.py` que reexporta e emite `DeprecationWarning`) por um ciclo, porque
`runfile.local.py`, `mcp_server.py` e scripts do usuário importam `core.run`/`core.*`.

### 4.2 Formato do pack

Um pack é um pacote Python comum. Metadados no `pyproject.toml`:

```toml
[build-system]
requires = ["flit_core>=3.9"]
build-backend = "flit_core.buildapi"

[project]
name = "automate-pack-docker"
version = "0.7.0"
requires-python = ">=3.10"
dependencies = []                      # deps leves no interpretador do CLI
description = "Ambientes e contêineres Docker"

[project.entry-points."automate.packs"]
docker = "automate_pack_docker.pack:PACK"

[tool.automate]
api = ">=3,<4"                         # API_VERSION do núcleo
command = "docker"                     # /docker
config_section = "docker"              # automate.json -> docker
platform = ""                          # "", "win32", ...
state = "docker"                       # state/packs/docker
runtime = ""                           # "venv" quando o pack precisa de venv próprio
resources = "automate_pack_docker/resources"
```

Regras de empacotamento:

- **Import package próprio** (`automate_pack_docker`), nunca subpacote de um
  namespace compartilhado — evita colisão e permite `pip uninstall` limpo.
- `pack.py` continua **só constantes** (importável sem PyYAML/sqlglot, como hoje em
  `mapper_core/pack_manifest.py`); handlers em módulos separados, carregados por
  `SubCommand.load()`.
- `SubCommand.target` usa caminho absoluto do pacote:
  `automate_pack_docker.handlers.env:run`.
- O wheel carrega `resources/` (fixtures, compose, templates) como *package data*.
- `.matepack` = zip com `pack.json` (metadados acima serializados), a árvore do
  pacote e `wheels/` opcional (deps para instalação offline). Não exige pip.
- `pack.json` é o mesmo contrato do `[tool.automate]` — um único schema,
  validado por `automate.plugins.schema`.

### 4.3 Descoberta (precedência)

`automate/plugins/loader.py`:

1. **builtins** registrados em código (`/help`, `/pack`);
2. `--pack-dir` explícito (repetível) → store local;
3. `AUTOMATE_PACKS` (lista separada por `;`);
4. entry point group `automate.packs` (dists instaladas);
5. `state_dir/packs/*` (store).

Cada entrada traz origem (`builtin|entrypoint|store|path`) para `/pack list` e para
mensagem de erro em duplicidade. `check_duplicates` continua falhando, agora citando
as duas origens. O registro `state/packs/index.json` é **cache** (nome → dist, versão,
entry point, hash) reconstruível por `auto-mate /pack doctor --rebuild`.

Impacto em quem já consome `discover()`: `core/mcp/catalog.py` e
`mapper_core/packs.py` passam a chamar `automate.plugins.discover_packs()`.
`mapper_core.packs` deixa de importar `core.packs.registry`.

### 4.4 Configuração e caminhos

`automate/paths.py`:

```python
app_dir()            # onde o SDK/executável mora (read-only, assets)
state_dir()          # AUTOMATE_HOME → platformdirs.user_data_dir("automate")
config_file()        # --config → AUTOMATE_CONFIG → state_dir/automate.json
                     #   → (legado) raiz do repo, apenas leitura, com aviso
pack_data(pkg, rel)  # importlib.resources
pack_state_dir(name) # state_dir/packs/<name>
runtime_dir()        # state_dir/runtime
```

Regras:

- `automate.json` continua **um arquivo único** (não quebrar a decisão do
  `/packs`); cada pack valida a própria seção no `/pack doctor`.
- Defaults versionados ficam em `automate.example.json` no repo; o usuário recebe
  uma cópia no `state_dir` na primeira execução (nunca sobrescrita depois).
- Nenhum default de config pode apontar para dentro do repo. `watcher.workspace`,
  `docker.environments[...]` e afins passam a ser relativos ao `state_dir` ou
  absolutos no overlay local.
- `AUTOMATE_HOME` é o único override global (útil para testes e CI).

### 4.5 Instalação de packs (`/pack`)

Novo builtin `automate/commands/pack.py` (subcomando próprio, intent no MCP):

```text
/pack list                     # instalados + origem + versão + api
/pack install <ref>            # wheel | .matepack | diretório | git+https://... 
                               #   [--no-deps] [--force] [--offline]
/pack remove <nome> [--purge]  # remove dist/store; --purge apaga state/packs/<nome>
/pack update <nome|--all>      # re-resolve a mesma origem
/pack doctor [--rebuild]       # API, plataforma, deps, config, duplicidade, store
```

Fluxo de `install`:

1. resolver artefato (`pip download`/`build` para dir/git; validação de hash se houver);
2. ler `pack.json`/entry point e validar `api`, `platform`, `command`;
3. instalar: wheel → `pip install` no **venv de runtime** do CLI; `.matepack` →
   extrair no store + (se houver `wheels/`) `pip install --no-index --find-links`;
4. gravar `state/packs/index.json`;
5. invalidar cache de descoberta (processo atual recarrega o registro).

Intents no MCP: `list`/`doctor` = `read`; `install`/`update` = `write`;
`remove --purge`/`install` de origem remota = `destructive` (exige
`mcp.allow_write` + `mcp.allow_destructive`).

### 4.6 Primeira execução (bootstrap)

`automate/bootstrap/` roda antes de importar TUI/registry:

```
ensure_runtime()
 1. checa sys.version >= 3.10  → erro claro com link de instalação
 2. garante state_dir/ + config inicial (cópia do example, se não existir)
 3. lock: state/runtime/.lock (O_EXCL, pid+timestamp, stale após 15 min)
 4. marker = {python, platform, sdk_version, sha256(requirements.txt), pip}
       marker ausente/diferente → instala
 5. cria venv em state/runtime/venv.tmp-<pid>, pip install -r requirements.txt
    → escreve marker → rename atômico para venv/
 6. re-exec: os.execv(venv_python, [python, "-m", "automate", *argv])
```

Detalhes que evitam dor de cabeça:

- **`--no-bootstrap`, `AUTOMATE_NO_BOOTSTRAP=1`** para CI e para quem já gerencia o
  ambiente (pipx).
- **Modo offline**: `AUTOMATE_WHEELHOUSE` ou `wheels/` ao lado do executável →
  `pip install --no-index --find-links`.
- **Nunca escrever no `app_dir`** (pode ser `Program Files`, OneDrive ou wheel em
  `site-packages`). Todo write vai para `state_dir`.
- Instalação de *pack* NÃO pode rodar dentro do render da TUI: progresso pelo sink de
  `mapper/progress.py` (já generalizável), TUI permanece responsiva.
- Falha de rede não pode inutilizar o app: mantém o runtime anterior e reporta; só
  troca depois do `pip install` bem-sucedido (rename atômico).
- **Só o núcleo é obrigatório** na primeira execução. Packs instalam as próprias deps;
  pack com `runtime = "venv"` (mapper) cria `state/packs/mapper/venv` no
  `/pack doctor`/primeiro uso, com `[project.optional-dependencies]` do próprio pacote.

Launcher:

- `auto-mate.cmd` + `automate.ps1` (raiz e `bin/`): localiza `py`/`python`,
  executa `python -m automate` e deixa o módulo decidir sobre o venv.
- console script `mate = automate.cli.run:main` no `pyproject.toml` (pip/pipx).
- `Auto-Mate.exe`: **stub** `--onefile` (~5 MB) que só executa o launcher — não
  congela TUI nem plugins (D3).

---

## 5. Fases

Cada fase termina com `pytest tests -q` verde e um critério de saída verificável.

### W0 — Preparação (sem mudança de comportamento)

- `pyproject.toml` na raiz, layout `src/`, versão única (`automate.__version__`),
  `requirements*.txt` mantidos por enquanto.
- `python -m build` gerando wheel do núcleo **com** `core/` dentro (inventário, não
  ainda renomeado).
- CI mínima: `pytest`, `py_compile`, build do wheel.
- **Saída:** wheel instala em venv limpo e `/help` funciona.

### W1 — SDK e caminhos

- Renomear `core/` → `src/automate/`; criar shim `core/` (D2).
- `automate/api/` com a superfície da §4.1.
- `automate/paths.py` substituindo `PROJECT_ROOT` de `loader`, `packs.config`,
  `mcp.runner`, `rag_core.sources`, `watcher_core.config`, `mapper_core.paths`.
- `core/mcp/runner.py` deixa de calcular `ROOT`/`.venv`/`automate.py` por
  `__file__`: usa `paths` + `sys.executable`/`AUTOMATE_PYTHON`.
- `entry_points` de CLI: `automate` = `automate.cli.run:main`.
- **Saída:** `python -m auto-mate --help` a partir de outra pasta, sem cwd no repo;
  config lida do `state_dir`.

### W2 — Descoberta por pacote + `/pack`

- `automate/plugins/` (§4.3) + `automate/commands/pack.py` (§4.5).
- `core/mcp/catalog.py` e `mapper_core/packs.py` migrados.
- Schema/validação `pack.json`; cache `index.json`.
- `/dev plugin` passa a gerar **pacote instalável** (pyproject + entry point +
  `pack.py` constante), não mais pasta em `commands/packs`.
- **Saída:** um pack de exemplo (docker) instalado como dist simulada é descoberto
  por entry point; `pip uninstall` remove o comando; `/pack doctor` acusa órfãos.

### W3 — Migrar os packs leves

Ordem por risco crescente: `llm` → `docker` → `web` → `dev` → `db` → `desktop`.

Para cada pack:
1. criar `packs/<nome>/` com pyproject + `automate_pack_<nome>`;
2. mover `pack.py`/`handlers/`; `SubCommand.target` reescrito;
3. absorver a lib de `commands/complements/` correspondente
   (`db_tools_plugin`, `task_plugin`, `work_analysis.py`);
4. estado → `pack_state_dir`; recursos → `resources/` + `pack_data`;
5. remover `PROJECT_ROOT`/`COMMANDS_ROOT` (ex.: `desktop/handlers/apps.py`);
6. deps → `[project.dependencies]` (`beautifulsoup4`, `selenium`, `requests`, ...).

**Saída por pack:** instalar só aquele wheel num venv limpo e usar todos os
subcomandos; `tests/test_packs_<nome>.py` verde; nenhuma referência a
`commands/complements` no pacote.

### W4 — Migrar `rag`, `watcher` e `mapper`

- `rag`: `rag_core/` → `automate_pack_rag/core/`; `workspace` → `pack_state_dir`;
  deps do backend continuam no venv do backend (fora do CLI).
- `watcher`: `watcher_core/` → `automate_pack_watcher/core/`; o executor importa
  `automate.mcp` (interno do SDK, não pack); `workspace` → state.
- `mapper` (o grande):
  - `mapper/` + `mapper_core/` → `automate_pack_mapper/`;
  - `fixture/exemplo-locadora` → `resources/fixture/` (versionado no wheel,
    acessado por `pack_data`);
  - `workspace/` → `state_dir/packs/mapper/<projeto>/`;
  - `install.ps1` → `/pack doctor mapper` + `runtime = "venv"`;
  - `hooks.py` deixa de importar `core.loader.PROJECT_ROOT` — usa `paths.app_dir()`;
  - `tools/python` e `vendor/` → `state_dir/packs/mapper/venv|vendor`;
  - `mapper_core/packs.py` usa a descoberta nova (mantendo `prompt` dinâmico).

**Saída:** `/mapper prepare` roda ponta a ponta com o pack instalado como dist, sem
repo; `tests/mapper` verde; nenhum caminho do repo na config gerada.

### W5 — Remover o legado

- Apagar `commands/` (`help.py` foi para o SDK; `packs/` virou `packs/`).
- Apagar `requirements*.txt` da raiz → `pyproject.toml` + extras:
  `automate[web]`, `automate[llm]`, `automate[mapper]`, `automate[dev]`.
- `automate.json` → `automate.example.json`; config real no `state_dir`.
- `runfile.py` permanece no cwd (task runner é do usuário) — documentar.
- `mcp_server.py` vira shim de `automate.mcp.server:main` (o `.opencode` aponta
  para ele).
- `auto-mate migrate` (one-shot): move `workspace/` legados, reescreve paths
  relativos no overlay local, faz backup `.bak`.

**Saída:** repo não contém mais nenhum plugin; `git grep commands.complements` = 0.

### W6 — Bootstrap e executável

- `automate/bootstrap/` (§4.6): lock, marker, venv atômico, re-exec, offline.
- `auto-mate.cmd|ps1`, console script, `Auto-Mate.exe` stub.
- `auto-mate doctor` (núcleo): python, venv, marker, config, packs, portas, escrita
  no `state_dir`.
- `/pack install` reportando progresso sem travar a TUI.
- **Saída:** máquina limpa + só Python 3.10 → duplo clique → TUI sobe com deps
  instaladas; segundo clique é instantâneo; apagar `state/runtime` refaz.

### W7 — Release

- Build matrix (`núcleo` + 9 packs) → GitHub Releases: wheels, `.matepack` (offline),
  `SHA256SUMS`, `.exe`.
- `auto-mate --version`, `pack` com versão no `/help`.
- Documentação do usuário: instalar, atualizar, remover pack, onde ficam os dados.
- **Saída:** instalação nova reproduzível em 3 canais; rollback documentado.

---

## 6. Mapa de mudanças por arquivo

| Hoje | Depois |
|---|---|
| `automate.py` | `src/automate/__main__.py` + `cli/run.py` |
| `tui_app.py`, `tui_log.py`, `tui_logo.py` | `src/automate/cli/{app,log,logo}.py` |
| `core/*` | `src/automate/*` (+ shim `core/`) |
| `core/loader.py` (listdir + sys.path) | `automate/plugins/loader.py` (entry points + store) |
| `core/packs/registry.py:discover` | `automate/plugins/discovery.py` + cache |
| `core/packs/config.py:PROJECT_ROOT` | `automate/paths.py` |
| `core/mcp/runner.py:ROOT` | `automate/paths.py` + `sys.executable` |
| `commands/help.py` | `automate/commands/help.py` |
| — (novo) | `automate/commands/pack.py` |
| `commands/packs/<p>/` | `packs/<p>/src/automate_pack_<p>/` |
| `commands/complements/<lib>/` | dentro do pack dono (`core/` interno) |
| `commands/complements/mapper/fixture/` | `packs/mapper/.../resources/fixture/` |
| `requirements-mapper.txt` etc. | `[project.optional-dependencies]` por pacote |
| `automate.json` | `automate.example.json` + `state_dir/automate.json` |
| `run.cmd`, `run.ps1`, `api.ps1` | `auto-mate.cmd`, `bin/automate.ps1` (aliases) |

---

## 7. Migração de dados do usuário

| Dado atual | Destino |
|---|---|
| `commands/complements/mapper/workspace/` (knowledge, runs, graph.sqlite) | `state/packs/mapper/projects/<slug>/` |
| `commands/complements/mapper/fixture/` | dentro do wheel (read-only) |
| `commands/complements/watcher/workspace/` | `state/packs/watcher/workspace/` |
| `commands/complements/rag/workspace/` | `state/packs/rag/workspace/` |
| `automate.local.json` (repo) | `state/automate.local.json` |
| `mapper.legacy.repo` / paths absolutos | overlay local (inalterado, mas validado) |

`auto-mate migrate` roda uma vez, faz `.bak` do que move e é idempotente. Se o
usuário recusar, tudo continua funcionando no modo legado com aviso (W5).

---

## 8. Testes e verificação

Novos testes:

| Arquivo | Cobre |
|---|---|
| `tests/test_plugins_discovery.py` | precedência, duplicidade com origem, cache/index, `--pack-dir`, store |
| `tests/test_plugins_contract.py` | `pack.py` importável sem deps pesadas; entry point carrega `PackManifest`; `api` fora da faixa falha |
| `tests/test_pack_command.py` | install/remove/list/doctor com `.matepack` e wheel local; intents do MCP |
| `tests/test_paths.py` | `AUTOMATE_HOME`, config precedence, state dir, nunca `__file__` do repo |
| `tests/test_bootstrap.py` | marker/hash, venv falso, lock concorrente, offline, re-exec (mock) |
| `tests/test_no_legacy_imports.py` | falha se `packs/**` importar `commands.complements` ou `core.` |
| `tests/test_distributions.py` | cada pacote em `packs/` builda e instala em venv temporário |

Verificação manual por fase:

```powershell
python -m build
python -m pytest tests -q
# isolamento: venv limpo, instalar só um pack
py -3.12 -m venv $env:TEMP\mate-test
$env:TEMP\mate-test\Scripts\pip install dist\automate-*.whl packs\docker\dist\*.whl
$env:AUTOMATE_HOME = "$env:TEMP\mate-home"
$env:TEMP\mate-test\Scripts\mate.exe /pack list
```

---

## 9. Riscos

| Risco | Mitigação |
|---|---|
| Custo de descoberta no boot (entry points + store) | cache `index.json` invalidado por mtime; `pack.py` só constantes |
| Quebra de `runfile.local.py`/scripts do usuário (`from core.run import ...`) | shim `core` por um ciclo + `auto-mate migrate` que reescreve imports |
| `mapper_core.packs.discover()` e `/mapper prompt` dependem do catálogo vivo | descoberta nova devolve o mesmo formato `(nome, PackManifest)` |
| Perda de `knowledge/` do mapper na migração | `migrate` com backup, dry-run e idempotência |
| Antivírus/long paths/OneDrive travando venv no Windows | venv e store sempre em `state_dir` (LOCALAPPDATA), rename atômico, lock |
| Dois processos instalando deps ao mesmo tempo | lock com pid + stale timeout; reexec só após sucesso |
| Venv quebrado deixa o app inutilizável | manter runtime anterior; `auto-mate doctor --repair` recria do zero |
| Plugins de terceiros são código arbitrário | `/pack install` é `destructive` por padrão no MCP; hash obrigatório para `.matepack`; assinatura do índice numa fase futura |
| Congelar (PyInstaller) plugins é inviável | núcleo nunca congela packs; exe é stub (D3) |
| `python -m build` dentro de `packs/<nome>` deixa `src/*.egg-info`, que a descoberta lê como dist instalada (entrypoint fantasma) | `check_duplicates` acusa com as duas origens; limpar o `*.egg-info` (é artefato, gitignored) |
| Versão de Python do pack ≠ versão do runtime | `requires-python` checado na instalação e no `doctor`, não só no boot |

---

## 10. Decisões (confirmadas em 30/11/2026)

| # | Decisão | Recomendação |
|---|---|---|
| D1 | Monorepo com dists independentes vs. repositórios separados por pack | **Monorepo** agora (workspace de build), split depois sem mudança de código |
| D2 | Renomear `core` → `automate` | **Sim**, com shim `core/` de um ciclo |
| D3 | Executável: stub launcher vs. freeze completo | **Stub** (`Auto-Mate.exe` ~5 MB) + runtime venv; freeze completo só se houver exigência de máquina sem Python |
| D4 | `/pack` como builtin | **Sim**; `/plugins` fica como alias se necessário |
| D5 | Config única no `state_dir` vs. config por pack | **Única** (`automate.json`), seções validadas pelo `doctor` |
| D6 | Publicar em PyPI já na entrega | **Não**; GitHub Releases primeiro, índice privado/assinado depois |
| D7 | `.matepack` (zip sem pip) é necessário na v1? | **Sim**, é o que viabiliza o modo frozen/offline sem dependência de pip |
| D8 | Cancelar `requirements-mapper.txt` da raiz | **Sim**, vira extra do próprio pacote mapper |

---

## 11. Ordem de execução sugerida

```
W0 ─ W1 ─ W2 ─┬─ W3 (llvm/docker/web/dev/db/desktop)
              ├─ W4 (rag/watcher/mapper)
              └─ W6 (bootstrap) ── W5 (limpeza) ── W7 (release)
```

W6 pode rodar em paralelo a W3/W4 (não toca nos packs). W5 é o portão: só apaga
`commands/` quando todos os 9 packs estiverem instaláveis e testados isoladamente.

**Definição de pronto:** um usuário sem o repositório instala o núcleo (um dos 3
canais), roda `/pack install` de um pack, usa todos os subcomandos, reinicia a máquina
e continua funcionando — sem nenhum caminho `commands/...` aparecer em config, log ou
traceback.
