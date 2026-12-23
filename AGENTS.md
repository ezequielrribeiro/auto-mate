# AGENTS.md — Auto-Mate (núcleo)

## Repositórios

- **`auto-mate`** (este): núcleo da CLI — TUI, task runner, MCP, infraestrutura de
  packs, skins, empacotador `.matepack`, instalador e skill principal.
- **`auto-mate-packs`**: packs oficiais (brain, desktop, dev, docker, mapper,
  playwright, rag, watcher) e os testes deles.

Clone os dois lado a lado para desenvolver packs. O repo de packs usa
`automate` como dependência editable do repositório irmão.

## Comandos

```powershell
uv sync --extra dev
uv run python -m pytest tests -q
uv run python -m pytest tests/test_cli.py -q
uv run python -m pytest tests/test_cli.py::test_version_flag -q
uv run python scripts/measure_context.py --check
uv run python -m build
uv run python scripts/release.py --clean   # wheel/sdist + install.ps1 + release.json
```

- CI é Windows-only (Python 3.12 e 3.13) e roda, nesta ordem: `pytest` →
  `measure_context.py --check` → `-m build` → smoke do wheel instalado
  (`auto-mate /help` e `mate /help`).
- Não há lint/formatter/typecheck configurados (sem ruff/black/mypy); não invente
  esses comandos.
- Diagnóstico local: `auto-mate doctor [--json]`.

## Entrypoint e dispatch

- `src/automate/__main__.py` → `cli/run.py:main`. Sem argumentos abre a TUI;
  `--version` sai antes do bootstrap.
- `run.py` intercepta `migrate`, `doctor`, `setup`, `skill`, `mcp` e `update`
  antes do executor; qualquer outro argv vira comando não interativo (`/...`).
- Sem `automate.json`, o CLI roda `migrate --quiet` automaticamente (exceto
  `setup`/`skill`/`update`/`mcp`).
- Saída em pipe desativa o clipboard (`AUTOMATE_NO_CLIPBOARD=1`).
- `auto-mate.cmd`/`auto-mate.ps1` usam `.venv` e `src/` via `PYTHONPATH`; caem
  para `python`/`py` se o `.venv` não existir.
- `api_server.py` (FastAPI, shim de dev; aplica a política `mcp`, exige
  `AUTOMATE_API_TOKEN` fora do loopback e roda cada `/execute` em subprocesso,
  matando a árvore de processos no timeout) e `mcp_server.py` (shim) não vão
  para o wheel; o entry point real do MCP é `automate-mcp` → `automate.mcp.server:main`.

## Arquitetura

- `src/automate/command.py`, `registry.py`, `context.py`, `parser.py`,
  `executor.py`, `loader.py`, `factory.py` — framework.
- `src/automate/run/` — task runner (gulp.js-style).
- `src/automate/commands/` — `/help` e `/pack`.
- `src/automate/packs/` — manifesto, dispatch, args, config, runtime (`uv`),
  confirmação e progresso.
- `src/automate/plugins/` — descoberta de packs (`automate.packs`).
- `src/automate/cli/` — TUI, skins e entrypoint.
- `src/automate/skins/` — skins embutidas (`auto-mate`, `crivonansky`).
- `src/automate/mcp/` — servidor MCP (`automate-mcp`).
- `src/automate/integration/` — agentes, skills e MCP config.
- `src/automate/skills/automate/` — skill principal empacotada.
- `src/automate/matepack.py` — formato `.matepack`.
- `src/automate/paths.py` — state dir, config e marcador de projeto.

## Contratos e armadilhas

- Handler de pack: `run(pack, parsed) -> (sucesso, dict | None)`; parâmetros
  nomeados; booleans `--flag`/`--no-flag`; saída capturada em `io.StringIO`.
- Resultado vai em bloco `automate-result`; `[truncado: ...]` sinaliza corte.
- API pública de packs é só `automate/api/__init__.py` (`API_VERSION = 3`);
  packs importam daí, nunca de módulos internos.
- Guardas de import nos testes: `automate/api` não pode puxar
  `yaml`/`sqlglot`/`pyperclip`; `automate.mcp.server` não pode importar `rich`;
  nada em `src/` pode importar `core` (nome legado).
- Versão única em `src/automate/version.py`; o `pyproject.toml` lê via `attr`.
- Wheel: `namespaces = false` e exclui `.venv`/`vendor`; `api_server.py` e
  `mcp_server.py` não são empacotados; novos arquivos da skill exigem entrada em
  `package-data`.

## Packs

- Manifesto: `automate-pack.json` e `[tool.automate]`; entry point `automate.packs`.
- API: `api = ">=3,<4"`. Artefato: `.matepack`.
- Runtime: `runtime = "uv"` + `requirements.txt`; `/pack install` roda
  `uv pip install --python <sys.executable> -r requirements.txt`. Não há venv por
  pack; `pack_python()` retorna o interpretador do CLI.
- Instalação por pip (`entrypoint`) já resolve dependências; `runtime=uv` é para
  packs instalados por `.matepack`/diretório. `/pack install` e `/pack update`
  cobrem o fluxo instalado; `/dev deps --name <pack>` serve só ao pack descoberto
  por diretório (fora do store, por exemplo via `AUTOMATE_PACKS`).
- Packs oficiais não ficam neste repositório. O `release.json` do núcleo aponta
  para `packs_release` (manifesto do repo de packs).

## Skills e orçamento de contexto

- A cópia do checkout `.opencode/skills/automate/` deve ser **byte-a-byte igual**
  a `src/automate/skills/automate/` (`tests/test_skill_sync.py`); edite as duas
  ou copie.
- `scripts/measure_context.py --check` falha acima de: metadata 120 tokens, body
  900, cada reference 2000, MCP full 600, MCP lite 350.

## Skins

- Formato JSON com `id`, `title`, `art`, `compact_art`, `welcome` e estilos.
- `--skin`, `--skin-dir`, `--list-skins`; `AUTOMATE_SKIN`, `AUTOMATE_SKINS`.
- Ordem: `--skin-dir` → `AUTOMATE_SKINS` → `<state_dir>/skins` → embutidas.
- `crivonansky` preserva título/arte antigos; a skin padrão é `auto-mate`.
- Testes: `tests/test_skins.py`.

## Config e estado

- State dir: `%LOCALAPPDATA%\automate` ou `AUTOMATE_HOME`; config base
  `automate.json` + overlay `automate.local.json`; marcador local/opcional
  `.automate.json`.
- O pacote instalado é read-only: escrita sempre no state dir.

## Mapper

- Projeto deste repo: `cli-automate`. O motor resolve sozinho pelo
  `.automate.json` (se existir) ou pelo `legacy.repo_path` que contém o cwd.
- Precedência: `--project` → `MAPPER_PROJECT` → `.automate.json` → `repo_path`
  do cwd → `default`. Só passe `--project` para forçar outro projeto.
- O `.automate.json` é local/opcional; o repo não depende dele (o cadastro do
  projeto no state já contém o `repo_path`).

## Testes

- `pytest` usa `pythonpath = ["src"]` (não precisa instalar o pacote); o
  `conftest.py` isola `AUTOMATE_HOME` e remove `AUTOMATE_PACKS`.
- A suíte do núcleo não depende dos packs reais. Os testes de packs ficam no repo
  `auto-mate-packs` (`uv sync --all-packages`; `uv run pytest tests -q`).

## Convenções

- Não copie para o clipboard em execução de agente.
- Windows: abra novas janelas PowerShell com
  `automate.packs.helpers.proc.ps_launch` (retorna `False` fora do Windows; roda
  `powershell -EncodedCommand` sem `shell=True`).
- Cache do task runner: `.automate/run-cache.json` no diretório do runfile.
- Exportações da TUI: `automate-output-*.txt` (ignoradas pelo git).
- Planos/design em `docs/` (distribuição, MCP, parâmetros, task runner).

## Variáveis de ambiente

- Núcleo: `AUTOMATE_HOME`, `AUTOMATE_CONFIG`, `AUTOMATE_PACKS`, `AUTOMATE_CLI`,
  `AUTOMATE_PYTHON`, `AUTOMATE_UV`, `AUTOMATE_NO_CLIPBOARD`, `AUTOMATE_HISTORY`,
  `AUTOMATE_OUTPUT_DIR`, `AUTOMATE_SKIN`, `AUTOMATE_SKINS`,
  `AUTOMATE_PACKS_RELEASE`, `AUTOMATE_RELEASE_URL`, `AUTOMATE_WHEELHOUSE`,
  `AUTOMATE_API_TOKEN` (Bearer do `api_server.py`).
- MCP: `AUTOMATE_CWD`, `AUTOMATE_ALLOW_WRITE`, `AUTOMATE_ALLOW_DESTRUCTIVE`,
  `AUTOMATE_TIMEOUT`, `AUTOMATE_MAX_CHARS`, `AUTOMATE_MCP_DEBUG`,
  `AUTOMATE_MCP_MODE`.
