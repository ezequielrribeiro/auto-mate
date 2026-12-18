from automate.parser import CommandParser
import contextlib
import io
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from pathlib import Path

_ENV_LOCK = threading.RLock()


class CommandExecutor:
    def __init__(self, registry):
        self.registry = registry
        self.last_result = (True, None)
        self._local = threading.local()

    def _set_result(self, result) -> None:
        """Grava ``last_result``; worker abandonado após timeout é ignorado."""
        abandoned = getattr(self._local, "abandoned", None)
        if abandoned is not None and abandoned.is_set():
            return
        self.last_result = result

    def execute(self, input_line: str):
        name, args = CommandParser.parse(input_line)
        return self._execute(name, args)

    def execute_with_options(
        self,
        input_line: str,
        *,
        cwd=None,
        env: dict[str, str] | None = None,
        timeout: float | None = None,
    ):
        """Executa uma linha com cwd/env/timeout (usado por ``cmd()``)."""
        name, args = CommandParser.parse(input_line)
        abandoned = threading.Event()

        def run():
            self._local.abandoned = abandoned
            try:
                with _working_directory(cwd), _environment(env):
                    return self._execute(name, args)
            finally:
                self._local.abandoned = None

        if not timeout or timeout <= 0:
            return run()

        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="automate-cmd")
        future = pool.submit(run)
        try:
            result = future.result(timeout=timeout)
        except FuturesTimeoutError:
            # O worker pode continuar vivo: marca para não sobrescrever
            # `last_result` depois e libera o pool sem esperar.
            abandoned.set()
            future.cancel()
            pool.shutdown(wait=False, cancel_futures=True)
            self._set_result((False, {"error": f"timeout após {timeout:g}s"}))
            return f"[red]Comando excedeu {timeout:g}s[/red]"
        except Exception:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
        pool.shutdown(wait=True)
        return result

    def execute_args(self, argv: list[str]):
        """Executa a partir de uma lista de argumentos, sem passar por shlex.

        Preserva caminhos do Windows (barras invertidas) e é usado pelo modo
        não interativo.
        """
        if not argv:
            self._set_result((False, {"error": "comando vazio"}))
            return ""

        name = argv[0]
        if not name.startswith("/"):
            name = f"/{name}"
        return self._execute(name, argv[1:])

    def _execute(self, name: str, args: list[str]):
        if not name:
            self._set_result((False, {"error": "comando vazio"}))
            return ""

        command = self.registry.get(name)

        if not command:
            self._set_result((False, {"error": "comando não encontrado"}))
            return "[red]Comando não encontrado[/red]"

        if not getattr(command, "owns_help", False) and any(
            arg in ("--help", "-h") for arg in args
        ):
            self._set_result((True, {"help": True}))
            return command.get_usage()

        buffer = io.StringIO()

        try:
            with contextlib.redirect_stdout(buffer):
                result = command.execute(args)
        except Exception as e:
            self._set_result((False, {"error": str(e)}))
            printed = buffer.getvalue().strip()
            if printed:
                return printed + f"\n[red]Erro: {e}[/red]"
            return f"[red]Erro ao executar comando: {e}[/red]"

        if result is None:
            result = (True, None)

        self._set_result(result)

        return buffer.getvalue().strip()


@contextlib.contextmanager
def _working_directory(path):
    if path is None:
        yield
        return
    target = Path(path)
    with _ENV_LOCK:
        previous = Path.cwd()
        os.chdir(target)
        try:
            yield
        finally:
            os.chdir(previous)


@contextlib.contextmanager
def _environment(env):
    if not env:
        yield
        return
    with _ENV_LOCK:
        previous = {key: os.environ.get(key) for key in env}
        os.environ.update({str(key): str(value) for key, value in env.items()})
        try:
            yield
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
