# Plano — Uniformização do formato dos parâmetros

> **Documento hist?rico (planejamento).** Pode citar comandos, flags e caminhos antigos; a refer?ncia atual s?o README, `docs/instalacao.md`, `docs/task-runner.md` e as skills.

**Status:** concluído (29/11/2026); ondas P0–P5 aplicadas na branch `feat/harness-split`
**Objetivo:** um único contrato de argumentos para todos os comandos do CLI —
packs de domínio (`/docker`, `/db`, …), os 8 comandos do harness e o scaffold
gerado por `/dev plugin` — com schema declarativo, validação central e help
derivado do schema.
**Fora do escopo:** reescrever lógica de negócio, colapsar os 8 comandos do
harness (decisão D1 do `plano-packs.md`), mexer em `vendor/`, distribuir via pip.

**Decisões fechadas com o dono:**

- **D1 — Sem posicionais.** Todo parâmetro é nomeado (`--opção valor`). A única
  exceção é o **verbo/ação** do subcomando (`env start`, `task report`,
  `capture stop`) e a **tarefa** do `harness run`, que são seletores de ação, não
  parâmetros.
- **D2 — Sem janela de compatibilidade.** A sintaxe atual é substituída; sem
  aliases, sem `--param`, sem parser local por pack.
- **D3 — Harness alinhado.** `--param k=v` é removido; os parâmetros de tarefa
  passam a usar `--chave valor` / `--chave=valor`, com as mesmas regras de nome,
  tipo e erro dos packs.

---

## 1. Estado atual

### 1.1 Duas famílias, três parsers

| Família | Registro | Entrada | Parser |
|---|---|---|---|
| Packs de domínio | `PackManifest` + `PackCommand` (`core/packs/dispatch.py`) | `/<pack> <sub> <args...>` | `Command.parse_args` (`core/command.py:25`) |
| Packs do harness | constantes + `Command.help_text` (`commands/harness*.py`) | `/<cmd> run <task> --param k=v` | `_parse_run_args` (`harness_core/cli.py:72`) |

Além do parser base, existem duas cópias locais:

| Cópia | Local | Diferença |
|---|---|---|
| `_parse_args` | `commands/packs/desktop/handlers/apps.py:316` | primeiro posicional vira `app` |
| `_parse_run_args` | `commands/harness.py:612` **e** `harness_core/cli.py:72` | código duplicado, já sujeito a divergir |

### 1.2 Formato por subcomando

| Comando | Sintaxe hoje | Parser |
|---|---|---|
| `/docker env` | `list [--running]` · `start <env...>` · `stop <env...>` · `init [--force]` | manual (`env.py:27-48`) |
| `/docker exec` | `--container <c> --command "<cmd>"` | base |
| `/docker shell` | `<container>` | manual (`shell.py:12`) |
| `/docker logs` | `<container> [--lines N]` | manual + base (`logs.py:15-17`) |
| `/db tools` | `--optimize <dump>` · `--install <dump> …` | base (`tools.py:21-25`) |
| `/web convert` | `--site <url> [--format md]` | base |
| `/web capture` | `start\|capture\|stop [--format md]` | manual + base (`capture.py:11-18`) |
| `/dev run` | `<task>` · `watch <task>` · `list` · `init` | manual (`run.py:62-73`) |
| `/dev git` | `--root-dir <d> --command "<git …>"` | base |
| `/dev plugin` | `--name <nome>` | base |
| `/desktop apps` | `<app> [--desktop N] [--params "…"]` · `--workspace <n>` | local (`apps.py:20`) |
| `/desktop task` | `start\|resume\|report\|list <codigo>` | manual (`task.py:9-12`) |
| `/desktop metrics` | `[--file <caminho>]` | base |
| `/llm send` | `--prompt "<texto>" [flags]` | base |
| `/harness*` | `run <task> [--param k=v] [--key valor]` | `_parse_run_args` |

### 1.3 Defeitos observáveis

| # | Defeito | Evidência |
|---|---|---|
| 1 | Ação ora posicional, ora flag | `/docker env start` vs `/db tools --optimize` |
| 2 | Kebab e snake misturados | `--root-dir` (`git.py:14`) vs `new_chat` (harness) |
| 3 | `--param k=v` não normaliza `-`→`_`; `--key valor` normaliza | `cli.py:89` vs `cli.py:92` |
| 4 | `--params` (valor) e `--param` (par) com semânticas opostas | `apps.py:31`, `cli.py:86` |
| 5 | `--opção=valor` não existe nos packs | `/docker logs c --lines=50` → `{"lines=50": True}` → default 100 (`logs.py:17,46`) |
| 6 | Valor iniciado por `--` vira flag | `/llm send --prompt "--resuma"` grava `prompt=True` (`send.py:14,29`) |
| 7 | `--help` como valor é interceptado antes do handler | `dispatch.py:77` |
| 8 | Parâmetro desconhecido é ignorado (typo silencioso) | todos os packs; só `engine.py:188-215` valida |
| 9 | Obrigatórios validados à mão, com textos divergentes | `"informe o container"` vs `"informe o nome do container"` vs `"app não informado"` |
| 10 | Tipos convertidos por handler, com fallback silencioso | `logs.py:46`, `send.py:94`, `apps.py:55` |
| 11 | `usage` é texto livre que não valida nem é validado | `manifest.py:23`, `help_text` nos `harness*.py` |
| 12 | `_parse_run_args`/`_extract_config` duplicados | `commands/harness.py:40,612` e `harness_core/cli.py:12,72` |

---

## 2. Convenção-alvo

### 2.1 Gramática

```
/<pack> <sub> [<ação>] [--opção valor | --opção=valor | --sem-opção]...
```

1. `<sub>` é resolvido pelo dispatcher e é **obrigatório**.
2. `<ação>` só existe em subcomandos com 2+ ações; conjunto fechado declarado no
   schema. Nunca é parâmetro. Sem ação informada, usa a ação `default`.
3. **Nenhum argumento posicional livre.** Alvos são opções
   (`--container`, `--env`, `--task`).
4. `--nome` na CLI ⇒ `nome` (snake) no dict. Um único normalizador.
5. `--opção=valor` e `--opção valor` são equivalentes.
6. Booleano: `--flag` (true), `--no-flag` (false), `--flag=false` (false).
   Ausente = default (`False`, ou `None` quando "não enviar" é diferente de false).
7. Valor que começa com `--` exige a forma `=`: `--prompt="--resuma"`.
   Na forma separada, `--prompt --resuma` é erro `missing_value`.
8. `list` é repetível (`--env a --env b`) e aceita vírgula (`--env a,b`).
9. Não há `--` terminador (não há posicionais); token `--` = opção desconhecida.
10. `--help`/`-h` é resolvido no dispatcher, no nível do subcomando e da ação,
    e nunca chega ao handler.

### 2.2 Tipos

| Tipo | Regra | Erro |
|---|---|---|
| `str` | texto | — |
| `int` | `int(valor)` | `invalid_value` |
| `float` | `float(valor)` | `invalid_value` |
| `bool` | presença ou `true`/`false`/`1`/`0`/`yes`/`no`/`on`/`off` | `invalid_value` |
| `path` | `str`, expande `~`, não exige existência | — |
| `url` | `str`, não valida rede | — |
| `list` | acumula valores / split por vírgula | — |

`choices` restringe enum. Sem coerção no handler: o handler recebe o valor já
convertido.

### 2.3 Contrato de erro

```json
{
  "error": "opção desconhecida: --contaner",
  "kind": "unknown_option",
  "unknown": ["contaner"],
  "usage": "/docker exec --container <nome> --command <cmd>"
}
```

`kind` ∈ `missing_required`, `missing_value`, `invalid_value`,
`unknown_option`, `invalid_action`, `unexpected_argument`. Sempre imprime o usage
do subcomando/ação em `[red]` e devolve o dict acima com `False`. Nenhum handler
valida isso.

---

## 3. Contratos de código

### 3.1 `core/packs/args.py` (novo)

```python
@dataclass(frozen=True)
class Option:
    name: str                              # kebab na CLI -> snake no dict
    type: str = "str"                      # str|int|float|bool|path|url|list
    required: bool = False
    default: Any = _MISSING
    choices: tuple[str, ...] = ()
    repeatable: bool = False
    metavar: str = "valor"
    help: str = ""

@dataclass(frozen=True)
class Action:
    name: str
    description: str = ""
    options: tuple[Option, ...] = ()        # opções exclusivas da ação

class Args(Mapping):
    action: str | None
    raw: list[str]
    # mapping: nome snake -> valor convertido

class ArgError(Exception):
    kind: str
    message: str
    data: dict
```

Funções: `parse(spec, argv) -> Args`, `render_usage(pack, sub, spec) -> str`,
`coerce(option, raw)`, `normalize(name)`.

### 3.2 `SubCommand` (evolução de `core/packs/manifest.py`)

```python
SubCommand(
    description="Faz scraping de uma URL e grava em Markdown",
    target="commands.packs.web.handlers.convert:run",
    actions=(),                            # vazio = sem ação
    options=(
        Option("site", type="url", required=True, metavar="url"),
        Option("format", default="md", choices=("md",)),
    ),
    usage=None,                            # override documental opcional
)
```

`__post_init__` valida: nomes únicos, sem underscore na CLI, `choices`
coerente com `default`, `required` sem `default`, `applies_to` dentro de
`actions`. **`usage` deixa de ser fonte de verdade** — é gerado; o override
existe só para texto extra.

### 3.3 Dispatcher (`core/packs/dispatch.py`)

```python
spec = self.manifest.SUBS[sub]
try:
    parsed = parse_usage(spec, rest)       # ArgError se inválido
except ArgError as exc:
    print(exc.render())
    return False, exc.data
return spec.load()(self, parsed)
```

**Migração incremental durante as ondas:** na P0 o dispatcher ainda aceitava
subcomandos só com `usage` e entregava `list[str]`. Esse fallback foi removido na
P5; hoje todo `SubCommand` exige `options` ou `actions`.

### 3.4 Contrato do handler

`run(pack, parsed)` — o segundo argumento passa de `list[str]` para `Args`.
`parsed.raw` continua disponível para casos que repassam a linha
(`desktop/task`, `dev/run`). Acessos: `parsed["lines"]`, `parsed.get("format", "md")`,
`parsed.action`.

---

## 4. Mapa de migração

### 4.1 `/docker`

| Antes | Depois |
|---|---|
| `env list [--running]` | inalterado |
| `env start <env...>` | `env start --env <nome> [--env <nome>…]` |
| `env stop <env...>` | `env stop --env <nome> [--env <nome>…]` |
| `env init [--force]` | inalterado |
| `exec --container c --command "x"` | inalterado |
| `shell php-5` | `shell --container php-5` |
| `logs php-5 --lines 50` | `logs --container php-5 [--lines 50]` |

### 4.2 `/db`

| Antes | Depois |
|---|---|
| `tools --optimize <dump>` | `tools optimize --file <dump>` |
| `tools --install <dump> --database db …` | `tools install --file <dump> --database db [--host] [--user] [--password] [--port]` |

`--password` continua opcional; ausente mantém o `-p` interativo do MySQL.

### 4.3 `/web`

| Antes | Depois |
|---|---|
| `convert --site <url> [--format md]` | inalterado |
| `capture start\|capture\|stop [--format md]` | inalterado (ação posicional; `--format` só em `capture`) |

### 4.4 `/dev`

| Antes | Depois |
|---|---|
| `run <task>` | `run --task <nome>` |
| `run watch <task>` | `run --task <nome> --watch` |
| `run list` / `run --tasks` | `run list` |
| `run init` | `run init` |
| `git --root-dir d --command "git …"` | inalterado (chave vira `root_dir`) |
| `plugin --name x` | inalterado |

`run` sem ação = executar `--task` (default `default`).

### 4.5 `/llm`

| Antes | Depois |
|---|---|
| `send --prompt "x" [--host] [--port] [--model] [--system] [--new-chat] [--timeout]` | inalterado; `--new-chat` passa a bool tri-state (`None` = não enviar) |

### 4.6 `/desktop`

| Antes | Depois |
|---|---|
| `apps chrome --desktop 2` | `apps --app chrome --desktop 2` |
| `apps --workspace dev` | inalterado |
| `task start <codigo>` | `task start --code <codigo>` |
| `task resume <codigo>` | `task resume --code <codigo>` |
| `task report <codigo>` | `task report --code <codigo>` |
| `task list` | inalterado |
| `metrics [--file f]` | inalterado |

`apps._parse_args` é apagado; o handler usa `parsed`.

### 4.7 Harness (D3)

| Antes | Depois |
|---|---|
| `run code:skeleton --level map` | inalterado (`<task>` é ação; `--level` já é nomeado) |
| `run code:skeleton --param split_map=true` | `run code:skeleton --split-map=true` |
| `run code:read --param path=X --param lines=40` | `run code:read --path X --lines 40` |
| `exec --clip\|--file F\|--stdin` | inalterado |
| `ask "pergunta" [--context …] [--budget …]` | `ask --question "pergunta" [--context …] [--budget …]` |
| `install/start/stop/prepare/preprocess/config` | inalterado (só tipagem/validação) |
| `state save\|load\|list`, `watch clip\|downloads`, `clean artifacts\|runs` | inalterado (ação posicional) |
| `--yes`, `--dry-run`, `--no-clipboard`, `--config` | inalterado (flags globais declaradas) |

Regras específicas do harness:

- Um único `harness_core/args.py` com `_parse_run_args`/`_extract_config`;
  apagar as cópias de `commands/harness.py:40,612`.
- Normalizar `-`→`_` em todas as origens (o `--param` deixa de existir).
  `TaskSpec` não declara tipos: os valores chegam como texto (ou `True` quando a
  flag vem sem valor) e a validação de obrigatórios/desconhecidos continua no
  `engine.py:188-215`.
- `required`/`optional` continuam validados no `engine.py:188-215`; as mensagens
  passam a usar o mesmo formato (`kind`, `usage`) do núcleo.
- `mcp_server.py:272-279` e `_params_argv` (`:300-306`) geram
  `["--chave", valor]` em vez de `["--param", "chave=valor"]`.
- `prompt`/catálogo (`catalog.py`) passa a expor `--flag` no lugar de `param`.
- `commands/harness*.py` mantêm `help_text`, mas com um teste de guarda garantindo
  que todo parâmetro do catálogo é aceito como `--kebab` na CLI.

---

## 5. Ondas

### P0 — Fundação · ~1 dia

- [x] `core/packs/args.py` (`Option`, `Action`, `Args`, `ArgError`, `parse`,
      `render_usage`, `coerce`).
- [x] `SubCommand` com `actions`/`options`, validação no `__post_init__`,
      `usage` gerado.
- [x] Dispatcher: parse + validação + `ArgError` → `(False, dict)`.
- [x] `tests/test_packs_args.py` (formas `=`/separado, `--no-`, bool textual,
      tipos, `choices`, repetição, valor com `--`, desconhecido, obrigatório,
      aspas e caminho Windows).

### P1 — `/docker` + `/web` · ~1 dia

- [x] Schemas, handlers, `usage`, testes (`test_packs_docker_db.py`,
      `test_packs_commands.py`).

### P2 — `/dev` + `/db` + `/llm` · ~1 dia

- [x] `dev/run` com `--task/--watch`, `db/tools` com ações `optimize|install`,
      `llm/send` bool tri-state.

### P3 — `/desktop` · ~0,5 dia

- [x] Apagar `_parse_args`, migrar `apps`/`task`, atualizar
      `test_packs_desktop.py`.

### P4 — Harness (D3) · ~1,5 dia

- [x] `harness_core/args.py` único; remover duplicatas.
- [x] Remover `--param`; `--chave valor`/`--chave=valor`.
- [x] `ask --question`.
- [x] `mcp_server.py` e testes do harness (`test_cli_run.py`,
      `test_cli_contract.py`, `test_mcp_routing.py`, `test_prompt.py`).

### P5 — Documentação, scaffold e guardas · ~0,5 dia

- [x] `README.md`, `AGENTS.md`, `docs/plano-packs.md`, `spec.md` e os READMEs do
      harness (exemplos e convenção).
- [x] `/dev plugin` gera `options=` e handler com `parsed`.
- [x] Guardas em `tests/test_packs_contract.py`: (a) toda opção aparece no usage
      gerado; (b) nenhum handler chama `parse_args`; (c) nenhum pack define parser
      local; (d) todo parâmetro de `TaskSpec` é aceito como `--kebab` e volta
      snake, e `--param` não voltou ao código/documentação.
- [x] Remover o fallback legado do dispatcher.
- [x] `.venv\Scripts\python.exe -m pytest tests -q` (577 passed).

**Total estimado:** ~5,5 dias.

---

## 6. Riscos

| Risco | Mitigação |
|---|---|
| Quebra de `runfile.py`/`runfile.local.py` que chamam sintaxe antiga | D2 aceita a quebra; a tabela §4 é a referência de migração; `cmd()` falha com erro claro |
| Consumidores externos (`POST /execute`, MCP) | `POST /execute` é string livre; o MCP é migrado na P4 junto |
| Fallback do dispatcher mascarar esquecimento | Guarda (b) + teste que proíbe `parse_args` nos handlers |
| Harness importa YAML/sqlglot no host | `core/packs/args.py` é stdlib puro; manter imports pesados dentro dos métodos |
| Perda de nuance de `--password` vazio | Declarar `type="str"`, `required=False`, default `""` e documentar o `-p` interativo |
| `ask` com `--question` quebrar prompts longos | Aceitar `--question="texto"`; documentar o escape |

---

## 7. Definition of Done

- `/<pack> <sub> --help` lista exatamente as opções aceitas, geradas do schema.
- Flag desconhecida, obrigatório ausente, valor ausente e tipo inválido
  retornam `(False, {"error", "kind", "usage"})` sem executar o handler.
- `--opção=valor`, `--opção valor`, `--no-opção` e `list` repetível funcionam em
  todos os packs e no harness.
- Nenhum handler converte tipo, valida obrigatório ou imprime usage.
- Um único normalizador de nomes/booleanos para as duas famílias.
- `--param` não aparece em código (exceto a mensagem de migração em
  `harness_core/args.py`), na documentação de uso, nos testes ou nos prompts.
- `pytest tests -q` verde, incluindo as quatro guardas da P5.

---

## 8. Decisões (fechadas)

- **D1 — Sem posicionais.** Ação e tarefa continuam posicionais por serem
  seletores; todo o resto é nomeado.
- **D2 — Sem compatibilidade.** Sintaxe antiga removida; sem aliases e sem
  período de transição.
- **D3 — Harness no formato novo.** `--param` removido; parâmetros de tarefa
  usam `--chave valor`/`--chave=valor` e as mesmas regras de nome, tipo e erro.
