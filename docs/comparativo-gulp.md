# Comparativo: task runner do Auto-Mate × gulp.js

> **Documento hist?rico (planejamento).** Pode citar comandos, flags e caminhos antigos; a refer?ncia atual s?o README, `docs/instalacao.md`, `docs/task-runner.md` e as skills.

> Análise do subsistema `automate.run` e do comando `/dev run` frente ao
> gulp.js. O foco é o task runner, não a CLI inteira: o Auto-Mate é um
> orquestrador de tarefas Python dentro de uma CLI/TUI com packs; o gulp é um
> build system de streams para o ecossistema Node/JavaScript.

## Resumo executivo

- O Auto-Mate tem um diferencial real: tarefas em Python integradas a packs,
  TUI, REST e MCP, com `cmd()` ligando Docker, banco, desktop e mapper.
- Como task runner, porém, ele ainda está no estágio de protótipo inspirado no
  gulp. Faltam peças de paridade importantes: assincronismo, globs completos,
  watch com fila, incremental, plugins e contrato de erro confiável.
- Há três defeitos críticos: falha de task é reportada como sucesso, o flag
  `--watch` não inicia watcher nenhum e `parallel` engole exceções.
- O caminho mais produtivo não é copiar o gulp inteiro. É corrigir a base,
  completar a semântica de execução e investir no diferencial de orquestração
  Python/CLI/MCP.

---

## 1. Metodologia

A análise usou o mapper no projeto `auto-mate`:

- `code:brief` em `src/automate/run` e em
  `packs/dev/src/automate_pack_dev/handlers/run.py`
- `code:skeleton` (320 arquivos, 2.292 símbolos, 46 tabelas) e
  `knowledge:verify` → `fresh`
- `code:outline` de `src/automate/run/pipeline.py`
- `code:symbol PipeStream`
- Leitura direta do código e execução de probes isolados para confirmar
  comportamentos de erro

O mapper é útil para orientação estrutural, mas não executa o código. Por isso,
os achados de falha silenciosa, `parallel` e glob foram confirmados com
execução controlada. A suíte de testes não foi executada neste checkout porque
não há `.venv`/`uv` e as dependências base não estão instaladas.

Os arquivos de `src/automate/run/` e de
`packs/dev/src/automate_pack_dev/handlers/run.py` são idênticos entre a
análise e a branch `dev`; as referências de linha abaixo valem para esta branch.

---

## 2. O que está sendo comparado

O runner do Auto-Mate oferece:

- `runfile.py` com decorators (`@task`)
- `src`/`dest`/`pipe`/`series`/`parallel`/`watch`/`cmd`
- execução via `/dev run`
- `runfile.local.py` como overlay local

O gulp oferece:

- `gulpfile.js` com tarefas exportadas ou `gulp.task`
- `gulp.src`/`gulp.dest`/`gulp.series`/`gulp.parallel`/`gulp.watch`
- plugins baseados em streams (Vinyl)
- CLI e ecossistema npm

A comparação justa é entre **o task runner do Auto-Mate** e **o gulp**, não
entre a CLI inteira e o gulp.

---

## 3. Quadro comparativo

| Dimensão | Auto-Mate | gulp.js | Vantagem |
|---|---|---|---|
| Linguagem/ecossistema | Python; usa libs Python e os packs da própria CLI | Node/JS; ecossistema frontend | Depende do caso |
| Modelo de tarefa | Função Python + `@task`; retorno de `Composite` é executado | Função/stream/promise/observable/callback | Empate |
| Pipeline de arquivos | `VinylFile` simplificado; lê arquivo inteiro em memória | `vinyl-fs` + streams com backpressure | **gulp** |
| Globs | `pathlib.Path.glob`, sem negação/braces e com `base` heurístico | `glob-stream`: negação, `base`, `cwd`, braces | **gulp** |
| Assincronismo | Não suporta `async`/`await` | Contrato nativo com promises/streams | **gulp** |
| Paralelismo | Threads; exceções não são capturadas | Composição assíncrona com propagação de erro | **gulp** |
| Watch | `watchdog` simples, bloqueante, sem fila/ignore | `chokidar`/`glob-watcher`, com fila e opções | **gulp** |
| Incremental | Inexistente | `gulp.lastRun` + plugins `since`/`newer` | **gulp** |
| Plugins/transformações | Só funções locais; sem protocolo/ecossistema | Milhares de plugins | **gulp** |
| Erros e exit code | Falha de task retorna sucesso; exit code enganoso | Falha explícita, `--continue` | **gulp** |
| CLI/args | Args do pack (`--task`, `--watch`) | Flags (`--gulpfile`, `--cwd`, `--tasks`, `--series`, `--parallel`) | **gulp** |
| Integração com o resto da stack | Packs, TUI, REST, MCP, `cmd()` | Apenas Node/CLI | **Auto-Mate** |
| Overlay local | `runfile.local.py` embutido | Não existe nativo; usuário importa manualmente | **Auto-Mate** |
| Distribuição de tarefas | Pode empacotar como pack | Plugins npm | Empate |
| Curva de aprendizado | Baixa para quem já usa Python | Média (Node, streams, plugins) | **Auto-Mate** |

---

## 4. Pontos fortes do Auto-Mate

1. **Zero Node/npm.** Tarefas de operação, dados, Docker, banco, arquivos e
   automação ficam na mesma linguagem do restante do projeto.
2. **Integração real com a CLI.** `cmd()` permite chamar `/docker`, `/db`,
   `/desktop`, `/mapper` e outros packs como parte de uma task. O gulp faria
   isso via `child_process`, sem conhecimento do domínio.
3. **TUI + REST + MCP.** As tarefas podem ser disparadas pela TUI, por HTTP e
   por agentes via MCP, com o mesmo executor. O gulp é CLI-only.
4. **Overlay local bem pensado.** `runfile.py` versionado + `runfile.local.py`
   não versionado resolve caminhos/containers da máquina sem poluir o
   repositório.
5. **Modelo mental simples.** `@task`, `series`, `parallel`, `src`, `dest` são
   fáceis de ler e ensinar; não há contrato de plugin para aprender.
6. **`Composite` automático.** Se a task retorna `series(...)`/`parallel(...)`,
   o runner executa. No gulp, esquecer de retornar o stream é um erro clássico.
7. **Código pequeno e auditável.** O núcleo do runner cabe em poucos arquivos,
   o que facilita evoluir e testar.

---

## 5. Pontos fortes do gulp.js

1. **Ecossistema maduro.** Sass, TypeScript, Babel, minificação, imagens e
   sourcemaps: quase tudo já existe como plugin.
2. **Streams com backpressure.** Não carrega arquivos gigantes inteiros na
   memória; o pipeline é incremental.
3. **Globs completos.** Negação (`!vendor/**`), `base`, `cwd`, braces e
   ordenação previsível.
4. **Assincronismo correto.** Tasks podem retornar promise, stream, observable,
   child process ou usar callback; `series`/`parallel` aninham e propagam erro.
5. **Watch maduro.** Fila, `delay`, `ignoreInitial`, eventos configuráveis,
   `unwatch` e integração com o ciclo de vida do processo.
6. **Incremental.** `gulp.lastRun` e plugins como `gulp-since`/`gulp-newer`
   evitam retrabalho.
7. **CLI completa.** `--tasks`, `--cwd`, `--gulpfile`, `--series`, `--parallel`,
   `--continue` e níveis de log.
8. **Documentação e comunidade.** Muito material, receitas e respostas para
   problemas comuns.

---

## 6. Fraquezas do Auto-Mate (achados no código)

### 6.1 Tabela de severidade

| ID | Severidade | Achado | Evidência |
|---|---|---|---|
| F1 | Crítica | Falha de task é reportada como sucesso | `handlers/run.py:107-117`; `task.py:32-37` |
| F2 | Crítica | `--watch` é um no-op | `handlers/run.py:112-114` |
| F3 | Crítica | `parallel` engole exceções | `series_parallel.py:24-39` |
| F4 | Alta | Dependências sem deduplicação e sem detecção de ciclo | `task.py:20-26` |
| F5 | Alta | Composições aninhadas não funcionam | `series_parallel.py:52-62` |
| F6 | Alta | `base` do `src` é imprevisível | `src.py:14-15`, `src.py:43-56` |
| F7 | Alta | Pipeline incompleto (`concat`, `dest`, encoding) | `pipeline.py:27-35`; `transforms.py:20-38` |
| F8 | Alta | Watch frágil e bloqueante | `watcher.py:28-68` |
| F9 | Alta | `cmd()` usa estado global e não propaga falha | `api.py:43-51`; `loader.py:15-24` |
| F10 | Alta | Sem suporte a `async`/`await` | `task.py:32-37` |
| F11 | Média | Template e documentação desatualizados | `handlers/run.py:8`; `runfile.py:78-81`; `README.md` |
| F12 | Média | Cobertura comportamental quase nula | `tests/test_runfile.py` |
| F13 | Média | Sem observabilidade/exit code confiável | `cli/run.py:26-29` |

### 6.2 Falha de task é reportada como sucesso — crítico

Em `packs/dev/src/automate_pack_dev/handlers/run.py:107-117`, o retorno de
`task_def.run(registry)` é descartado:

```python
task_def.run(registry)
result = {"task": task_name}
...
return True, result
```

Além disso, `TaskDefinition.run` (`src/automate/run/task.py:32-37`) ignora
`False` retornado pela função; só trata `Composite`:

```python
result = self.fn()

if result is not None and hasattr(result, "run"):
    return bool(result.run(registry))

return True
```

Consequência: `auto-mate /dev run --task build` retorna exit code **0** mesmo
com falha, porque `src/automate/cli/run.py:26-29` usa
`executor.last_result`. Isso quebra CI, watchers e chains com `cmd()`.

### 6.3 `--watch` é um no-op

`/dev run --watch` só muda o rótulo e adiciona `{"watch": True}` ao resultado
(`handlers/run.py:112-114`). O watcher nunca é iniciado. A documentação afirma
o contrário em `README.md` (seção Task Runner) e em `docs/plano-watcher.md`.

### 6.4 `parallel` engole exceções

`src/automate/run/series_parallel.py:24-39` dispara threads e faz
`all(results)`. Se uma task lança exceção, a thread morre, o resultado não entra
na lista e o `all` pode continuar verdadeiro:

```text
Exception in thread Thread-1 ...
RuntimeError: falhou
par -> (True, {'task': 'par'})
```

Também não há limite de concorrência, cancelamento ou `fail_fast`.

### 6.5 Dependências sem deduplicação e sem detecção de ciclo

`TaskDefinition.run` (`task.py:20-26`) executa cada dependência novamente
sempre que a task é chamada. Em diamante (`a -> b,c; b -> d; c -> d`), `d` roda
duas vezes; em ciclo, estoura `RecursionError`. Não há cache por execução.

### 6.6 Composições aninhadas não funcionam

`_resolve_ref` (`series_parallel.py:52-62`) resolve string, `TaskDefinition` e
função decorada, mas **não** `Composite`. Portanto:

```python
series(series(a, b), c)    # "Task nao encontrada"
parallel(series(a, b), c)  # idem
```

O gulp suporta aninhamento arbitrário.

### 6.7 `base` do `src` é imprevisível

`src.py:14-15` faz glob a partir do `cwd`; `_resolve_base` (`src.py:43-56`) usa
heurística: se todos os arquivos estão no mesmo diretório, usa esse diretório;
se há subdiretórios, volta para `cwd`.

Probe:

```text
src('src/**/*.txt') -> ['src\a.txt', 'src\sub\b.txt']  # dest gera dist/src/...
src('src/*.txt')    -> ['a.txt']                       # dest gera dist/...
```

O README usa `src("src/**/*").pipe(dest("dist"))`, que na prática gera
`dist/src/...`. O gulp usa `glob-parent` e mantém `base = src` de forma
consistente.

### 6.8 Pipeline incompleto

- `PipeStream.dest` (`pipeline.py:27-35`) retorna `list[VinylFile]`, não
  `PipeStream`; não dá para encadear depois do `dest`.
- `concat` (`transforms.py:20-30`) espera um gerador, mas `pipe` chama a
  transformação por `VinylFile`; está quebrado e nem é exportado em
  `__init__.py`.
- `replace` (`transforms.py:33-38`) assume UTF-8 e quebra com binários/BOM/
  outras codificações.
- `src` lê o arquivo inteiro (`read_bytes`), sem streaming/backpressure.
- `dest` não preserva modo/mtime nem trata symlinks.
- Não há `since`, `lastRun`, cache de entradas/saídas ou remoção de artefatos
  órfãos.

### 6.9 Watch frágil

`src/automate/run/watcher.py`:

- `_last_trigger` é global (não por arquivo) e é atualizado antes de checar
  diretório (`:28-38`).
- Tasks rodam **dentro da thread do evento** (`:41-48`); builds longos
  bloqueiam/atrasam eventos.
- Sem fila/coalescência; uma rajada de mudanças pode disparar várias execuções.
- Sem `ignore` para `dist`, `.git`, `.venv`, `node_modules`, `__pycache__`;
  escrever em `dist` pode entrar em loop se o padrão cobrir o cwd.
- Sem `initial=True`, `on_deleted`, reload do runfile, handle de retorno ou
  `stop()` programático.
- `watch()` bloqueia até `KeyboardInterrupt`; na TUI/REST a experiência é ruim.
- No Windows, padrões com `/` podem não casar com paths com `\` dependendo do
  `watchdog`.

### 6.10 `cmd()` e estado global

`api.py:43-51` executa o comando no **mesmo executor**, lê
`executor.last_result` e devolve `{"success": ..., **data}`. Problemas:

- Se `data` tiver chave `success`, ela sobrescreve o valor real.
- Falha de `cmd()` não interrompe a task; o usuário precisa checar manualmente.
- Um `cmd("/dev run ...")` aninhado chama `load_runfile` → `clear_registry()`
  (`loader.py:15-24`), limpando o registry da task em execução.
- O registry é global e mutável; execuções concorrentes via REST/TUI
  compartilham o mesmo estado.
- Não há timeout/cancelamento.

### 6.11 Sem assincronismo

`TaskDefinition.run` chama `self.fn()` e só verifica `.run`. Se a função for
`async def`, retorna uma coroutine não aguardada e a task “passa” sem executar.
Para automação moderna (HTTP, Docker, filas), isso é uma limitação grande.

### 6.12 Scaffold e documentação desatualizados

- `INIT_TEMPLATE` em `handlers/run.py:8` importa `from core.run`, que não existe
  no pacote atual; o `runfile.py` gerado quebra.
- O `runfile.py` do próprio repositório (`runfile.py:78-81`) chama
  `maintenance()` e descarta o `Composite`; `default` não executa nada.
- README e docs ainda dizem `core.run` em alguns trechos.
- `--watch` documentado, mas não implementado.

### 6.13 Cobertura de testes comportamental é quase nula

`tests/test_runfile.py` só cobre carregamento e override local. Não há testes
para falha, `series`, `parallel`, deps, ciclo, globs, watch, `cmd()` ou exit
code. Isso explica os defeitos acima passarem.

---

## 7. Evidências empíricas

Foram executados probes isolados com um `runfile.py` temporário, sem alterar o
repositório:

```python
from automate.run import task, parallel

@task
def fails():
    return False

@task
def boom():
    raise RuntimeError("falhou")

@task
def default():
    fails()

@task
def par():
    return parallel(boom, fails)
```

Chamadas a `_run_task`:

```text
fails   -> (True, {'task': 'fails'})
default -> (True, {'task': 'default'})
par     -> (True, {'task': 'par'})   # com RuntimeError na thread
```

Glob:

```text
src('src/**/*.txt') -> ['src\a.txt', 'src\sub\b.txt']
src('src/*.txt')    -> ['a.txt']
```

Os resultados confirmam que a falha não chega ao exit code e que o `base` do
`src` muda conforme a profundidade dos arquivos.

---

## 8. Melhorias potenciais

### P0 — corrigir o que está quebrado

1. **Propagar falha de verdade**
   - Fazer `TaskDefinition.run` tratar `False` como falha.
   - Em `/dev run`, usar o retorno:
     `ok = task_def.run(registry); return ok, {...}`.
   - Definir contrato: `False`/exceção = falha; `None`/valor = sucesso;
     `Composite` = executa e propaga.
2. **Implementar `--watch` ou removê-lo**
   - Ligar `--watch` ao watcher e atualizar a política MCP para negar
     `run --watch` (hoje `src/automate/mcp/policy.py` só bloqueia
     `run watch`).
3. **Capturar exceções no `parallel`**
   - Usar `concurrent.futures.ThreadPoolExecutor`/`as_completed`, propagar a
     primeira exceção e respeitar `fail_fast`.
4. **Corrigir template e `default`**
   - Trocar `from core.run` por `from automate.run`.
   - Retornar `maintenance()` em `default`.
5. **Adicionar testes de regressão**
   - `test_task_false_is_failure`, `test_series_stops`,
     `test_parallel_exception_fails`, `test_nested_composites`,
     `test_dep_cycle`, `test_src_base`, `test_cmd_failure`,
     `test_dev_run_watch`.

### P1 — completar a semântica de execução

1. **Suporte a `async`/`await`**
   - Detectar `inspect.isawaitable` e executar em um runner async compatível
     com a TUI (que já tem loop).
   - `parallel` assíncrono com `asyncio.gather`; para CPU,
     `ProcessPoolExecutor`.
2. **Grafo de execução**
   - `RunContext` com `completed`, `stack`, detecção de ciclo, deduplicação de
     deps, ordem topológica e `--dry-run`.
3. **Composições aninhadas**
   - `_resolve_ref` deve aceitar `Composite`, não só tasks.
4. **Contrato de pipeline**
   - Transform pode retornar `VinylFile | None | Iterable[VinylFile]`.
   - `PipeStream.dest` retornar `PipeStream` (ou criar `write()` terminal
     consistente).
   - Corrigir/remover `concat`; adicionar `concat_stream`.
   - `replace(search, replace, encoding=...)` e variante bytes; BOM.
5. **Globs previsíveis**
   - Assinatura `src(patterns, base=None, ignore=(), cwd=None)`.
   - Negação (`!`), braces, deduplicação e `base` explícito (glob-parent).
   - Considere `wcmatch`/`pathspec` em vez de reimplementar.
6. **Args de task**
   - `@task(options={...})` + `/dev run --task deploy --env prod`, tipado,
     reutilizando `automate.packs.args`.
   - `--json`, `--tasks`, `--continue`, `--cwd`, `--runfile`.
7. **`cmd()` seguro**
   - `check=True` por padrão para falhar a task; `allow_failure=True` quando
     necessário.
   - Não sobrescrever `success` com dados do comando.
   - Evitar reentrância do registry global.

### P2 — watch e incremental

1. **Watch com fila e worker**
   - `queue.Queue` + thread dedicada; debounce por caminho; coalescência.
   - Ignore padrão: `.git`, `dist`, `build`, `.venv`, `node_modules`,
     `__pycache__`, `runs`.
   - `initial=True`, `on_deleted`, `stop()`, `status`.
2. **Reutilizar a infraestrutura do `/watcher`**
   - O pack `watcher` já tem daemon, PID, stop, logs e dedupe. Extrair um motor
     comum em vez de manter dois watches.
3. **Incremental**
   - `@task(inputs=[...], outputs=[...])`.
   - Manifesto em `.automate/run-cache.json` com `mtime`/hash (o mapper já
     tem `refresh.mode=stat|hash`, reaproveite a ideia).
   - `--since`, `--remove-orphans`.
4. **Cache e fingerprint**
   - Pular task se entradas não mudaram; registrar duração e resultado.
   - Incluir env/config no hash quando relevante.

### P3 — UX, observabilidade e ecossistema

1. **Eventos estruturados**
   - `task_started`/`task_finished` (duração, status, erro) para TUI, REST, MCP
     e logs em `state/workspace/dev/runs/`.
   - Prefixar output por task e evitar mistura de stdout.
2. **Progresso na TUI**
   - Barra/spinner para tasks longas; `Ctrl+C` para cancelar; `/dev run stop`
     para watch destacado.
3. **Política de execução**
   - `@task(retries=..., timeout=..., cwd=..., env=...)`.
   - `cmd(..., check=True)` para falhar por padrão.
4. **Isolamento**
   - Opção `--subprocess` para rodar tasks em processo separado (evita
     `sys.exit`, mutação global e reentrância do registry).
   - `RunContext` por execução, sem registry global para REST concorrente.
5. **Segurança/MCP**
   - `run list --json` como `read`; `run` como `write`; `run --watch` como
     bloqueio fixo.
   - Allowlist de tasks e aprovação por task; tasks executam código arbitrário,
     então não basta classificar o comando.
6. **Ecossistema**
   - Protocolo de transform/plugin via entry points
     (`automate.run.transforms`).
   - Tasks distribuíveis em packs.
   - Documentação comparativa e exemplos reais (build, Docker, banco, dados).

### P4 — arquitetura de longo prazo

- Descobrir `runfile.py` subindo diretórios (como `gulpfile`), com
  `--runfile`.
- Monorepo: `--filter`, múltiplos runfiles, tarefas por pacote.
- Cache compartilhado e remoto (estilo Turborepo/Nx), se o uso crescer.
- Integração com o mapper: tasks que geram/consomem mapas, com freshness e
  `code:skeleton` automático.

---

## 9. Veredito

O Auto-Mate tem um diferencial que o gulp não tem: **orquestração de tarefas
Python integrada a packs, TUI, REST e MCP**, com `cmd()` ligando Docker, banco,
desktop e mapper. Para automação de infraestrutura e operações, ele é mais
natural que o gulp.

Mas, como task runner, ele ainda está no estágio “protótipo inspirado no gulp”,
não “alternativa ao gulp”. Os problemas mais graves não são falta de plugins:
são **semântica de falha, `parallel`, `--watch`, deps, assincronismo e globs**.
O gulp vence claramente em pipeline de arquivos, globs, watch, async,
incremental e ecossistema.

O caminho mais produtivo é:

1. **Corrigir a base (P0)** para o runner ser confiável em CI.
2. **Adicionar async, grafo de execução e contrato de pipeline (P1)**.
3. **Reutilizar `/watcher` e a ideia de freshness do mapper** para
   watch/incremental (P2).
4. **Explorar o diferencial** — packs, MCP, TUI e automação Python — em vez de
   competir em plugins de frontend (P3/P4).

---

## 10. Status da implementação (pós-comparativo)

As melhorias P0–P3 foram implementadas na branch `dev`:

- **P0:** falha de task/dependência propagada; `parallel` propaga exceções;
  `--watch` real; template e `default` corrigidos; testes de regressão.
- **P1:** suporte a `async`; grafo com deduplicação/ciclo/`--dry-run`;
  composições aninhadas; pipeline com `PipeStream`/`StreamTransform`,
  `dest` encadeável, `concat`, encoding/BOM, globs com negação/braces/base
  estável, cache incremental, opções tipadas de task, `cmd()` com
  `check`/`cwd`/`env`/`timeout` e estado ativo para nested runs.
- **P2:** watch com fila/worker/debounce/ignore/initial/stop; cache
  `inputs`/`outputs` (`mtime`/tamanho e SHA-256 opcional); logs JSONL;
  `--subprocess` para isolamento.
- **P3:** eventos estruturados, progresso na TUI, cancelamento com `Ctrl+X`,
  entry points de transforms (`automate.run.transforms`) e de tasks
  (`automate.run.tasks`), política MCP para `--watch`, documentação.

Também foram entregues: descoberta de `runfile.py` subindo diretórios,
`--runfile`/`--cwd`, monorepo com `--workspaces`/`--filter`, cache compartilhado
em disco com `--cache-dir`, allowlist/denylist de tasks e helpers de integração
com o mapper (`mapper_run`, `mapper_skeleton`, `mapper_verify`, `mapper_brief`).

Continua como roadmap apenas o cache remoto via rede (HTTP/S3). O runner não
substitui um build system de frontend: para Sass/TS/bundling, use as ferramentas
específicas via `cmd()`.

---

## Apêndice A — Mapa dos arquivos

| Arquivo | Responsabilidade |
|---|---|
| `src/automate/run/api.py` | API pública do runfile: `task`, `src`, `dest`, `series`, `parallel`, `watch`, `cmd` |
| `src/automate/run/task.py` | `TaskDefinition`: deps, execução da função e de `Composite` |
| `src/automate/run/task_registry.py` | Registry global de tasks |
| `src/automate/run/series_parallel.py` | `Composite`, `series`, `parallel`, resolução de referências |
| `src/automate/run/src.py` | Glob → `PipeStream` de `VinylFile` |
| `src/automate/run/dest.py` | Escrita de `VinylFile` no disco |
| `src/automate/run/pipeline.py` | `PipeStream`: `pipe`, `through`, `dest` |
| `src/automate/run/transforms.py` | `rename`, `replace`, `filter`, `through`, `concat` |
| `src/automate/run/vinyl.py` | `VinylFile` simplificado |
| `src/automate/run/watcher.py` | Watch com `watchdog` |
| `src/automate/run/loader.py` | Carregamento dinâmico do `runfile.py` |
| `packs/dev/src/automate_pack_dev/handlers/run.py` | Handlers de `/dev run` (`run`, `list`, `init`) |
| `packs/dev/src/automate_pack_dev/pack.py` | Manifesto do pack `/dev` |

## Apêndice B — Comparação de contratos de erro

| Situação | Auto-Mate hoje | gulp |
|---|---|---|
| Função retorna `False` | task passa | não é o contrato; erro é exceção/rejeição |
| Função lança exceção em `series` | falha a série | falha a série |
| Função lança exceção em `parallel` | exceção na thread; `all` pode passar | falha o `parallel` |
| `cmd()` falha | retorna `{"success": False}` e a task continua | processo filho retorna código; plugin decide |
| Exit code da CLI | sempre 0 para falha de task | 1 em falha, salvo `--continue` |
