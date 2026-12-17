"""Pack embutido ``/pack``: instalador de plugins."""

from automate.packs.args import Option
from automate.packs.manifest import PackManifest, SubCommand

_HANDLERS = "automate.commands.pack_handlers"

PACK = PackManifest(
    COMMAND="pack",
    DESCRIPTION="Pacotes de plugin: listar, instalar, remover e diagnosticar",
    SUBS={
        "list": SubCommand(
            "",
            f"{_HANDLERS}:list_",
            "Lista os packs descobertos e a origem de cada um",
            options=(Option("json", type="bool", help="saída em JSON"),),
        ),
        "install": SubCommand(
            "",
            f"{_HANDLERS}:install",
            "Instala um pack (.matepack, diretório com automate-pack.json, wheel ou git+URL)",
            options=(
                Option("ref", required=True, metavar="ref"),
                Option("force", type="bool", help="reinstala por cima"),
                Option("no-deps", type="bool", help="uv pip install --no-deps"),
                Option("offline", type="bool", help="uv pip install --offline"),
            ),
        ),
        "remove": SubCommand(
            "",
            f"{_HANDLERS}:remove",
            "Remove um pack instalado (store) ou desinstala a dist (pip)",
            options=(
                Option("name", required=True, metavar="comando"),
                Option("purge", type="bool", help="apaga também o state do pack"),
            ),
        ),
        "update": SubCommand(
            "",
            f"{_HANDLERS}:update",
            "Atualiza pelo manifesto de releases (ou origem gravada no índice)",
            options=(
                Option("name", metavar="comando"),
                Option("all", type="bool", help="todos os instaláveis"),
            ),
        ),
        "doctor": SubCommand(
            "",
            f"{_HANDLERS}:doctor",
            "Valida API, plataforma, duplicidade e seções órfãs do config",
            options=(Option("rebuild", type="bool", help="regenera index.json"),),
        ),
    },
)
