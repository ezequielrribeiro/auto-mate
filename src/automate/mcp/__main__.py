"""Entrypoint do MCP: ``python -m automate.mcp``."""

from automate.mcp.server import main

if __name__ == "__main__":
    raise SystemExit(main())
