"""Skins embutidas, skins do usuário e opções da TUI."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from automate.cli import run as cli_run
from automate.cli.app import MyCLIApp
from automate.cli.log import WrappingRichLog
from automate.cli.skins import SkinError, banner, list_skins, load_skin


class _Registry:
    def all(self):
        return {"/echo": SimpleNamespace(description="Ecoa")}

    def get(self, name):
        return self.all().get(name)


class _Executor:
    def __init__(self):
        self.registry = _Registry()
        self.last_result = (True, None)


def test_builtin_skins_exist():
    skins = {skin.id: skin for skin in list_skins()}
    assert "auto-mate" in skins
    assert "crivonansky" in skins
    assert skins["crivonansky"].title == "Crivonansky"
    assert "🚬╱" in skins["crivonansky"].art


def test_default_skin_is_auto_mate():
    skin = load_skin()
    assert skin.id == "auto-mate"
    assert skin.title == "Auto-Mate"
    assert "╭─────╮" in skin.art


def test_config_skin_is_used(tmp_path, monkeypatch):
    config = tmp_path / "automate.json"
    config.write_text(json.dumps({"ui": {"skin": "crivonansky"}}), encoding="utf-8")
    monkeypatch.setenv("AUTOMATE_CONFIG", str(config))
    monkeypatch.delenv("AUTOMATE_SKIN", raising=False)

    skin = load_skin()
    assert skin.id == "crivonansky"
    assert skin.title == "Crivonansky"


def test_local_config_skin_overrides_base(tmp_path, monkeypatch):
    config = tmp_path / "automate.json"
    config.write_text(json.dumps({"ui": {"skin": "auto-mate"}}), encoding="utf-8")
    (tmp_path / "automate.local.json").write_text(
        json.dumps({"ui": {"skin": "crivonansky"}}), encoding="utf-8"
    )
    monkeypatch.setenv("AUTOMATE_CONFIG", str(config))
    monkeypatch.delenv("AUTOMATE_SKIN", raising=False)

    assert load_skin().id == "crivonansky"


def test_local_config_skin_is_used_without_base_file(tmp_path, monkeypatch):
    config = tmp_path / "automate.json"
    (tmp_path / "automate.local.json").write_text(
        json.dumps({"ui": {"skin": "crivonansky"}}), encoding="utf-8"
    )
    monkeypatch.setenv("AUTOMATE_CONFIG", str(config))
    monkeypatch.delenv("AUTOMATE_SKIN", raising=False)

    assert load_skin().id == "crivonansky"


def test_config_skin_loses_to_flag_and_env(tmp_path, monkeypatch):
    config = tmp_path / "automate.json"
    config.write_text(json.dumps({"ui": {"skin": "crivonansky"}}), encoding="utf-8")
    monkeypatch.setenv("AUTOMATE_CONFIG", str(config))

    monkeypatch.delenv("AUTOMATE_SKIN", raising=False)
    assert load_skin("auto-mate").id == "auto-mate"

    monkeypatch.setenv("AUTOMATE_SKIN", "auto-mate")
    assert load_skin().id == "auto-mate"


def test_invalid_or_empty_config_skin_falls_back(tmp_path, monkeypatch):
    config = tmp_path / "automate.json"
    config.write_text(json.dumps({"ui": {"skin": "  "}}), encoding="utf-8")
    monkeypatch.setenv("AUTOMATE_CONFIG", str(config))
    monkeypatch.delenv("AUTOMATE_SKIN", raising=False)
    assert load_skin().id == "auto-mate"

    config.write_text(json.dumps({"ui": {}}), encoding="utf-8")
    assert load_skin().id == "auto-mate"


def test_custom_skin_dir(tmp_path):
    custom = {
        "id": "minha",
        "title": "Minha CLI",
        "welcome": "bem-vindo",
        "art": "ARTE",
        "compact_art": "MINI",
    }
    (tmp_path / "minha.json").write_text(json.dumps(custom), encoding="utf-8")
    skin = load_skin("minha", extra_dirs=[str(tmp_path)])
    assert skin.title == "Minha CLI"
    assert skin.compact_art == "MINI"


def test_custom_skin_overrides_builtin(tmp_path):
    custom = {
        "id": "crivonansky",
        "title": "Crivonansky Custom",
        "art": "NOVA",
    }
    (tmp_path / "crivonansky").mkdir()
    (tmp_path / "crivonansky" / "skin.json").write_text(
        json.dumps(custom), encoding="utf-8"
    )
    skin = load_skin("crivonansky", extra_dirs=[str(tmp_path)])
    assert skin.title == "Crivonansky Custom"
    assert skin.compact_art == "NOVA"


def test_invalid_skin_reports_error(tmp_path):
    (tmp_path / "quebrada.json").write_text('{"title": "x"}', encoding="utf-8")
    with pytest.raises(SkinError, match="art"):
        load_skin("quebrada", extra_dirs=[str(tmp_path)])


def test_unknown_skin_lists_available(tmp_path):
    with pytest.raises(SkinError, match="desconhecida"):
        load_skin("nao-existe", extra_dirs=[str(tmp_path)])


def test_banner_uses_compact_art():
    skin = load_skin("crivonansky")
    compact = banner(skin, compact=True).plain
    broad = banner(skin, compact=False).plain
    assert "Crivonansky" in compact
    assert "🚬╱┃╲" in compact
    assert "┏━╸" in broad


def test_extract_ui_options():
    rest, skin, dirs, list_only = cli_run._extract_ui_options(
        ["--skin", "crivonansky", "--skin-dir", "x", "/help"]
    )
    assert rest == ["/help"]
    assert skin == "crivonansky"
    assert dirs == ["x"]
    assert list_only is False


def test_print_skins(tmp_path, capsys):
    code = cli_run._print_skins([str(tmp_path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "auto-mate" in out
    assert "crivonansky" in out


def test_tui_uses_crivonansky_title_and_art(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HISTORY", str(tmp_path / "history.json"))
    app = MyCLIApp(_Executor(), skin=load_skin("crivonansky"))

    async def scenario():
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            title = app.query_one("#app-title")
            log = app.query_one("#output", WrappingRichLog)
            text = "\n".join(line.text for line in log.lines)
            assert str(title.render()) == "Crivonansky"
            assert "🚬╱" in text

    asyncio.run(scenario())
