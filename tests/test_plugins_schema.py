"""Contrato ``automate-pack.json``: faixa de API, comandos e plataforma."""

import pytest

from automate.plugins import PackMeta, PackMetaError, satisfies, validate_spec


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("", True),
        ("*", True),
        (">=2,<3", True),
        ("==2", True),
        (">2", False),
        (">=3", False),
        ("<2", False),
    ],
)
def test_satisfies(spec, expected):
    assert satisfies(2, spec) is expected


def test_satisfies_rejects_garbage():
    with pytest.raises(PackMetaError):
        satisfies(2, "~=2")

    with pytest.raises(PackMetaError):
        validate_spec(">=x")


def test_meta_validates_command_and_platform():
    with pytest.raises(PackMetaError):
        PackMeta(command="Docker")

    with pytest.raises(PackMetaError):
        PackMeta(command="docker", platform="plan9")


def test_meta_roundtrip_mapping():
    meta = PackMeta(
        command="demo",
        package="automate_pack_demo",
        entry="automate_pack_demo.pack:PACK",
        api=">=2,<3",
        version="1.2.3",
        config_section="demo",
    )

    assert PackMeta.from_mapping(meta.to_dict()) == meta


def test_meta_from_mapping_requires_command():
    with pytest.raises(PackMetaError):
        PackMeta.from_mapping({"version": "1.0.0"})


def test_meta_valida_runtime():
    with pytest.raises(PackMetaError):
        PackMeta(command="demo", runtime="docker")

    meta = PackMeta(command="demo", runtime="uv")

    assert PackMeta.from_mapping(meta.to_dict()) == meta
    assert meta.requirements == "requirements.txt"


def test_meta_valida_skills():
    with pytest.raises(PackMetaError):
        PackMeta(command="demo", skills=("Demo",))

    meta = PackMeta(command="demo", skills=("automate-demo",))

    assert PackMeta.from_mapping(meta.to_dict()) == meta
    assert PackMeta.from_mapping({"command": "demo", "skills": "automate-demo"}).skills == (
        "automate-demo",
    )
