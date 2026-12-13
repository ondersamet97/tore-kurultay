# SPDX-License-Identifier: AGPL-3.0-or-later
"""`python -m kurultay.mcp` — Claude Desktop / Claude Code için stdio MCP sunucusu."""
import os
import sys

from kurultay.mcp.sunucu import McpKoprusu, VARSAYILAN_URL, YerelIstemci, dongu

if __name__ == "__main__":
    dongu(sys.stdin, sys.stdout, McpKoprusu(YerelIstemci(os.environ.get("KURULTAY_URL", VARSAYILAN_URL))))
