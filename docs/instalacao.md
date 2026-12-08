# Instalação e uso do Auto-Mate

## Requisitos

- Windows 10/11 para o instalador oficial
- Internet para baixar uv, Python e os artefatos
- Docker/MySQL/Selenium são dependências dos packs, não do núcleo

## Instalação do zero

```powershell
irm https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/install.ps1 | iex
```

Ou, a partir de um bundle local:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

O instalador:

1. instala o **uv**;
2. provisiona **Python 3.12**;
3. baixa o wheel do núcleo;
4. instala com `uv tool install`;
5. adiciona o binário ao PATH;
6. lê o `release.json` de `auto-mate-packs` e instala os `.matepack`;
7. roda `auto-mate migrate`;
8. integra a skill via CLI;
9. roda `auto-mate doctor`.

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
```

Sem argumentos, abre a TUI. Skins:

```powershell
auto-mate --list-skins
auto-mate --skin crivonansky
auto-mate --skin-dir .\skins --skin minha-skin
```

Sem `--skin`, a precedência é `AUTOMATE_SKIN` → `ui.skin` do `automate.json`
(ou do overlay `automate.local.json`) → `auto-mate`.

## Packs

```text
auto-mate /pack list
auto-mate /pack install --ref <wheel|.matepack|diretório|git+URL> [--force]
auto-mate /pack update --all
auto-mate /pack doctor
auto-mate /pack remove --name <comando> [--purge]
```

Os packs oficiais são publicados em
[`auto-mate-packs`](https://github.com/ezequielrribeiro/auto-mate-packs).
O `/pack install` instala dependências com `uv` no interpretador do CLI; não há
venv por pack.

## Atualização

```powershell
auto-mate update --check
auto-mate update --core
auto-mate update --packs
auto-mate update --all
auto-mate update --rollback
```

O update de packs lê o manifesto separado do repositório de packs. Use
`AUTOMATE_PACKS_RELEASE` para apontar outra URL.

## Onde ficam os dados

`state_dir()` = `%LOCALAPPDATA%\automate` (ou `AUTOMATE_HOME`):

| Caminho | Conteúdo |
|---|---|
| `automate.json` | config efetiva |
| `automate.local.json` | overlay da máquina |
| `packs/<nome>` | packs instalados e marker `deps.json` |
| `workspace/<pack>` | knowledge, runs, logs e graph.sqlite |
| `skins/` | skins do usuário |
| `updates/` | manifesto, wheel/packs baixados e versão anterior |
| `agents.json` | skill instalada por agente |

O pacote instalado é read-only.

## Diagnóstico

```powershell
auto-mate doctor
auto-mate doctor --json
uv --version
uv tool list
uv tool dir --bin
```

## Release (mantenedores)

```powershell
uv sync --extra dev
uv run python -m pytest tests -q
uv run python scripts/release.py --clean
```

Gera em `dist/`: wheel + sdist, `install.ps1`, `release.json` e `SHA256SUMS`.
Os packs são publicados pelo repositório `auto-mate-packs`.
