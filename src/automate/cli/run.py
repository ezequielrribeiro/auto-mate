import os
import sys


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def _clipboard_disabled_for_output() -> bool:
    """Saída redirecionada/pipe = execução de agente: não copiar para o clipboard."""
    try:
        return not sys.stdout.isatty()
    except (AttributeError, OSError):
        return True


def _run_non_interactive(argv: list[str]) -> int:
    """Executa um comando a partir dos argumentos e devolve o exit code.

    Aceita o comando com ou sem o prefixo "/". O texto de saída é impresso
    sem marcação Rich (REQ-N06) e o exit code reflete o resultado do comando.
    Quando a saída está em pipe (integração com agentes/scripts/CI), o clipboard
    é desativado.
    """
    from automate.factory import build_executor
    from automate.output import strip_markup

    previous = os.environ.get("AUTOMATE_NO_CLIPBOARD")
    if _clipboard_disabled_for_output():
        os.environ["AUTOMATE_NO_CLIPBOARD"] = "1"
    try:
        executor = build_executor()
        output = executor.execute_args(argv)

        if output:
            print(strip_markup(output))

        success, _ = executor.last_result
        return 0 if success else 1
    finally:
        if previous is None:
            os.environ.pop("AUTOMATE_NO_CLIPBOARD", None)
        else:
            os.environ["AUTOMATE_NO_CLIPBOARD"] = previous


def _extract_ui_options(
    argv: list[str],
) -> tuple[list[str], str | None, list[str], bool]:
    """Separa as opções da TUI dos argumentos do comando."""
    rest: list[str] = []
    skin: str | None = None
    skin_dirs: list[str] = []
    list_only = False
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--list-skins":
            list_only = True
            index += 1
        elif token == "--skin":
            if index + 1 >= len(argv):
                raise ValueError("--skin exige um nome")
            skin = argv[index + 1]
            index += 2
        elif token.startswith("--skin="):
            skin = token.split("=", 1)[1]
            index += 1
        elif token == "--skin-dir":
            if index + 1 >= len(argv):
                raise ValueError("--skin-dir exige um diretório")
            skin_dirs.append(argv[index + 1])
            index += 2
        elif token.startswith("--skin-dir="):
            skin_dirs.append(token.split("=", 1)[1])
            index += 1
        else:
            rest.append(token)
            index += 1
    return rest, skin, skin_dirs, list_only


def _print_skins(skin_dirs: list[str]) -> int:
    from automate.cli.skins import SkinError, list_skins

    try:
        skins = list_skins(extra_dirs=skin_dirs)
    except SkinError as exc:
        print(f"[auto-mate] {exc}", file=sys.stderr)
        return 2
    for skin in skins:
        origin = skin.source or "embutida"
        print(f"{skin.id}\t{skin.title}\t{origin}")
    return 0


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    _ensure_utf8()

    try:
        command_argv, skin_name, skin_dirs, list_only = _extract_ui_options(argv)
    except ValueError as exc:
        print(f"[auto-mate] {exc}", file=sys.stderr)
        raise SystemExit(2) from None

    if list_only:
        raise SystemExit(_print_skins(skin_dirs))

    if command_argv[:1] in (["--version"], ["-V"]):
        from automate.version import __version__

        print(f"auto-mate {__version__}")
        raise SystemExit(0)

    if skin_name and command_argv:
        print(
            "[auto-mate] --skin só pode ser usado ao abrir a TUI "
            "(sem um comando).",
            file=sys.stderr,
        )
        raise SystemExit(2)

    from automate.bootstrap import BootstrapError, ensure_runtime

    try:
        ensure_runtime(command_argv)
    except BootstrapError as exc:
        print(f"[auto-mate] {exc}", file=sys.stderr)
        raise SystemExit(1) from None

    from automate import paths

    if not paths.config_file().is_file() and command_argv[:1] not in (
        ["setup"],
        ["skill"],
        ["update"],
        ["mcp"],
    ):
        from automate import migrate

        migrate.run(["--quiet"])

    if command_argv[:1] == ["migrate"]:
        from automate import migrate

        raise SystemExit(migrate.run(command_argv[1:]))

    if command_argv[:1] == ["doctor"]:
        from automate import doctor

        raise SystemExit(doctor.run(command_argv[1:]))

    if command_argv[:1] == ["setup"]:
        from automate.integration.setup_cmd import setup

        raise SystemExit(setup(command_argv[1:]))

    if command_argv[:1] == ["skill"]:
        from automate.integration.setup_cmd import skill

        raise SystemExit(skill(command_argv[1:]))

    if command_argv[:1] == ["mcp"]:
        from automate.integration.setup_cmd import mcp

        raise SystemExit(mcp(command_argv[1:]))

    if command_argv[:1] == ["update"]:
        from automate import update as update_cmd

        raise SystemExit(update_cmd.run(command_argv[1:]))

    if command_argv:
        raise SystemExit(_run_non_interactive(command_argv))

    from automate.cli.app import MyCLIApp
    from automate.cli.skins import SkinError, load_skin
    from automate.factory import build_executor

    try:
        skin = load_skin(skin_name, extra_dirs=skin_dirs)
    except SkinError as exc:
        print(f"[auto-mate] {exc}", file=sys.stderr)
        raise SystemExit(2) from None

    app = MyCLIApp(build_executor(), skin=skin)
    app.run()


if __name__ == "__main__":
    main()
