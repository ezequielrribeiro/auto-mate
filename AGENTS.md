# AGENTS.md — Auto-Mate (núcleo)

## Repositórios

- **`auto-mate`** (este): núcleo da CLI — TUI, task runner, MCP, infraestrutura de
  packs, skins, empacotador `.matepack`, instalador e skill principal.
- **`auto-mate-packs`**: packs oficiais (`db`, `desktop`, `dev`, `docker`, `llm`,
  `mapper`, `rag`, `watcher`, `web`), testes e skill do mapper.

Clone os dois lado a lado para desenvolver packs. O repo de packs usa
`automate` como dependência editable do repositório irmão.

## Entrypoint & Run

- Entry: `python -m automate` (`src/automate/cli/run.py`).
- Comando principal: `auto-mate`; alias: `mate`.
- REST API: `api_server.py` (FastAPI).
- Checkout: `uv sync --extra dev`; launchers `auto-mate.cmd`/`auto-mate.ps1`
  usam o `.venv`.
- Diagnóstico: `auto-mate doctor [--json]`.
- Release: `uv run python scripts/release.py --clean` (wheel/sdist, `install.ps1`,
  `release.json` com `packs_release`).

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
- `src/automate/security/` — redact.
- `src/automate/integration/` — agentes, skills e MCP config.
- `src/automate/skills/automate/` — skill principal.
- `src/automate/matepack.py` — formato `.matepack`.
- `src/automate/paths.py` — state dir (`%LOCALAPPDATA%\automate` ou
  `AUTOMATE_HOME`), config (`automate.json` + `automate.local.json`).

## Packs

- Manifesto: `automate-pack.json` e `[tool.automate]`.
- Entry point: `automate.packs`.
- API: `api = ">=3,<4"`.
- Artefato: `.matepack`.
- Runtime: `runtime = "uv"` + `requirements.txt`; `/pack install` roda
  `uv pip install --python <sys.executable> -r requirements.txt`. Não há venv por
  pack. `pack_python()` retorna o interpretador do CLI.
- Comandos de desenvolvimento: `/dev deps --name <pack>` (instala dependências).
- Packs oficiais não ficam neste repositório. O `release.json` do núcleo aponta
  para `packs_release` (manifesto do repo de packs).
- Instalação por pip (`entrypoint`) já resolve dependências; `runtime=uv` é para
  packs instalados por `.matepack`/diretório.

## Skins

- Formato JSON com `id`, `title`, `art`, `compact_art`, `welcome` e estilos.
- `--skin`, `--skin-dir`, `--list-skins`; `AUTOMATE_SKIN`, `AUTOMATE_SKINS`.
- Ordem: `--skin-dir` → `AUTOMATE_SKINS` → `<state_dir>/skins` → embutidas.
- `crivonansky` preserva título/arte antigos; a skin padrão é `auto-mate`.
- Testes: `tests/test_skins.py`.

## Contratos

- Handlers de pack: `run(pack, parsed) -> (sucesso, dict | None)`.
- Parâmetros nomeados; `--option=value`; booleans `--flag`, `--no-flag`.
- Saída capturada por `io.StringIO`; Rich markup é renderizado na TUI.
- Bloco de resultado: `automate-result`.
- Cache do task runner: `.automate/run-cache.json`.
- Exportações da TUI: `automate-output-*.txt`.
- Config: `automate.json`; overlay `automate.local.json`; marcador de projeto
  `.automate.json`.

## Variáveis de ambiente

`AUTOMATE_HOME`, `AUTOMATE_CONFIG`, `AUTOMATE_PACKS`, `AUTOMATE_CLI`,
`AUTOMATE_PYTHON`, `AUTOMATE_UV`, `AUTOMATE_NO_CLIPBOARD`, `AUTOMATE_HISTORY`,
`AUTOMATE_OUTPUT_DIR`, `AUTOMATE_SKIN`, `AUTOMATE_SKINS`,
`AUTOMATE_PACKS_RELEASE`, `AUTOMATE_RELEASE_URL`, `AUTOMATE_WHEELHOUSE`.

## Testes

```powershell
uv sync --extra dev
uv run python -m pytest tests -q
```

A suíte do núcleo não depende dos packs reais. Os testes de packs ficam no repo
`auto-mate-packs` (`uv sync --all-packages`; `uv run pytest tests -q`).

## Convenções

- Módulos Python não podem ter nome de módulo da stdlib.
- O pacote instalado é read-only; escrita sempre no state dir.
- Não copie para o clipboard em execução de agente
  (`AUTOMATE_NO_CLIPBOARD=1`).
- Windows: use `ps_launch` para novas janelas PowerShell.
- `run.ps1`/`auto-mate.ps1` rodam `migrate` antes do comando.
