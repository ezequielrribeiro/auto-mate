"""Testes do redact (LGPD) e da falha fechada no servidor MCP."""

import automate.mcp.server as mcp_server
from automate.security import redact


def test_get_policy_tolera_config_malformada():
    for config in (
        {"mcp": "x"},
        {"mcp": []},
        {"policy": "x"},
        {"mcp": {"redact": {"patterns": 5, "secrets": 7}}},
    ):
        policy = redact.get_policy(config)
        assert policy.enabled is True

    assert redact.get_policy({"mcp": {"redact": {"patterns": 5}}}).patterns == (
        redact.DEFAULT_PATTERNS
    )


def test_redact_text_mascara_cpf_e_segredo():
    safe, stats = redact.redact_text(
        "cpf 529.982.247-25 e senha='abc123'", redact.RedactPolicy()
    )
    assert "529.982.247-25" not in safe
    assert "abc123" not in safe
    assert stats


def test_mcp_apply_redact_falha_fechado(monkeypatch):
    original = redact.redact_text

    def quebra(text, policy, stats=None):
        if tuple(policy.secrets) == ("boom",):
            raise ValueError("regex inválida")
        return original(text, policy, stats)

    monkeypatch.setattr(redact, "redact_text", quebra)
    config = {"mcp": {"redact": {"enabled": True, "secrets": ["boom"]}}}
    result = mcp_server._apply_redact("cpf 529.982.247-25", config)
    assert "529.982.247-25" not in result
    assert "política padrão" in result
