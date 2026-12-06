"""Parsing declarativo dos packs: ``core/packs/args.py``."""

import sys
import types

import pytest

from automate.packs.args import (
    INVALID_ACTION,
    INVALID_VALUE,
    MISSING_REQUIRED,
    MISSING_VALUE,
    UNEXPECTED_ARGUMENT,
    UNKNOWN_OPTION,
    Action,
    ArgError,
    Args,
    Option,
    parse,
    usage_line,
    usage_lines,
)
from automate.packs.dispatch import PackCommand
from automate.packs.manifest import PackManifest, SubCommand


def _spec(**kwargs):
    data = dict(
        usage="",
        target="fake_args_handlers:run",
        description="",
        options=(),
        actions=(),
    )
    data.update(kwargs)
    return SubCommand(**data)


def _error(spec, argv):
    with pytest.raises(ArgError) as info:
        parse(spec, argv)
    return info.value


# ------------------------------------------------------------------ opções


def test_required_default_and_kebab_case():
    spec = _spec(
        options=(
            Option("root-dir", required=True, metavar="dir"),
            Option("lines", type="int", default=100),
        )
    )

    parsed = parse(spec, ["--root-dir", "C:\\projetos\\x"])

    assert isinstance(parsed, Args)
    assert parsed["root_dir"] == "C:\\projetos\\x"
    assert parsed["lines"] == 100
    assert parsed.raw == ["--root-dir", "C:\\projetos\\x"]


def test_equals_and_separated_forms_are_equivalent():
    spec = _spec(options=(Option("command"),))

    assert parse(spec, ["--command=git status"])["command"] == "git status"
    assert parse(spec, ["--command", "git status"])["command"] == "git status"


def test_value_starting_with_dashes_requires_equals():
    spec = _spec(options=(Option("prompt", required=True),))

    parsed = parse(spec, ["--prompt=--resuma isto"])
    assert parsed["prompt"] == "--resuma isto"

    error = _error(spec, ["--prompt", "--resuma"])
    assert error.kind == MISSING_VALUE


def test_boolean_presence_negative_and_textual():
    spec = _spec(options=(Option("force", type="bool"),))

    assert parse(spec, ["--force"])["force"] is True
    assert parse(spec, ["--no-force"])["force"] is False
    assert parse(spec, ["--force=false"])["force"] is False
    assert parse(spec, ["--force", "false"])["force"] is False
    assert parse(spec, [])["force"] is False


def test_boolean_tristate_default_none():
    spec = _spec(options=(Option("new-chat", type="bool", default=None),))

    assert parse(spec, [])["new_chat"] is None
    assert parse(spec, ["--new-chat"])["new_chat"] is True


def test_int_and_invalid_int():
    spec = _spec(options=(Option("lines", type="int", default=10),))

    assert parse(spec, ["--lines=50"])["lines"] == 50

    error = _error(spec, ["--lines", "abc"])
    assert error.kind == INVALID_VALUE
    assert error.extra["option"] == "--lines"


def test_choices_reject_unknown_value():
    spec = _spec(options=(Option("format", default="md", choices=("md",)),))

    assert parse(spec, [])["format"] == "md"

    error = _error(spec, ["--format", "pdf"])
    assert error.kind == INVALID_VALUE
    assert error.extra["choices"] == ["md"]


def test_repeatable_list_accepts_repetition_and_commas():
    spec = _spec(options=(Option("env", type="list", metavar="nome"),))

    parsed = parse(spec, ["--env", "a", "--env", "b,c"])

    assert parsed["env"] == ["a", "b", "c"]


def test_missing_required_lists_every_flag():
    spec = _spec(
        options=(
            Option("container", required=True),
            Option("command", required=True),
        )
    )

    error = _error(spec, [])

    assert error.kind == MISSING_REQUIRED
    assert error.extra["missing"] == ["container", "command"]


def test_unknown_option_is_rejected():
    spec = _spec(options=(Option("container"),))

    error = _error(spec, ["--contaner", "x"])

    assert error.kind == UNKNOWN_OPTION
    assert error.extra["option"] == "--contaner"


def test_unexpected_positional_is_rejected():
    spec = _spec(options=(Option("container"),))

    error = _error(spec, ["php-5"])

    assert error.kind == UNEXPECTED_ARGUMENT
    assert error.extra["argument"] == "php-5"


# ------------------------------------------------------------------ ações


def test_action_is_positional_and_required():
    spec = _spec(
        actions=(Action("list"), Action("start")),
        options=(),
    )

    assert parse(spec, ["list"]).action == "list"

    error = _error(spec, [])
    assert error.kind == INVALID_ACTION

    error = _error(spec, ["stop"])
    assert error.kind == INVALID_ACTION
    assert error.extra["actions"] == ["list", "start"]


def test_default_action():
    spec = _spec(actions=(Action("run"), Action("list")), default_action="run")

    assert parse(spec, []).action == "run"
    assert parse(spec, ["list"]).action == "list"


def test_action_scoped_options():
    spec = _spec(
        actions=(
            Action("list", options=(Option("running", type="bool"),)),
            Action("start", options=(Option("env", type="list", required=True),)),
        )
    )

    parsed = parse(spec, ["start", "--env", "dev"])
    assert parsed.action == "start"
    assert parsed["env"] == ["dev"]

    error = _error(spec, ["list", "--env", "dev"])
    assert error.kind == UNKNOWN_OPTION


# ------------------------------------------------------------------ usage


def test_usage_line_is_generated_from_the_schema():
    spec = _spec(
        options=(
            Option("container", required=True, metavar="nome"),
            Option("lines", type="int", default=100, metavar="N"),
        )
    )

    assert (
        usage_line("docker", "logs", spec)
        == "/docker logs --container <nome> [--lines <N>]"
    )


def test_usage_lines_one_per_action():
    spec = _spec(
        actions=(
            Action("list", options=(Option("running", type="bool"),)),
            Action("start", options=(Option("env", type="list", metavar="nome"),)),
        )
    )

    assert usage_lines("docker", "env", spec) == [
        "/docker env list [--running]",
        "/docker env start [--env <nome>]...",
    ]


def test_usage_lines_hide_the_default_action():
    spec = _spec(
        actions=(Action("run", options=(Option("task"),)), Action("list")),
        default_action="run",
    )

    assert usage_lines("dev", "run", spec) == [
        "/dev run [--task <valor>]",
        "/dev run list",
    ]


def test_usage_override_wins():
    spec = _spec(usage="<legado>", options=(Option("x"),))

    assert usage_lines("dev", "run", spec) == ["/dev run <legado>"]


# ------------------------------------------------------------------ manifesto


def test_manifest_rejects_duplicated_action():
    with pytest.raises(ValueError, match="ação duplicada"):
        _spec(actions=(Action("run"), Action("run")))


def test_manifest_rejects_invalid_default_action():
    with pytest.raises(ValueError, match="default_action"):
        _spec(actions=(Action("run"),), default_action="list")


def test_manifest_rejects_option_collision_between_action_and_sub():
    with pytest.raises(ValueError, match="repete opção"):
        _spec(
            actions=(Action("run", options=(Option("task"),)),),
            options=(Option("task"),),
        )


def test_option_name_must_be_kebab_case():
    with pytest.raises(ValueError, match="kebab-case"):
        Option("root_dir")

    with pytest.raises(ValueError, match="kebab-case"):
        Option("--root-dir")


def test_option_rejects_unknown_type():
    with pytest.raises(ValueError, match="tipo inválido"):
        Option("x", type="date")


def test_required_option_cannot_have_default():
    with pytest.raises(ValueError, match="não pode ter default"):
        Option("x", required=True, default="y")


# ------------------------------------------------------------------ dispatcher


@pytest.fixture
def handlers(monkeypatch):
    module = types.ModuleType("fake_args_handlers")

    def run(pack, parsed):
        if isinstance(parsed, list):
            return True, {"raw": list(parsed)}
        return True, {"action": parsed.action, "values": dict(parsed)}

    module.run = run
    monkeypatch.setitem(sys.modules, "fake_args_handlers", module)
    return module


def _command(**spec_kwargs):
    data = dict(usage="", target="fake_args_handlers:run", description="")
    data.update(spec_kwargs)
    return PackCommand(
        PackManifest(
            COMMAND="docker",
            DESCRIPTION="teste",
            SUBS={"exec": SubCommand(**data)},
        )
    )


def test_dispatcher_hands_parsed_args_to_the_handler(handlers):
    command = _command(
        options=(
            Option("container", required=True),
            Option("lines", type="int", default=5),
        )
    )

    ok, data = command.execute(["exec", "--container", "php-5"])

    assert ok is True
    assert data == {"action": None, "values": {"container": "php-5", "lines": 5}}


def test_dispatcher_returns_validation_payload(handlers, capsys):
    command = _command(options=(Option("container", required=True),))

    ok, data = command.execute(["exec"])

    assert ok is False
    assert data["kind"] == MISSING_REQUIRED
    assert data["missing"] == ["container"]
    assert data["usage"] == "/docker exec --container <valor>"
    assert "obrigatórios ausentes" in capsys.readouterr().out


def test_dispatcher_generates_help_from_the_schema(handlers, capsys):
    command = _command(
        actions=(Action("list"), Action("start", options=(Option("env", type="list"),)))
    )

    ok, data = command.execute(["exec", "--help"])

    out = capsys.readouterr().out
    assert ok is True and data == {"help": True}
    assert "/docker exec list" in out
    assert "/docker exec start [--env <valor>]..." in out
