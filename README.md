# Auto-Mate

CLI extensível com TUI (Textual), task runner, MCP opcional e packs de domínio.
O nome brinca com **chimarrão** (erva-mate) e **automate**: automação com um
toque de mate.

O núcleo é distribuído por este repositório. Os packs oficiais ficam em
[`auto-mate-packs`](https://github.com/ezequielrribeiro/auto-mate-packs) e são
instalados com `/pack install`.

## Funcionalidades

- TUI com input, output com quebra automática de linha, busca, exportação e skins
- Task runner no estilo gulp.js (`runfile.py`, `series`, `parallel`, `watch`)
- MCP nativo opcional (`auto-mate mcp config`)
- Packs independentes (`/pack install`, `.matepack`)
- API REST (`python api_server.py`)
- Diagnóstico (`auto-mate doctor`)

## Requisitos

- Windows 10/11 para o instalador oficial
- `uv` e Python 3.12 são provisionados pelo instalador
- Docker/MySQL são opcionais e pertencem aos packs

## Instalação

```powershell
irm https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/install.ps1 | iex
```

O instalador:

1. instala o `uv` e o Python 3.12
2. instala o núcleo com `uv tool install`
3. lê o `release.json` do repositório de packs
4. instala cada `.matepack` com `auto-mate /pack install`
5. roda `auto-mate setup` e `auto-mate doctor`

Para instalar apenas o núcleo:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -NoPacks
```

## Uso

```powershell
auto-mate --version
auto-mate doctor
auto-mate /help
auto-mate /pack list
auto-mate /pack install --ref dist\mapper-1.0.0.matepack
```

Sem argumentos, abre a TUI:

```powershell
auto-mate
```

## Skins

A TUI aceita skins em JSON:

```powershell
auto-mate --list-skins
auto-mate --skin crivonansky
auto-mate --skin-dir .\skins --skin minha-skin
```

- `auto-mate` — skin padrão (título **Auto-Mate** e arte temática de mate)
- `crivonansky` — skin de homenagem, com título **Crivonansky** e a arte antiga
- Skins do usuário: `<state_dir>/skins` ou `AUTOMATE_SKINS`

Sem `--skin`, a precedência é `AUTOMATE_SKIN` → `ui.skin` do `automate.json`
(ou do overlay `automate.local.json`) → `auto-mate`.

Formato:

```json
{
  "id": "minha-skin",
  "title": "Minha CLI",
  "welcome": "digite /help para começar",
  "art": "...",
  "compact_art": "...",
  "art_style": "bold cyan",
  "title_style": "bold",
  "welcome_style": "dim",
  "compact_breakpoint": 60
}
```

## Packs

Os packs são publicados separadamente. Comandos:

```text
auto-mate /pack list
auto-mate /pack install --ref <wheel|.matepack|diretório|git+URL> [--force]
auto-mate /pack update --all
auto-mate /pack doctor
auto-mate /pack remove --name <comando> [--purge]
```

Um pack declara `api = ">=3,<4"` e, quando tem dependências, `runtime = "uv"`.
O `/pack install` instala o `requirements.txt` no interpretador do CLI com
`uv pip install --python <CLI>`; não há venv por pack.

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

## Atualização

```powershell
auto-mate update --check
auto-mate update --all
auto-mate update --core
auto-mate update --packs
auto-mate update --rollback
```

O update de packs lê o manifesto separado do repositório `auto-mate-packs`.
Use `AUTOMATE_PACKS_RELEASE` para apontar outra URL.

No Windows, `--core` e `--all` rodam em segundo plano (o `auto-mate.exe` em uso
não pode ser substituído) e registram PID, log e `updates/last-status.json`;
`--packs` roda no próprio processo. Detalhes em `docs/instalacao.md`.

## Integração com agentes

A integração padrão é **CLI + skill**; o MCP é opcional.

```powershell
auto-mate setup --agents auto
auto-mate skill list
auto-mate mcp config --agent opencode --mode lite
```

A skill principal chama o wrapper `scripts/mate.py`, que desativa o clipboard
(`AUTOMATE_NO_CLIPBOARD=1`).

## Estrutura

```text
src/automate/
  cli/          # TUI, skins e entrypoints
  commands/     # /help e /pack
  mcp/          # servidor MCP
  packs/        # infraestrutura de packs
  plugins/      # descoberta
  run/          # task runner
  security/     # redact
  integration/  # agentes e skills
  skills/       # skill principal
  skins/        # skins embutidas
  matepack.py   # empacotador .matepack
tests/          # testes do núcleo
```

## Licença

MIT.
