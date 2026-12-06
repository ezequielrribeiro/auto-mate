"""Pack ``/__NAME__``."""

from automate.packs.args import Option
from automate.packs.manifest import PackManifest, SubCommand

PACK = PackManifest(
    COMMAND="__NAME__",
    DESCRIPTION="Descreva o que este pack faz",
    SUBS={
        "run": SubCommand(
            "",
            "__PKG__.handlers.main:run",
            "Descreva este subcomando",
            options=(Option("exemplo", metavar="valor"),),
        ),
    },
)
