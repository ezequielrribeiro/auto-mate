"""Testes da TUI: quebra de linha, reflow, busca, histórico e status."""

import asyncio
import json
import os
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from textual.geometry import Offset
from textual.selection import Selection
from textual.style import Style

from automate.cli.app import ConfirmScreen, MyCLIApp
from automate.cli.log import WrappingRichLog
from automate.cli.skins import load_skin


class FakeRegistry:
    def __init__(self):
        self._commands = {
            "/echo": SimpleNamespace(description="Ecoa o texto"),
            "/fail": SimpleNamespace(description="Sempre falha"),
        }

    def all(self):
        return self._commands

    def get(self, name):
        return self._commands.get(name)


class FakeExecutor:
    def __init__(self):
        self.registry = FakeRegistry()
        self.last_result = (True, None)

    def execute(self, command):
        if command.startswith("/fail"):
            self.last_result = (False, {"error": "falha proposital"})
            return "[red]falhou[/red]"
        self.last_result = (True, None)
        return "ok"


def make_app(tmp_path, monkeypatch, skin=None):
    monkeypatch.setenv("AUTOMATE_HISTORY", str(tmp_path / "history.json"))
    monkeypatch.setenv("AUTOMATE_OUTPUT_DIR", str(tmp_path / "out"))
    return MyCLIApp(FakeExecutor(), skin=load_skin(skin) if skin else None)


def log_content_offset(log):
    """Offset do canto do conteúdo do log, relativo ao widget (borda inclusa)."""
    return (
        log.content_region.x - log.region.x,
        log.content_region.y - log.region.y,
    )


def test_output_wraps_and_reflows(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(40, 20)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.write("x" * 200 + " " + "[red]" + "y" * 200 + "[/red]")
            await pilot.pause()

            region = log.scrollable_content_region.width
            assert region > 0
            assert max(len(line.text) for line in log.lines) <= region

            before = len(log.lines)
            await pilot.resize_terminal(100, 20)
            await pilot.pause(0.3)

            region = log.scrollable_content_region.width
            assert max(len(line.text) for line in log.lines) <= region
            assert len(log.lines) < before

    asyncio.run(scenario())


def test_progress_preserves_literal_task_prefix(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(40, 20)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            # executa numa thread como o worker real, sem bloquear o event loop
            # (``call_from_thread`` espera o loop processar a mensagem).
            await asyncio.to_thread(app._write_progress, "[db:links] 10/20")
            await pilot.pause()

            text = "\n".join(line.text for line in log.lines)
            assert "[db:links]" in text
            exported = log.export_text()
            assert "digite /help" in exported
            assert exported.endswith("[db:links] 10/20")

    asyncio.run(scenario())


def test_search_highlights_without_losing_content(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.write("alpha beta")
            log.write("gama beta")
            await pilot.pause()

            assert log.set_search("beta") == 2
            found = log.find_next()
            assert found is not None
            assert "beta" in log.lines[found].text

            assert log.set_search("") == 0
            text = "\n".join(line.text for line in log.lines)
            assert "alpha beta" in text

    asyncio.run(scenario())


def test_toggle_wrap_and_clear(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(40, 20)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.write("x" * 120)
            await pilot.pause()
            wrapped_lines = len(log.lines)

            await pilot.press("f4")
            await pilot.pause()
            assert log.wrapping is False
            assert len(log.lines) <= wrapped_lines

            await pilot.press("f4")
            await pilot.pause()
            assert log.wrapping is True

            await pilot.press("ctrl+l")
            await pilot.pause()
            assert log.lines == []
            assert log._history == []

    asyncio.run(scenario())


def test_dropdown_tab_completion_and_single_enter(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            app.input.text = "/ec"
            await pilot.pause()
            assert app.dropdown.display is True

            await pilot.press("tab")
            await pilot.pause()
            assert app.input.text == "/echo"
            assert app.dropdown.display is False

            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()

            log = app.query_one("#output", WrappingRichLog)
            text = "\n".join(line.text for line in log.lines)
            assert "> /echo" in text
            assert "ok" in text

    asyncio.run(scenario())


def test_malformed_markup_falls_back_to_literal_text(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(60, 20)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.write("[/red] saída crua do comando")
            await pilot.pause()
            text = "\n".join(line.text for line in log.lines)
            assert "[/red] saída crua do comando" in text

    asyncio.run(scenario())


def test_history_navigation_does_not_open_dropdown(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            app.command_history = ["/echo --x", "/fail"]
            app.history_index = -1

            app._history_prev()
            await pilot.pause()
            assert app.input.text == "/fail"
            assert app.dropdown.display is False

            app._history_prev()
            await pilot.pause()
            assert app.input.text == "/echo --x"
            assert app.dropdown.display is False

    asyncio.run(scenario())


def test_history_navigation_starts_at_last_command(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            for command in ("/echo A", "/echo B", "/echo C"):
                app.input.text = command
                await pilot.press("enter")
                await app.workers.wait_for_complete()
                await pilot.pause()

            app.input.text = "/echo rascunho"
            await pilot.pause()

            await pilot.press("up")
            await pilot.pause()
            # Do último comando digitado para o primeiro.
            assert app.input.text == "/echo C"

            for expected in ("/echo B", "/echo A", "/echo A"):
                await pilot.press("up")
                await pilot.pause()
                assert app.input.text == expected

            # Ao descer além do mais recente, o rascunho é restaurado.
            for expected in ("/echo B", "/echo C", "/echo rascunho"):
                await pilot.press("down")
                await pilot.pause()
                assert app.input.text == expected

    asyncio.run(scenario())


def test_history_restarts_at_newest_after_recalled_command(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            for command in ("/echo A", "/echo B", "/echo C"):
                app.input.text = command
                await pilot.press("enter")
                await app.workers.wait_for_complete()
                await pilot.pause()

            # Recupera B (dois ↑) e executa de novo.
            await pilot.press("up")
            await pilot.press("up")
            await pilot.pause()
            assert app.input.text == "/echo B"

            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()

            # O próximo ↑ deve mostrar o comando recém-digitado, não o anterior.
            await pilot.press("up")
            await pilot.pause()
            assert app.input.text == "/echo B"

            await pilot.press("up")
            await pilot.pause()
            assert app.input.text == "/echo C"

    asyncio.run(scenario())


def test_command_bar_wraps_long_input(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(40, 20)) as pilot:
            container = app.query_one("#input-container")
            initial_height = container.region.height

            app.input.text = "/echo " + "x" * 200
            await pilot.pause()
            await pilot.pause()

            assert app.input.soft_wrap is True
            assert app.input.wrapped_document.height > 1
            assert container.region.height > initial_height

            app.input.text = "/echo"
            await pilot.pause()
            await pilot.pause()
            assert container.region.height == initial_height

    asyncio.run(scenario())


def test_banner_is_written_on_startup(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            log = app.query_one("#output", WrappingRichLog)
            text = "\n".join(line.text for line in log.lines)
            assert "╭─────╮" in text
            assert "█▀█" in text
            assert "digite /help" in text
            assert app.focused is app.input

    asyncio.run(scenario())


def test_banner_is_cleared_with_output(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            await pilot.pause()
            log = app.query_one("#output", WrappingRichLog)
            assert "╭─────╮" in "\n".join(l.text for l in log.lines)

            await pilot.press("ctrl+l")
            await pilot.pause()
            assert log.lines == []

    asyncio.run(scenario())


def test_banner_uses_compact_art_on_narrow_terminal(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(50, 20)) as pilot:
            await pilot.pause()
            log = app.query_one("#output", WrappingRichLog)
            text = "\n".join(line.text for line in log.lines)
            assert "╭─────╮" in text
            assert "Auto-Mate" in text
            assert "digite /help" in text
            assert "█▀█" not in text

    asyncio.run(scenario())


def test_history_is_persisted(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    history_file = tmp_path / "history.json"

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            app.input.text = "/echo"
            await pilot.press("enter")  # comando completo executa direto
            await app.workers.wait_for_complete()
            await pilot.pause()

        assert app.command_history == ["/echo"]
        assert json.loads(history_file.read_text(encoding="utf-8")) == ["/echo"]

    asyncio.run(scenario())


def test_status_reports_success_and_failure(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            await pilot.pause()
            app._start_spinner("/echo")
            app._tick_spinner()
            assert "executando" in str(app.status_label.render())

            app._finish_command("/echo", "ok", True, 0.4)
            assert "✔" in str(app.status_label.render())

            app._finish_command("/fail", "", False, 0.4)
            assert "falhou" in str(app.status_label.render())

    asyncio.run(scenario())


def test_save_output_writes_plain_text(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 20)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.write("[cyan]> /help[/cyan]")
            log.write("Comandos disponíveis")
            await pilot.pause()

            app.action_save_output()
            files = list((tmp_path / "out").glob("automate-output-*.txt"))
            assert len(files) == 1
            content = files[0].read_text(encoding="utf-8")
            assert "> /help" in content
            assert "Comandos disponíveis" in content

    asyncio.run(scenario())


def test_drag_selects_and_ctrl_c_copies_output(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 24)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.clear()
            log.write("alpha beta")
            log.write("gama delta")
            await pilot.pause()

            ox, oy = log_content_offset(log)
            await pilot.mouse_down(log, offset=(ox + 2, oy))
            await pilot.mouse_up(log, offset=(ox + 3, oy + 1))
            await pilot.pause()

            assert app.screen.get_selected_text() == "pha beta\ngama"
            # Arrastar para selecionar não rouba o foco da barra de comando.
            assert app.focused is app.input

            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.clipboard == "pha beta\ngama"
            assert app.focused is app.input

    asyncio.run(scenario())


def test_select_all_copies_entire_output(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 24)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.clear()
            log.write("primeira linha")
            log.write("segunda linha")
            await pilot.pause()

            log.text_select_all()
            await pilot.pause()

            expected = "primeira linha\nsegunda linha"
            assert app.screen.get_selected_text() == expected

            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.clipboard == expected

    asyncio.run(scenario())


def test_double_click_selects_whole_output(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 24)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.clear()
            log.write("primeira linha")
            log.write("segunda linha")
            await pilot.pause()

            ox, oy = log_content_offset(log)
            await pilot.double_click(log, offset=(ox, oy))
            await pilot.pause()

            assert app.screen.get_selected_text() == (
                "primeira linha\nsegunda linha"
            )
            assert app.focused is app.input

    asyncio.run(scenario())


def test_get_selection_extracts_rendered_lines(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 24)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.clear()
            log.write("012345")
            log.write("abcdef")
            await pilot.pause()

            text, ending = log.get_selection(
                Selection(Offset(1, 0), Offset(3, 1))
            )
            assert text == "12345\nabc"
            assert ending == "\n"

            all_text, _ = log.get_selection(Selection(None, None))
            assert all_text == "012345\nabcdef"

    asyncio.run(scenario())


def test_selection_publishes_offsets_and_highlights(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(80, 24)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.clear()
            log.write("alpha beta")
            await pilot.pause()

            plain = log.render_line(0)
            assert next(iter(plain)).style.meta["offset"] == (0, 0)

            ox, oy = log_content_offset(log)
            await pilot.mouse_down(log, offset=(ox + 2, oy))
            await pilot.mouse_up(log, offset=(ox + 5, oy))
            await pilot.pause()

            style = Style.from_styles(
                app.screen.get_component_styles("screen--selection")
            ).rich_style
            selected = log.render_line(0)
            assert any(
                segment.style is not None
                and segment.style.bgcolor == style.bgcolor
                for segment in selected
            )
            # O destaque não apaga os offsets usados pela seleção.
            assert next(iter(selected)).style.meta["offset"] == (0, 0)

    asyncio.run(scenario())


def test_reflow_clears_stale_selection(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(50, 24)) as pilot:
            log = app.query_one("#output", WrappingRichLog)
            log.clear()
            log.write("x" * 120)
            await pilot.pause()

            log.text_select_all()
            await pilot.pause()
            assert app.screen.get_selected_text()

            await pilot.resize_terminal(100, 24)
            await pilot.pause(0.4)
            assert app.screen.get_selected_text() is None
            assert app.screen.selections == {}

    asyncio.run(scenario())


def test_header_becomes_compact_on_narrow_terminals(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)

    async def scenario():
        async with app.run_test(size=(100, 20)) as pilot:
            assert app.header.has_class("compact") is False
            await pilot.resize_terminal(50, 20)
            await pilot.pause()
            assert app.header.has_class("compact") is True
            await pilot.resize_terminal(100, 20)
            await pilot.pause()
            assert app.header.has_class("compact") is False

    asyncio.run(scenario())


class ConfirmExecutor:
    """Executor que passa pela confirmação global do mapper."""

    def __init__(self):
        self.registry = FakeRegistry()
        self.last_result = (True, None)

    def execute(self, command):
        from automate.packs.confirm import get_confirm_handler

        handler = get_confirm_handler()
        if handler is None:
            self.last_result = (False, {"error": "sem handler"})
            return "sem handler"
        answer = handler("clean:artifacts", {"scope": "all"}, "- knowledge/skeleton")
        self.last_result = (answer, None)
        return "confirmado" if answer else "cancelado"


def test_mapper_confirmation_yes(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HISTORY", str(tmp_path / "history.json"))
    monkeypatch.setenv("AUTOMATE_OUTPUT_DIR", str(tmp_path / "out"))
    executor = ConfirmExecutor()
    app = MyCLIApp(executor)

    async def scenario():
        async with app.run_test(size=(100, 30)) as pilot:
            app.input.text = "/mapper clean-artifacts"
            await pilot.press("enter")
            await pilot.pause()

            assert isinstance(app.screen, ConfirmScreen)
            await pilot.press("y")
            await pilot.pause()

            assert executor.last_result[0] is True

    asyncio.run(scenario())


def test_mapper_confirmation_no(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HISTORY", str(tmp_path / "history.json"))
    monkeypatch.setenv("AUTOMATE_OUTPUT_DIR", str(tmp_path / "out"))
    executor = ConfirmExecutor()
    app = MyCLIApp(executor)

    async def scenario():
        async with app.run_test(size=(100, 30)) as pilot:
            app.input.text = "/mapper clean-artifacts"
            await pilot.press("enter")
            await pilot.pause()

            assert isinstance(app.screen, ConfirmScreen)
            await pilot.press("n")
            await pilot.pause()

            assert executor.last_result[0] is False

    asyncio.run(scenario())
