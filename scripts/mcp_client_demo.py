"""Client MCP de démonstration : démarre le serveur, liste et appelle ses outils.

Usage : python scripts/mcp_client_demo.py
"""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parent.parent / "mcp_server.py"
CALLS = [
    ("interroger_base_sql", {"requete_sql": "SELECT d.nom, COUNT(*) AS hebergements FROM hebergements h "
                                            "JOIN destinations d ON d.id=h.destination_id GROUP BY d.nom"}),
    ("interroger_base_sql", {"requete_sql": "DROP TABLE hebergements"}),
    ("calculer_budget", {"nuits": 3, "personnes": 2, "prix_nuit_tnd": 180, "activites_tnd_par_personne": [8, 45]}),
    ("rechercher_documents", {"requete": "ribat de Sousse"}),
]


async def run_demo() -> dict:
    parameters = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = [tool.name for tool in (await session.list_tools()).tools]
            outputs = []
            for name, arguments in CALLS:
                response = await session.call_tool(name, arguments)
                outputs.append((name, response.isError, response.content[0].text))
    return {"tools": names, "outputs": outputs}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    result = asyncio.run(run_demo())
    print("Outils exposés :", ", ".join(result["tools"]))
    for name, is_error, text in result["outputs"]:
        print(f"\n--- {name} (erreur={is_error})\n{text[:500]}")
