"""Setup dos testes do núcleo.

Os packs oficiais ficam no repositório ``auto-mate-packs``; a suíte do núcleo
não depende deles. O state dir é isolado para não tocar na instalação real.
"""

import os
import tempfile

os.environ.pop("AUTOMATE_PACKS", None)
os.environ.setdefault(
    "AUTOMATE_HOME", tempfile.mkdtemp(prefix="automate-tests-")
)
