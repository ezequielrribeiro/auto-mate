# W1 — Execução detalhada: SDK `automate`, layout `src/` e caminhos

> **Documento hist?rico (planejamento).** Pode citar comandos, flags e caminhos antigos; a refer?ncia atual s?o README, `docs/instalacao.md`, `docs/task-runner.md` e as skills.

**Status:** concluída (30/11/2026) — C1..C4 commitados, tag `w1-sdk`
**Pré-requisito:** W0 — `pyproject.toml`, `core/version.py`, CI, 565 testes verdes.
**Resultado da fase:** `python -m automate` funcionando de qualquer diretório,
imports `automate.*`, shim `core` de um ciclo, `paths.py`/state dir e
`automate.api`. Nenhum pack é tocado estruturalmente (isso é W3/W4).

**Fora da W1:** descoberta por entry point e `/pack` (W2); mover a `fixture`,
`workspace` e o venv do mapper para o state dir (W4 — inseparável de reescrever
`ops.py`/`install.ps1`); bootstrap de dependências (W6).

---

## 1. Estado de partida

| Item | Valor |
|---|---|
| Testes | 565 passando (`python -m pytest tests -q`) |
| Wheel | 205 arquivos, 860 KB descomprimido, 0 de `.venv`/`vendor`, 16 de fixture |
| Arquivos `.py` (sem venv/vendor) | 249 — 39 em `core/`, 57 em `commands/packs/`, 79 em `commands/complements/`, 21 em `tests/` |
| Ocorrências a reescrever | 156 `from/import core`, 171 `core.` no total, 5 refs a `tui_*` |
| Branch | `feat/harness-split` |

Commits da fase (todo commit fecha com a suíte verde):

| Commit | Conteúdo |
|---|---|
| **C1** | Rename atômico: `core/`→`src/automate/`, `commands/`→`src/commands/`, entrypoints, shim `core`, pyproject `src` |
| **C2** | `paths.py` + config no state dir |
| **C3** | `automate.api` (superfície pública) |
| **C4** | Fechamento: guarda-corpo, `AGENTS.md`, smoke do wheel, tag `w1-sdk` |

> **C1 é grande de propósito.** Mover e reescrever imports em commits separados
> deixaria o repositório quebrado no meio. `git diff -M` mostra renomeações, não
> conteúdo novo; revise por diretório, não por arquivo.

---

## 2. Pré-voo

```powershell
git switch -c w1-sdk feat/harness-split
git rev-parse HEAD          # anote: é o ponto de rollback
.\.venv\Scripts\python.exe -m pytest tests -q
```

Dados não versionados que vivem dentro de `commands/` e serão **carregados junto**
(por isso o move usa `Move-Item`, não `git mv`):

```powershell
# inventário (esperado: .venv 179 MB, vendor 7,8 MB, workspace 2 MB)
Get-ChildItem commands\complements\mapper -Force -Directory |
  Where-Object Name -in '.venv','vendor','workspace' |
  Select-Object FullName

# antídoto: 179 MB de venv não pode entrar no wheel nem no histórico
Remove-Item -Recurse -Force commands\complements\mapper\.venv -ErrorAction SilentlyContinue
Get-ChildItem . -Recurse -Directory -Filter __pycache__ |
  Where-Object FullName -notmatch '\\\.venv\\' |
  Remove-Item -Recurse -Force
```

O `.venv` do mapper é recriado por `/mapper install` (idempotente). `vendor/` e
`workspace/` **precisam** ser movidos: `vendor` é dependência baixada (7,8 MB) e
`workspace` tem o `knowledge/` e o `graph.sqlite` do usuário.

---

## 3. C1 — Rename atômico

### 3.1 Movimentação

```powershell
New-Item -ItemType Directory src, src\automate, src\automate\cli | Out-Null

Move-Item commands src\commands
Move-Item core\*   src\automate\
Move-Item tui_app.py  src\automate\cli\app.py
Move-Item tui_log.py  src\automate\cli\log.py
Move-Item tui_logo.py src\automate\cli\logo.py
```

`core/` fica vazio (só `__pycache__`); o shim é recriado em §3.3.

Árvore resultante:

```
src/
  automate/        # ex-core/ (amerge, executor, loader, packs/, mcp/, run/, security/)
    cli/{app,log,logo,run}.py
    version.py
    __init__.py  __main__.py
  commands/           # ex-commands/ (desaparece na W5)
core/__init__.py      # shim: core.* -> automate.*
```

### 3.2 Codemod de imports

Criar `scripts/dev/rename_to_sdk.py` (apagar em C4). Ele **não** toca em
`.venv`, `vendor`, `build`, `dist`; escreve com `newline="\n"` porque o repo é LF
(`core.autocrlf=true`, working tree LF).

```python
"""One-shot da W1: reescreve imports core.*/tui_* -> automate.*. Remover depois."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP = {".venv", "vendor", "build", "dist", "__pycache__", ".git"}

IMPORT = re.compile(r"^(\s*(?:from|import)\s+)core(?=[.\s])", re.M)
STRING = re.compile(r"""(["'])core\.""")
TUI = re.compile(r"^(\s*(?:from|import)\s+)(tui_app|tui_log|tui_logo)\b", re.M)
TUI_MAP = {
    "tui_app": "automate.cli.app",
    "tui_log": "automate.cli.log",
    "tui_logo": "automate.cli.logo",
}


def rewrite(text: str) -> str:
    text = IMPORT.sub(r"\1automate", text)
    text = STRING.sub(r"\1automate.", text)
    return TUI.sub(lambda m: m.group(1) + TUI_MAP[m.group(2)], text)


def main() -> int:
    changed = 0
    for path in ROOT.rglob("*.py"):
        if SKIP & set(path.parts):
            continue
        try:
            original = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"skip (não-utf8): {path}", file=sys.stderr)
            continue
        updated = rewrite(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8", newline="\n")
            changed += 1
    print(f"{changed} arquivo(s) atualizados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

```powershell
.\.venv\Scripts\python.exe scripts\dev\rename_to_sdk.py
git diff --stat | Select-Object -Last 5
```

Conferência (deve sobrar **zero**, exceto o próprio teste do shim):

```powershell
git grep -nE "^\s*(from|import)\s+core\b" -- src tests runfile.py runfile.local.py `
  ':!tests/test_core_shim.py'
```

Ajustes manuais que o codemod não faz:

| Arquivo | Ajuste |
|---|---|
| `automate.json` | `commands/complements/mapper/fixture/...` → `src/commands/complements/mapper/fixture/...` (o teste `test_repo_config_is_structure_only` resolve a partir da raiz) |
| `runfile.py` / `runfile.local.py` | imports já reescritos; ambos passam a exigir `src` no `sys.path` (o `run.ps1` passa a exportar `PYTHONPATH`) |
| `src/automate/mcp/runner.py` | `ROOT`/`.venv`/`automate.py` deixam de existir: `PYTHON = os.environ.get("AUTOMATE_PYTHON") or sys.executable`, `base = [PYTHON, "-m", "automate", *argv]`, `CWD = os.environ.get("AUTOMATE_CWD") or None` |
| `src/commands/complements/mapper/hooks.py:88-99` | `PROJECT_ROOT` + `automate.py` → gerar hook com `-m automate`: `AUTOMATE_MODULE=automate` e `"$PYTHON" -m "$AUTOMATE_MODULE"` (em vez de `"$AUTOMATE"`) |
| `pyproject.toml` | §3.5 |

### 3.3 Shim `core`

`core/__init__.py` (o **único** arquivo do pacote `core`, e ele **não** é
empacotado — `packages.find` aponta para `src/`; empacotar um `core` top-level é
exatamente a colisão que estamos eliminando).

```python
"""Compatibilidade temporária (W1–W5): ``core.*`` -> ``automate.*``.

Não é empacotado. Existe para ``runfile.local.py`` e scripts do usuário
continuarem funcionando durante a migração; será removido na W5.
"""

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import warnings

_TARGET = "automate"
_warned = False


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, target: str):
        self._target = target

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        global _warned
        if not _warned:
            _warned = True
            warnings.warn(
                "importar 'core' está obsoleto; use 'automate'",
                DeprecationWarning,
                stacklevel=3,
            )
        # Substitui o módulo vazio pelo real ANTES do import system recolher
        # sys.modules[spec.name] — as duas chaves apontam para o mesmo objeto.
        sys.modules[module.__spec__.name] = importlib.import_module(self._target)


class _AliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname != "core" and not fullname.startswith("core."):
            return None
        real = _TARGET + fullname[len("core"):]
        try:
            real_spec = importlib.util.find_spec(real)
        except (ImportError, AttributeError, ValueError):
            return None
        if real_spec is None:
            return None
        return importlib.machinery.ModuleSpec(
            fullname, _AliasLoader(real), origin=real_spec.origin
        )


if not any(isinstance(f, _AliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _AliasFinder())
```

Por que não devolver o módulo real em `create_module`: a machinery sobrescreveria
`__spec__` do módulo verdadeiro com o nome `core.*`. Substituindo em `exec_module`
o objeto é idêntico (`core.packs.manifest is automate.packs.manifest`) e o
`__spec__` original fica intacto.

`tests/test_core_shim.py`:

```python
def test_alias_e_o_mesmo_objeto():
    from core.packs import manifest as legacy
    from automate.packs import manifest as real

    assert legacy is real
    assert legacy.PackManifest is real.PackManifest


def test_aliases_aninhados():
    from core.run import task as legacy
    from automate.run import task as real

    assert legacy is real


def test_shim_avisa():
    """Aviso de depreciação: em subprocesso, porque só dispara uma vez por processo."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    code = (
        "import warnings\n"
        "with warnings.catch_warnings(record=True) as caught:\n"
        "    warnings.simplefilter('always')\n"
        "    import core.packs.manifest  # noqa: F401\n"
        "assert any(issubclass(w.category, DeprecationWarning) for w in caught), caught\n"
    )
    env = {**os.environ, "PYTHONPATH": str(root / "src")}
    subprocess.run([sys.executable, "-c", code], cwd=root, env=env, check=True)
```

### 3.4 Entrypoints

`src/automate/cli/run.py` (corpo do antigo `automate.py`, sem path hack):

```python
import sys

from automate.bootstrap import build_executor
from automate.output import strip_markup


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def _run_non_interactive(argv: list[str]) -> int:
    if not argv:
        return 1

    executor = build_executor()
    output = executor.execute_args(argv)

    if output:
        print(strip_markup(output))

    success, _ = executor.last_result
    return 0 if success else 1


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    _ensure_utf8()

    if argv:
        raise SystemExit(_run_non_interactive(argv))

    from automate.cli.app import MyCLIApp

    app = MyCLIApp(build_executor())
    app.run()


if __name__ == "__main__":
    main()
```

`src/automate/__main__.py`:

```python
from automate.cli.run import main

if __name__ == "__main__":
    main()
```

`src/automate/__init__.py`:

```python
"""Auto-Mate — SDK e núcleo do CLI extensível."""

from automate.version import API_VERSION, __version__

__all__ = ["API_VERSION", "__version__"]
```

Apagar o `automate.py` da raiz (o corpo virou `cli/run.py`). **Não** mover
`mcp_server.py`/`api_server.py`: o primeiro é o comando configurado no OpenCode
global do usuário e o segundo é o entrypoint documentado do REST. Ambos viram
shims de desenvolvimento **não empacotados**:

```python
# mcp_server.py (raiz)
import os
import sys

_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if os.path.isdir(_SRC):
    sys.path.insert(0, _SRC)

from automate.mcp.server import main

if __name__ == "__main__":
    raise SystemExit(main())
```

`api_server.py` recebe o mesmo bloco `_SRC` no topo; o resto do corpo fica como
está (imports já reescritos). O entrypoint instalado do MCP passa a ser
`python -m automate.mcp`; `mate-api` só na W6.

`run.ps1`:

```powershell
Set-ExecutionPolicy Bypass -Scope Process

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Error "Venv nao encontrado: $py. Rode o instalador primeiro."
    exit 1
}

$env:PYTHONPATH = (Join-Path $root "src")
$config = Join-Path $root "automate.json"
if (Test-Path $config) { $env:AUTOMATE_CONFIG = $config }

& $py -m automate @args
exit $LASTEXITCODE
```

`run.cmd` não muda. `api.ps1`:

```powershell
Set-ExecutionPolicy Bypass -Scope Process
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PYTHONPATH = (Join-Path $root "src")
& (Join-Path $root ".venv\Scripts\python.exe") (Join-Path $root "api_server.py") @args
```

### 3.5 `pyproject.toml`

```diff
 [project.scripts]
-automate = "automate:main"
-mate = "automate:main"
+automate = "automate.cli.run:main"
+mate = "automate.cli.run:main"

 [tool.setuptools]
-# Módulos soltos na raiz...
-py-modules = ["automate", "tui_app", "tui_log", "tui_logo", "api_server", "mcp_server"]
+package-dir = {"" = "src"}
+# mcp_server.py/api_server.py ficam só como shims de dev (não vão para o wheel).

 [tool.setuptools.packages.find]
 namespaces = false
-include = ["core*", "commands*"]
+where = ["src"]
+include = ["automate*", "commands*"]

 [tool.setuptools.dynamic]
-version = { attr = "core.version.__version__" }
+version = { attr = "automate.version.__version__" }

 [tool.setuptools.package-data]
 "commands.complements.mapper" = [...]
+
+[tool.pytest.ini_options]
+# Dev/testes: o pacote vive em src/ e não é instalado no venv do projeto.
+pythonpath = ["src"]
```

`tests/test_packaging.py` (C1):

| Teste | Mudança |
|---|---|
| `test_build_backend_e_versao_unica` | attr `automate.version.__version__` |
| `test_descoberta_nao_leva_venv_nem_vendor` | além de `namespaces is False`, exigir `where == ["src"]` |
| `test_modulos_da_raiz_existem` | **substituir** por `test_shims_de_dev_nao_sao_empacotados`: `mcp_server`/`api_server` existem na raiz e **não** estão em `py-modules` |
| `test_package_data_cobre_a_fixture` | `base = ROOT / "src" / "commands" / "complements" / "mapper"` |

### 3.6 `.gitignore`

Os padrões atuais são ancorados em `commands/...`; depois do move deixam de
casar. Trocar por padrões que sobrevivem a W3/W4:

```diff
-# Harness: dependencias instaladas e artefatos gerados dentro do plugin
-commands/complements/mapper/vendor/
-commands/complements/mapper/workspace/
-commands/complements/harness/vendor/
-commands/complements/harness/workspace/
+# Harness: dependencias instaladas e artefatos gerados dentro do plugin
+**/mapper/vendor/
+**/mapper/workspace/
+**/harness/vendor/
+**/harness/workspace/

-# RAG: backend clonado, staging, logs e pids dentro do plugin
-commands/complements/rag/vendor/
-commands/complements/rag/workspace/
+# RAG: backend clonado, staging, logs e pids dentro do plugin
+**/rag/vendor/
+**/rag/workspace/

-# Watcher: logs, pids, stop files e estado dos observadores
-commands/complements/watcher/workspace/
+# Watcher: logs, pids, stop files e estado dos observadores
+**/watcher/workspace/
```

### 3.7 Verificação do C1

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q          # esperado: 568 passed
.\.venv\Scripts\python.exe -m build                    # wheel em dist/

# dev, do repo
.\run.ps1 /help

# isolado, fora do repo
$t = Join-Path $env:TEMP "w1-venv"; Remove-Item -Recurse -Force $t -EA SilentlyContinue
.\.venv\Scripts\python.exe -m venv $t
& "$t\Scripts\python.exe" -m pip install -q (Get-ChildItem dist\*.whl | Select-Object -First 1).FullName
Push-Location $env:TEMP; & "$t\Scripts\mate.exe" /help; $code=$LASTEXITCODE; Pop-Location; "exit=$code"

# o shim não vai para o wheel
.\.venv\Scripts\python.exe -c "import zipfile,glob;print([n for n in zipfile.ZipFile(glob.glob('dist/*.whl')[0]).namelist() if n.startswith('core')])"
```

Critérios: `568 passed`; `/help` em ambos os modos; lista do wheel vazia para
`core*`; `git grep -c "from core" -- src` = 0.

Commit: `refactor(sdk): move núcleo para src/automate e adiciona shim core`

---

## 4. C2 — `paths.py` e config no state dir

### 4.1 `src/automate/paths.py`

```python
"""Caminhos do runtime: o pacote é read-only; o estado é do usuário."""

from __future__ import annotations

import os
import warnings
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "automate"
CONFIG_NAME = "automate.json"
LOCAL_SUFFIX = ".local.json"
_ENV_HOME = "AUTOMATE_HOME"
_ENV_CONFIG = "AUTOMATE_CONFIG"


def package_dir() -> Path:
    """Diretório do pacote (``.../automate``)."""
    return Path(__file__).resolve().parent


def app_dir() -> Path:
    """Pai do pacote (``src/`` em dev, ``site-packages`` instalado)."""
    return package_dir().parent


def state_dir() -> Path:
    """Estado do usuário; ``AUTOMATE_HOME`` vence (testes/CI)."""
    override = os.environ.get(_ENV_HOME)
    if override:
        return Path(override).expanduser()
    return Path(user_data_dir(APP_NAME, appauthor=False))


def ensure_state_dir() -> Path:
    path = state_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_file(explicit: str | os.PathLike | None = None) -> Path:
    """``--config`` → env → ``state_dir`` → (legado) ao lado do pacote."""
    if explicit:
        return Path(explicit)

    env = os.environ.get(_ENV_CONFIG)
    if env:
        return Path(env)

    user = state_dir() / CONFIG_NAME
    if user.exists():
        return user

    legacy = app_dir() / CONFIG_NAME
    if legacy.exists():
        warnings.warn(
            f"config junto ao pacote está obsoleto; mova para {user}",
            DeprecationWarning,
            stacklevel=3,
        )
        return legacy

    return user


def packs_store_dir() -> Path:
    """Pacotes de plugin instalados sem pip (W2)."""
    return state_dir() / "packs"


def pack_state_dir(name: str) -> Path:
    """Dados de um pack (knowledge, runs, logs)."""
    return state_dir() / "workspace" / name


def runtime_dir() -> Path:
    """Venv e marker das dependências do núcleo (W6)."""
    return state_dir() / "runtime"
```

### 4.2 Substituições

| Arquivo | Antes | Depois |
|---|---|---|
| `automate/packs/config.py:20,29` | `PROJECT_ROOT = Path(__file__).parents[2]`; `PROJECT_ROOT / DEFAULT_FILENAME` | `from automate import paths`; `config_path()` → `paths.config_file(path)`; remove `PROJECT_ROOT` |
| `automate/loader.py:11-18` | `PROJECT_ROOT` + `sys.path.insert` | `_package_path(package)` via `importlib.util.find_spec(...).submodule_search_locations[0]`; remove o hack de `sys.path` |
| `automate/mcp/runner.py` | `ROOT`/`PYTHON`/`CLI`/`CWD` por `__file__` (já tocado no C1) | `PYTHON` = `AUTOMATE_PYTHON` ou `sys.executable`; `cwd` padrão = cwd do processo; sem `ROOT` |

**Adiado para a W4 (não fazer agora):** `mapper_core/paths.py`, `rag_core/sources.py`
e `watcher_core/config.py` continuam package-relative. Os dois últimos já
funcionam por acaso (`dirname³` + `commands/...`); o mapper precisa da mudança
junto com `ops.py`/`install.ps1`, senão o `/mapper install` cria o venv num lugar
e o runtime procura em outro. Registrar como **W4-1**.

### 4.3 Testes

`tests/test_paths.py`:

```python
import os

from automate import paths


def test_home_sobrepoe_o_padrao(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    assert paths.state_dir() == tmp_path
    assert paths.pack_state_dir("mapper") == tmp_path / "workspace" / "mapper"


def test_config_precedencia(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTOMATE_CONFIG", raising=False)
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    assert paths.config_file() == tmp_path / "automate.json"

    explicit = tmp_path / "x.json"
    assert paths.config_file(str(explicit)) == explicit

    monkeypatch.setenv("AUTOMATE_CONFIG", str(explicit))
    assert paths.config_file() == explicit


def test_config_do_usuario_vence_o_legado(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTOMATE_CONFIG", raising=False)
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    user = tmp_path / "home" / "automate.json"
    user.write_text("{}", encoding="utf-8")

    assert paths.config_file() == user
```

Atualizar `tests/test_packs_config.py::test_repo_config_is_structure_only` para
continuar lendo o `automate.json` versionado na raiz (não é o default do app
agora; o teste é sobre o conteúdo do arquivo).

### 4.4 Verificação do C2

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
$env:AUTOMATE_HOME = Join-Path $env:TEMP "mate-home"
.\run.ps1 docker env list      # "nenhum ambiente configurado"
.\run.ps1 /help
Remove-Item Env:\AUTOMATE_HOME
```

Commit: `feat(paths): estado do usuário fora do pacote e config no state dir`

---

## 5. C3 — Superfície pública `automate.api`

`src/automate/api/__init__.py` (nomes reais conferidos no código atual):

```python
"""Superfície pública para packs. Estável dentro de ``API_VERSION``.

Só o que está aqui pode ser importado por um pack; o resto é interno.
"""

from automate.command import Command, CommandResult
from automate.packs.args import Action, ArgError, Args, Option
from automate.packs.helpers.proc import ps_launch, run_capture
from automate.packs.manifest import PackManifest, SubCommand
from automate.paths import pack_state_dir, state_dir
from automate.result_block import copy_to_clipboard, format_result, new_id
from automate.security.redact import redact_secrets, redact_source, redact_text
from automate.version import API_VERSION

__all__ = [
    "API_VERSION",
    "Action",
    "ArgError",
    "Args",
    "Command",
    "CommandResult",
    "Option",
    "PackManifest",
    "SubCommand",
    "copy_to_clipboard",
    "format_result",
    "new_id",
    "pack_state_dir",
    "ps_launch",
    "redact_secrets",
    "redact_source",
    "redact_text",
    "run_capture",
    "state_dir",
]
```

> `redact` **não** é um nome exportado hoje: as funções são `redact_text`,
> `redact_source`, `redact_secrets`. O plano principal (§4.1) fala em `redact`
> genericamente; vale o nome real.

`tests/test_api_surface.py`:

```python
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_api_exporta_o_contrato():
    from automate import api

    for name in api.__all__:
        assert getattr(api, name, None) is not None, name


def test_api_nao_puxa_deps_pesadas():
    code = (
        "import sys; import automate.api; "
        "heavy = [m for m in ('yaml', 'sqlglot', 'pyperclip') if m in sys.modules]; "
        "assert not heavy, heavy"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    subprocess.run([sys.executable, "-c", code], check=True, env=env, cwd=ROOT)
```

Commit: `feat(api): expõe superfície pública estável para packs`

---

## 6. C4 — Fechamento

1. `tests/test_no_legacy_imports.py`:

```python
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPORT = re.compile(r"^\s*(?:from|import)\s+core\b", re.M)


def test_nada_em_src_importa_core():
    offenders = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "src").rglob("*.py")
        if IMPORT.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders
```

2. `AGENTS.md`: trocar a seção de arquitetura (`core/` → `src/automate/`),
   atualizar os caminhos de módulos, o comando de execução
   (`python -m automate`), a nota do shim `core` (remover na W5) e a linha
   sobre `mate`/`automate` como entrypoints.
3. Remover `scripts/dev/rename_to_sdk.py`.
4. Atualizar o status em `docs/plano-distribuicao.md` (W0/W1 concluídas).
5. Smoke completo (dev + wheel isolado) e tag:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m build
git add -A
git commit -m "chore(w1): fecha SDK com src layout, paths e api pública"
git tag w1-sdk
```

---

## 7. Rollback

| Ponto | Como voltar |
|---|---|
| Antes de commitar C1 | `git checkout -- .; git clean -fd src core scripts/dev` (o `Move-Item` não é atômico — refaça do zero) |
| C1 commitado | `git revert <sha-c1>` — reverte renomeações inteiras; `git revert -m 1` não é necessário (não há merge) |
| C2/C3 | `git revert <sha>` isolado; C3 não depende de C2 |
| Dados locais | `.venv` do mapper: `/mapper install`; `workspace`/`vendor` movidos com `Move-Item` (reverter com o inverso) |

---

## 8. Riscos específicos da W1

| Risco | Mitigação |
|---|---|
| `core.autocrlf=true` + `write_text` (default) geraria diff CRLF em todos os arquivos | codemod escreve com `newline="\n"`; conferir `git diff --stat` (deve ser ~150 arquivos, não 250 com +/− iguais) |
| `python -m automate` do repo importando o `automate.py` raiz (shadowing) | o script da raiz é **apagado** no C1; não existe mais esse nome em `sys.path[0]` |
| `package-dir = {"" = "src"}` + `py-modules` da raiz = módulo não encontrado | `py-modules` sai do pyproject; shims de dev não são empacotados |
| `.gitignore` ancorado em `commands/` deixa de ignorar `src/commands/.../workspace` | padrões `**/mapper/workspace/` etc. no C1 (§3.6) |
| Wheel levando 179 MB de venv | `namespaces = false` + excludes + teste `test_packaging` (já existe) |
| `mcp_server.py` raiz é comando do OpenCode do usuário | fica na raiz como shim; não mover nem renomear |
| `hooks.py`/`runner.py` gerando caminho de script inexistente | trocar por `-m automate` no C1 (§3.2) |
| Testes que importam `tui_app` | codemod + `pytest pythonpath = ["src"]` |

---

## 9. Checklist de saída da W1

- [ ] `python -m auto-mate /help` de um diretório fora do repo
- [ ] `mate.exe /help` do wheel instalado em venv limpo
- [ ] `git grep -nE "^\s*(from|import)\s+core\b" -- src` vazio
- [ ] wheel sem `core/`, sem `.venv`, sem `vendor/`, com 16 arquivos de fixture
- [ ] `core.packs.manifest is automate.packs.manifest`
- [ ] `AUTOMATE_HOME` isolando config/estado em teste
- [ ] `automate.api` importável sem PyYAML/sqlglot/pyperclip
- [ ] `mcp_server.py` raiz ainda funciona (`python mcp_server.py --selftest`)
- [ ] 568+ testes verdes e tag `w1-sdk`
