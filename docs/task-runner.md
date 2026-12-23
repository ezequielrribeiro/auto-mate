# Task Runner (`automate.run` / `/dev run`)

O task runner do Auto-Mate executa tarefas Python de um `runfile.py` com o mesmo
executor da TUI, da API REST e do MCP. Ele é inspirado no gulp.js, mas prioriza
orquestração de comandos/packs Python em vez de plugins de build de frontend.

## Descoberta do runfile

- O loader procura `runfile.py` no diretório atual e nos diretórios pais.
- `--runfile <arquivo>` (ou um diretório) sobrescreve a descoberta.
- `runfile.local.py` é carregado depois do principal, quando existe, e pode
  sobrescrever tasks de mesmo nome.
- `--cwd <dir>` muda o diretório de trabalho antes de carregar o runfile e
  restaurar ao final.

## Contrato de uma task

```python
from automate.run import task, src, dest, series, parallel, cmd, TaskOption

@task(
    deps=["clean"],
    options={"env": "dev", "count": 0},
    inputs=["src/**/*.txt"],
    outputs=["dist/**"],
    retries=1,
    timeout=30,
    cwd=".",
    env={"MODE": "build"},
)
def build(env, count):
    return src("src/**/*.txt").pipe(dest("dist"))
```

- Retornar `False` significa falha; retornar `None`/outro valor significa sucesso.
- Lançar exceção significa falha; o erro é reportado e propagado.
- Retornar `Composite` (`series`/`parallel`) executa a composição.
- Retornar `PipeStream` consome o pipeline (sem isso o `dest` nunca executaria).
- Retornar um `dict` com `success=False` (ex.: `cmd(..., check=False)`) falha.
- Funções `async` são aguardadas automaticamente, inclusive dentro de `parallel`.
- Dependências são deduplicadas por execução e ciclos geram `TaskCycleError`.

### Opções de task

```python
@task(options={
    "env": "dev",                       # string
    "force": False,                     # bool
    "count": 0,                         # int
    "ratio": 1.0,                       # float
    "names": ["a"],                     # list
    "destino": TaskOption("destino", required=True, choices=("a", "b")),
})
def deploy(env, force, count, ratio, names, destino):
    ...
```

Uso:

```text
/dev run --task deploy --env prod --option force=true --count 3 --destino a
```

Flags globais vencem opções de mesmo nome (`--force`, `--json`, `--task`, etc.);
nesses casos use `--option chave=valor`.

### Async

```python
@task
async def fetch():
    await ...
```

`parallel` aceita tasks síncronas e assíncronas; cada tarefa assíncrona roda em
seu próprio event loop. Para CPU-bound, prefira subprocessos.

## Composição

```python
@task
def flow():
    return series(
        "clean",
        parallel("lint", "test"),
        series("build", "publish"),
    )
```

- `series` para na primeira falha, salvo `--continue`/`continue_on_error`.
- `parallel` usa `ThreadPoolExecutor`, propaga a primeira exceção e respeita
  `fail_fast`.
- Composições podem ser aninhadas em qualquer profundidade.

## Pipeline de arquivos

```python
@task
def build():
    return (
        src("src/**/*.txt", ignore=["src/vendor/**"])
        .pipe(replace("TODO", "OK"), dest("dist"))
    )
```

- `src(patterns, base=None, cwd=None, ignore=None, include_hidden=False,
  encoding="utf-8", remove_bom=False, read=True)`.
- Negação (`!src/vendor/**`), braces (`src/{a,b}.txt`; com vários prefixos o
  `base` é o ancestral comum), deduplicação e `base` estável via glob-parent.
- `PipeStream.pipe` aceita funções, iteráveis de `VinylFile` e nomes de
  transforms registrados.
- `dest(...)` é um transform; `PipeStream.dest(...)` retorna outro
  `PipeStream` (lazy). Use `collect()`/`write()` para materializar.
- `concat("all.txt")` é um `StreamTransform`; combine com `.pipe(concat(...))`.
- `replace` aceita `str` ou `bytes`, com `encoding`/`errors`.
- `dest` preserva modo/mtime por padrão (`preserve_mode`/`preserve_mtime`) e
  pode resolver symlinks (`resolve_symlinks`).

## Cache incremental

```python
@task(inputs=["src/**/*.ts"], outputs=["dist/**"])
def build():
    ...
```

- O cache fica em `.automate/run-cache.json` (não versionado).
- A fingerprint padrão usa `size` + `mtime_ns`.
- `TaskCache(use_hash=True)` inclui SHA-256.
- O cache é ignorado se a task falhou, se **algum** output falta ou se as opções
  da task (`ctx.options`) mudaram; falhar remove a entrada anterior.
- `--no-cache` desativa; `--force` invalida a entrada da task.

## Watch

```python
@task
def dev():
    watch("src/**/*", "build", debounce=200, ignore=["dist/**"])
```

- Fila + worker, debounce e coalescência; tasks não rodam na thread do evento.
- `initial=True` executa uma vez antes de observar.
- Ignore padrão: `.git`, `.venv`, `node_modules`, `__pycache__`, `dist`,
  `build`, `runs`, `*.pyc`, `.automate`.
- `background=True` retorna um `WatchHandle` (`start/stop/status/join`).
- Via CLI: `--watch` bloqueia; `--watch --watch-background` (ou só
  `--watch-background`) inicia um processo separado, imprime PID e caminho do
  log (`workspace/dev/watch/*.log`) e retorna; o watch continua após o CLI sair.
- `--watch-pattern` sobrescreve os padrões; sem ele, usa `inputs` da task ou
  `**/*`.

O MCP classifica `run watch` e `run --watch` (inclusive `--watch=true`,
`--watch-background=1`, `--no-watch=true`) como bloqueio fixo (nunca executa).

## `cmd()`

```python
@task
def up():
    return cmd("/docker env start --env dev")
```

- `check=True` (padrão): falha levanta `CommandError`.
- `check=False`: devolve `{"success": False, "error": ..., "output": ...}`.
- Aceita `cwd`, `env` e `timeout`; o executor aplica no comando da CLI.
- `success` do retorno real nunca é sobrescrito por dados do comando.
- Execuções concorrentes são serializadas no `last_result` do executor.

## Eventos e logs

Cada execução emite `started`, `success`, `failed`, `skipped` e `retry` com
duração. `--json` devolve `task`, `success`, `events` e `duration_ms`. Os eventos
também são gravados em `state/workspace/dev/runs/<data>-<pid>.jsonl`.
A TUI recebe os eventos pelo sink de progresso e permite cancelar a execução com
`Ctrl+X` (checado entre tasks).

## Extensões

### Transforms

```python
from automate.run import register_transform

@register_transform("upper")
def upper(vinyl):
    return vinyl.with_contents(vinyl.text.upper())
```

Entry point: `automate.run.transforms` (nome -> função).

### Tasks em packs

Packs podem publicar tasks no entry point `automate.run.tasks`. O objeto pode
ser uma função `register(registry)`, um objeto com `register`, um dicionário
`name -> TaskDefinition` ou um módulo com `TASKS`.

### Mapper

```python
from automate.run import mapper_skeleton, mapper_verify, mapper_brief

@task
def refresh_map():
    mapper_skeleton(project="auto-mate")
    return mapper_verify(project="auto-mate")
```

`mapper_run(task, project=..., **params)` monta e executa
`/mapper run <task>` pelo `cmd()`, respeitando a política e o check de falha.

## CLI e MCP

```text
/dev run [--task <nome>] [--watch] [--watch-background]
         [--watch-pattern <glob>]... [--dry-run] [--continue] [--json]
         [--cwd <dir>] [--runfile <arquivo>] [--no-cache] [--force]
         [--subprocess] [--option chave=valor]...
/dev run list [--json]
/dev run init
```

`--subprocess` executa a task em um processo separado (isola `sys.exit`, estado
global e cwd), útil para tasks que instalam dependências ou manipulam o processo.

### Monorepo

```text
/dev run --task build --workspaces "packages/*" --filter "app-*"
```

- `--workspaces <glob>` encontra diretórios com `runfile.py` e executa a task em
  cada um, em um subprocesso isolado.
- `--filter <glob>` restringe por nome do diretório ou caminho relativo.
- `list --filter <glob>` filtra tasks por nome.
- `--cache-dir <dir>` usa um `run-cache.json` compartilhado (por exemplo, em CI).

## Allowlist de tasks

Em `automate.json` (ou no overlay local):

```json
{
  "dev": {
    "tasks": {
      "allow": ["build", "test_*"],
      "deny": ["deploy", "release_*"]
    }
  }
}
```

`deny` vence; quando `allow` existe, tasks fora da lista são bloqueadas com
`kind=task_denied`. Isso complementa a política do MCP: o agente não escolhe
uma task arbitrária do runfile.

## Limitações conhecidas

- `parallel` usa threads; CPU-bound continua limitado pelo GIL.
- `cwd`/`env` por task são globais no processo e serializam a execução.
- Timeout de função síncrona não mata a thread; ela pode continuar até terminar,
  mantendo o lock de `cwd`/`env` e sem retentar enquanto o worker vive.
- Cache remoto (HTTP/S3) ainda é roadmap; `--cache-dir` cobre cache compartilhado
  em disco.
- `--dry-run` percorre deps declaradas e composições estáticas; `return
  series(...)`/`parallel(...)` avaliados em runtime só são conhecidos executando.
- O runner não substitui um build system de frontend; para Sass/TS/bundling,
  use as ferramentas específicas a partir de `cmd()`.
