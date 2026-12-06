"""``auto-mate doctor``: diagnóstico do núcleo."""

import json

from automate import doctor


def test_doctor_reports_core_checks(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "home"))

    assert doctor.run([]) == 0
    output = capsys.readouterr().out

    assert "python" in output
    assert "uv" in output
    assert "state dir" in output
    assert "packs" in output
    assert "agentes" in output


def test_doctor_json_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "home"))

    assert doctor.run(["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)

    labels = {item["label"] for item in payload}
    assert {"python", "uv", "state dir", "config", "packs", "agentes"} <= labels
