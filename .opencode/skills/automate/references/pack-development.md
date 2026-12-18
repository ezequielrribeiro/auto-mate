# Desenvolvimento de packs

Use quando o usuário pedir para criar, alterar ou empacotar um pack. Não faça
scaffold sem pedido explícito.

## Contrato

Um pack é uma distribuição independente:

```text
meu-pack/
├── automate-pack.json
├── pyproject.toml
├── requirements.txt          # opcional (runtime="uv")
├── skills/
│   └── automate-meu-pack/
│       └── SKILL.md          # skill adicional do pack
└── src/automate_pack_meu_pack/
    ├── __init__.py
    ├── pack.py               # PackManifest
    └── handlers/
        ├── __init__.py
        └── main.py           # run(pack, parsed) -> (bool, dict | None)
```

O manifesto declara `command`, `entry`, `api` (`>=3,<4`), `version`,
`description`, `skills` (nomes `automate-<nome>` em `skills/`) e, se necessário,
`runtime: "uv"` + `requirements`. O handler sempre devolve
`(sucesso, dados | None)`; nunca `None`.

## Fluxo na distribuição

1. Descubra a instalação (`scripts/discover.py`).
2. Verifique `pack list` e se `/dev` está instalado.
3. Se `/dev` não existir, instale o `.matepack` do pack `dev` da release (com
   aprovação) ou copie `assets/pack-template` da skill.
4. Trabalhe fora do pacote instalado, por exemplo `~/automate-packs`.
5. Scaffold:
   ```text
   <cli> /dev new --name meu-pack --root ~/automate-packs
   ```
   ou copie `assets/pack-template` e substitua `__NAME__`/`__PKG__`. O scaffold
   também cria `skills/automate-meu-pack/SKILL.md`.
6. Implemente `pack.py` e `handlers/`; mantenha imports pesados dentro dos
   handlers para a descoberta continuar barata. Ajuste a skill adicional para
   documentar o uso do pack.
7. Teste:
   ```text
   <cli> /pack install --ref ~/automate-packs/meu-pack --force
   <cli> /pack doctor
   <cli> /help
   ```
8. Gere o artefato:
   ```text
   <cli> /dev pack --name ~/automate-packs/meu-pack
   ```
   ou `python -m automate.matepack <dir>`.
9. Distribua o `.matepack`; instale com `/pack install --ref <arquivo>`.
10. A skill do pack (`automate-<pack>`) é anexada à skill principal nos
    agentes já integrados; `auto-mate skill install --force` reaplica tudo.

## Regras

- Não escreva no pacote instalado, em `knowledge/` ou em `state/` sem pedido.
- Não instale/remova packs sem aprovação.
- Atualize a versão em `pyproject.toml` **e** `automate-pack.json`.
- `.matepack` não resolve dependências: declare `runtime: "uv"` e use
  `pack_python("<nome>")`. Use `/dev deps` apenas para um pack em
  desenvolvimento fora do store (pasta com `automate-pack.json`, por exemplo via
  `AUTOMATE_PACKS`); no fluxo normal, `/pack install` instala o
  `requirements.txt`.
- Teste em um diretório temporário antes de publicar.
