"""Runfile genérico e overlay local (runfile.local.py)."""

import shutil
from pathlib import Path

from automate.run.api import get_registry
from automate.run.loader import load_runfile
from automate.run.task import TaskDefinition

ROOT = Path(__file__).resolve().parents[1]


def test_runfile_has_no_machine_specific_paths():
    text = (ROOT / "runfile.py").read_text(encoding="utf-8")

    assert "C:\\" not in text
    assert "C:/" not in text
    assert "runfile.local.py" in text


def test_runfile_local_is_loaded_and_can_override_default(tmp_path, monkeypatch):
    shutil.copy(ROOT / "runfile.py", tmp_path / "runfile.py")
    (tmp_path / "runfile.local.py").write_text(
        "from automate.run import task\n"
        "\n"
        "@task\n"
        "def local_only():\n"
        "    return 'local-only'\n"
        "\n"
        "@task\n"
        "def default():\n"
        "    return 'local-default'\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    assert load_runfile(None) is True

    registry = get_registry()
    assert "sync_clock" in registry.all()
    assert registry.get("local_only").fn() == "local-only"
    assert registry.get("default").fn() == "local-default"


def test_runfile_loads_task_entry_points(tmp_path, monkeypatch):
    (tmp_path / "runfile.py").write_text(
        "from automate.run import task\n\n@task\ndef local():\n    pass\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    class Entry:
        name = "demo"

        def load(self):
            def register(registry):
                registry.register("plugin_task", TaskDefinition("plugin_task", fn=lambda: True))

            return register

    monkeypatch.setattr(
        "automate.run.task_plugins._entry_points", lambda: [Entry()]
    )

    assert load_runfile(None) is True
    assert get_registry().get("plugin_task") is not None
