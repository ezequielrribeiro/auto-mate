"""Handler de ``/__NAME__ run``."""


def run(pack, parsed):
    print("Executando __NAME__")
    print("Args:", dict(parsed))
    return True, {"args": dict(parsed)}
