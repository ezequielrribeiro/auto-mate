import importlib.util
import sys
from pathlib import Path

from automate.run.api import clear_registry, get_registry, set_executor
from automate.run.context import get_active_context

_RUNFILE_NAME = "runfile.py"
_LOCAL_NAME = "runfile.local.py"


def find_runfile(start: str | Path | None = None, name: str = _RUNFILE_NAME) -> Path | None:
    """Procura ``runfile.py`` a partir de ``start`` subindo diretórios."""
    current = Path(start or Path.cwd()).resolve()
    if current.is_file():
        return current
    for directory in (current, *current.parents):
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def load_runfile(executor, path: str | Path | None = None, *, reset: bool = True) -> bool:
    """Carrega ``runfile.py`` (e o overlay local) no registry global."""
    if path is None:
        runfile_path = find_runfile()
    else:
        candidate = Path(path)
        if candidate.is_dir():
            candidate = candidate / _RUNFILE_NAME
        runfile_path = candidate if candidate.is_absolute() else (Path.cwd() / candidate)

    if runfile_path is None or not runfile_path.is_file():
        return False

    set_executor(executor)
    if reset and get_active_context() is None:
        clear_registry()

    if not _exec_file(runfile_path):
        return False

    local = runfile_path.with_name(_LOCAL_NAME)
    if local.is_file():
        # O overlay é opcional: um erro nele não invalida o runfile principal.
        _exec_file(local, required=False)

    from automate.run.task_plugins import load_task_plugins

    load_task_plugins(get_registry())

    return True


def _exec_file(path: Path, *, required: bool = True) -> bool:
    spec = importlib.util.spec_from_file_location("runfile_module", str(path))
    if spec is None or spec.loader is None:
        if required:
            print(f"[red]Nao foi possivel carregar {path.name}[/red]")
        return False

    module = importlib.util.module_from_spec(spec)
    sys.modules["runfile_module"] = module

    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - reportar e devolver falha
        if required:
            print(f"[red]Erro ao executar {path.name}: {exc}[/red]")
        else:
            print(f"[yellow]{path.name}: {exc}[/yellow]")
        return False
    return True
