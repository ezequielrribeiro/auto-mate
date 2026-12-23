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
venv por pack. Se a instalação (`--force`) ou o `/pack update` falhar ao preparar
as dependências, a versão anterior é restaurada: packs do store voltam do backup
em `updates/pack-backups/`; packs instalados por entrypoint são reinstalados pela
origem gravada no índice (ou por `dist==versão`).

## Atualização

```powershell
auto-mate update --check
auto-mate update --core
auto-mate update --packs
auto-mate update --all
auto-mate update --rollback
```

Cada escopo é respeitado: `--core` troca só o núcleo, `--packs` reinstala só os
packs e `--all` faz os dois.

No Windows, `--core` e `--all` rodam o instalador em um **processo separado**,
porque o `auto-mate.exe` em uso não pode ser substituído. O comando imprime o
PID e o caminho do log, acompanha o helper até o fim e mostra a saída; o
desfecho também fica em `updates/last-status.json` (`version`, `exit`,
`finished`, `error`). Se o instalador morrer antes de executar, o comando
termina com código 1 e mostra o log, em vez de anunciar sucesso. `--packs` não
substitui o executável e roda no próprio processo, com a saída no terminal.

No `--rollback`, o bundle anterior guarda também o `install.ps1` e o
`installer_sha256`; o Windows executa esse instalador salvo com `-Rollback`
(sem `-Update`, para não sobrescrever a pasta `previous`).

O instalador aceita `-NoCore` (atualiza só os packs), `-NoPacks` (só o núcleo) e
`-From <dir>` para um bundle local.

O update de packs lê o manifesto separado do repositório de packs. Use
`AUTOMATE_PACKS_RELEASE` para apontar outra URL.

Integridade: o `update` só aceita manifesto/artefatos por **HTTPS** e exige
`sha256` para o wheel e para cada `.matepack`. No Windows, o `install.ps1` só é
executado depois de conferir `installer_sha256` (campo do `release.json` do
núcleo). Manifesto sem hash ou com nome de artefato fora do padrão é recusado.

Arquivos do update:

| Caminho | Conteúdo |
|---|---|
| `updates/update-<versão>.log` | saída do instalador |
| `updates/update-<versão>.pid` | PID do instalador em segundo plano |
| `updates/last-status.json` | resultado do último update (`finished`, `exit`, `error`) |
| `updates/previous/` | wheel, manifesto, packs e `install.ps1` da versão anterior (rollback) |
| `updates/pack-backups/` | backup temporário de pack durante `/pack install --force` ou `/pack update` |

Se a atualização falhar, rode o instalador em primeiro plano para ver a saída:

```powershell
$work = Join-Path $env:LOCALAPPDATA 'automate\updates\<versão>'
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $work 'install.ps1') -Update -From $work
```

## Onde ficam os dados

`state_dir()` = `%LOCALAPPDATA%\automate` (ou `AUTOMATE_HOME`):

| Caminho | Conteúdo |
|---|---|
| `automate.json` | config efetiva |
| `automate.local.json` | overlay da máquina |
| `packs/<nome>` | packs instalados e marker `deps.json` |
| `workspace/<pack>` | knowledge, runs, logs e graph.sqlite |
| `skins/` | skins do usuário |
| `updates/` | manifesto, wheel/packs baixados, logs, PID, status e versão anterior |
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

Gera em `dist/`: wheel + sdist, `install.ps1`, `release.json` (com `sha256` do
wheel e `installer_sha256`) e `SHA256SUMS`. Os packs são publicados pelo
repositório `auto-mate-packs` (`release.json` com `sha256` por `.matepack`).
