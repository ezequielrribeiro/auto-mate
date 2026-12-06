# Spec — Auto-Mate (núcleo)

## Objetivo

Framework de CLI extensível com TUI, task runner, MCP opcional e packs de
domínio distribuídos separadamente.

## Escopo do núcleo

- TUI Textual com skins
- Parser, registry, executor e loader
- Task runner (`runfile.py`)
- Infraestrutura de packs (`automate-pack.json`, `.matepack`, `/pack`)
- Runtime de dependências de packs via `uv`
- MCP nativo (`automate-mcp`)
- Integração com agentes e skill principal
- Instalador Windows e release

## Fora do escopo

- Implementação dos packs oficiais (repositório `auto-mate-packs`)
- Docker/MySQL, RAG, mapper, watcher, desktop e web
- Configuração de ambientes de terceiros

## Contratos

- Comando: `auto-mate` (alias `mate`)
- Pacote Python/distribuição: `automate`
- Config: `automate.json` + `automate.local.json`
- Marcador de projeto: `.automate.json`
- Bloco de resultado: `automate-result`
- Artefato de pack: `.matepack`
- API de pack: `>=3,<4`
- Runtime de pack: `uv` (sem venv por pack)
- TUI: skin padrão `auto-mate`; skin `crivonansky` preserva o visual antigo
