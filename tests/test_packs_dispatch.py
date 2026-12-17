"""Despacho dos packs: ``/<pack> <sub>``."""

import sys
import types

import pytest

from automate.packs.args import Action, Option
from automate.packs.dispatch import PackCommand
from automate.packs.manifest import PackManifest, SubCommand


@pytest.fixture
def calls(monkeypatch):
    """Registra os handlers em um módulo falso (import lazy)."""
    recorded: list[tuple[str, list[str]]] = []
    module = types.ModuleType("fake_pack_handlers")

    def run(pack, parsed):
        recorded.append((pack.name, list(parsed.raw)))
        return True, {"action": parsed.action, "values": dict(parsed)}

    def fail(pack, parsed):
        recorded.append((pack.name, list(parsed.raw)))
        return False, {"error": "falhou"}

    def silent(pack, parsed):
        recorded.append((pack.name, list(parsed.raw)))
        return None

    def raw(pack, argv):
        recorded.append((pack.name, list(argv)))
        return True, {"raw": list(argv)}

    module.run = run
    module.fail = fail
    module.silent = silent
    module.raw = raw
    monkeypatch.setitem(sys.modules, "fake_pack_handlers", module)
    return recorded


def _manifest(**overrides):
    data = dict(
        COMMAND="docker",
        DESCRIPTION="Ambientes e containers",
        SUBS={
            "env": SubCommand(
                "",
                "fake_pack_handlers:run",
                actions=(Action("start", options=(Option("env", required=True),)),),
            ),
            "exec": SubCommand(
                "",
                "fake_pack_handlers:run",
                options=(Option("command"),),
            ),
            "fail": SubCommand(
                "",
                "fake_pack_handlers:fail",
                actions=(Action("go"),),
                default_action="go",
            ),
            "silent": SubCommand(
                "",
                "fake_pack_handlers:silent",
                actions=(Action("go"),),
                default_action="go",
            ),
        },
    )
    data.update(overrides)
    return PackManifest(**data)


def test_dispatches_subcommand_to_the_lazy_handler(calls):
    command = PackCommand(_manifest())

    ok, data = command.execute(["env", "start", "--env", "php5"])

    assert ok is True
    assert data == {"action": "start", "values": {"env": "php5"}}
    assert calls == [("docker", ["start", "--env", "php5"])]


def test_handler_is_not_imported_at_registration(capsys):
    manifest = PackManifest(
        COMMAND="docker",
        DESCRIPTION="x",
        SUBS={
            "env": SubCommand(
                "",
                "modulo_que_nao_existe_xyz:run",
                actions=(Action("start"),),
            )
        },
    )
    # Construir o comando (e pedir help) não pode importar o handler.
    command = PackCommand(manifest)
    ok, _ = command.execute(["--help"])

    assert ok is True
    assert "/docker env start" in capsys.readouterr().out


def test_no_args_prints_usage_and_fails(capsys):
    command = PackCommand(_manifest())

    ok, data = command.execute([])

    assert ok is False
    assert data["error"] == "informe um subcomando"
    assert data["subcommands"] == ["env", "exec", "fail", "silent"]
    assert "Uso:" in capsys.readouterr().out


def test_unknown_subcommand_fails_with_the_usage():
    command = PackCommand(_manifest())

    ok, data = command.execute(["nope"])

    assert ok is False
    assert "subcomando desconhecido: nope" in data["error"]
    assert "env" in data["subcommands"]


def test_top_level_help_lists_subs(capsys):
    command = PackCommand(_manifest())

    ok, data = command.execute(["--help"])

    out = capsys.readouterr().out
    assert ok is True and data == {"help": True}
    assert "/docker env start --env <valor>" in out
    assert "/docker exec [--command <valor>]" in out


def test_subcommand_help_does_not_run_the_handler(calls, capsys):
    command = PackCommand(_manifest())

    ok, data = command.execute(["env", "--help"])

    out = capsys.readouterr().out
    assert ok is True and data == {"help": True}
    assert "/docker env start --env <valor>" in out
    assert calls == []


def test_subcommand_help_shows_default_action(capsys):
    command = PackCommand(_manifest())

    ok, _ = command.execute(["fail", "--help"])

    out = capsys.readouterr().out
    assert ok is True
    assert "/docker fail" in out
    assert "padrão: go" in out


def test_usage_override_with_brackets_is_escaped(capsys):
    manifest = PackManifest(
        COMMAND="x",
        DESCRIPTION="x",
        SUBS={
            "run": SubCommand(
                "[argumentos]",
                "fake_pack_handlers:raw",
                passthrough=True,
            )
        },
    )
    command = PackCommand(manifest)

    ok, _ = command.execute(["run", "--help"])

    out = capsys.readouterr().out
    assert ok is True
    assert r"/x run \[argumentos]" in out


def test_handler_result_is_forwarded(calls):
    command = PackCommand(_manifest())

    ok, data = command.execute(["fail"])

    assert ok is False and data == {"error": "falhou"}


def test_handler_returning_none_is_normalized(calls):
    command = PackCommand(_manifest())

    ok, data = command.execute(["silent"])

    assert ok is True and data is None


def test_platform_mismatch_blocks_before_the_handler(calls, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "linux")
    command = PackCommand(_manifest(PLATFORM="win32"))

    ok, data = command.execute(["env"])

    assert ok is False
    assert "win32" in data["error"]
    assert calls == []
    assert "exige a plataforma" in capsys.readouterr().out


def test_manifest_rejects_pack_without_subcommands():
    with pytest.raises(ValueError, match="nenhum subcomando"):
        _manifest(SUBS={})


def test_manifest_rejects_subcommand_without_schema():
    with pytest.raises(ValueError, match="sem schema"):
        SubCommand("<antigo>", "fake_pack_handlers:run")


def _passthrough_manifest():
    return PackManifest(
        COMMAND="mapper",
        DESCRIPTION="x",
        SUBS={
            "run": SubCommand(
                "<tarefa> [--chave valor ...]",
                "fake_pack_handlers:raw",
                description="Executa uma tarefa",
                passthrough=True,
            )
        },
    )


def test_passthrough_receives_raw_argv(calls):
    command = PackCommand(_passthrough_manifest())

    ok, data = command.execute(["run", "code:search", "--pattern", "foo"])

    assert ok is True
    assert data == {"raw": ["code:search", "--pattern", "foo"]}
    assert calls == [("mapper", ["code:search", "--pattern", "foo"])]


def test_passthrough_help_uses_the_free_usage(capsys):
    command = PackCommand(_passthrough_manifest())

    ok, data = command.execute(["run", "--help"])

    out = capsys.readouterr().out
    assert ok is True and data == {"help": True}
    assert "/mapper run <tarefa> [--chave valor ...]" in out
    assert "Executa uma tarefa" in out


def test_accepts_host_flags_requires_passthrough():
    with pytest.raises(ValueError, match="accepts_host_flags"):
        SubCommand(
            "",
            "fake_pack_handlers:run",
            options=(Option("x"),),
            accepts_host_flags=True,
        )


def test_accepts_host_flags_controls_passthrough_support():
    from automate.mcp import catalog

    spec = SubCommand(
        "<x>", "fake_pack_handlers:raw", passthrough=True, accepts_host_flags=True
    )
    manifest = PackManifest(
        COMMAND="x", DESCRIPTION="x", SUBS={"run": spec}
    )
    assert catalog.supports(manifest, "run", "yes") is True
    assert catalog.supports(manifest, "run", "no-clipboard") is True
    plain = PackManifest(
        COMMAND="y",
        DESCRIPTION="y",
        SUBS={"run": SubCommand("<x>", "fake_pack_handlers:raw", passthrough=True)},
    )
    assert catalog.supports(plain, "run", "yes") is False
    assert catalog.supports(plain, "run", "no-clipboard") is False


def test_passthrough_requires_usage():
    with pytest.raises(ValueError, match="exige usage"):
        SubCommand("", "fake_pack_handlers:raw", passthrough=True)


def test_passthrough_rejects_options_and_actions():
    with pytest.raises(ValueError, match="não combina"):
        SubCommand(
            "<x>",
            "fake_pack_handlers:raw",
            options=(Option("x"),),
            passthrough=True,
        )


def test_subcommand_load_rejects_malformed_target():
    with pytest.raises(ValueError, match="target inválido"):
        SubCommand("", "sem_ponto_e_sem_attr", options=(Option("x"),)).load()
