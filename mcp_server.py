"""Serveur MCP exposant les outils de l'assistant (transport stdio).

Lancement : python mcp_server.py
Les mêmes protections que dans l'application s'appliquent (SQL en lecture seule).
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mcp.server.fastmcp import FastMCP

from src import tools
from src.sql_db import SCHEMA_DESCRIPTION

server = FastMCP("assistant-voyage-tunisie")
ALL_TOOLS = list(tools.TOOL_SPECS)


def _run(name: str, **args) -> str:
    registry = tools.SourceRegistry()
    return tools.execute_tool(name, args, registry, tools.ToolSettings(), ALL_TOOLS).content


@server.tool()
def rechercher_documents(requete: str) -> str:
    """Recherche dans les guides PDF sur la Tunisie (formalités, sécurité, transports, visites)."""
    return _run(tools.TOOL_DOCS, requete=requete)


@server.tool()
def interroger_base_sql(requete_sql: str) -> str:
    """Exécute une requête SELECT en lecture seule sur le catalogue (voir la ressource schema://catalogue)."""
    return _run(tools.TOOL_SQL, requete_sql=requete_sql)


@server.tool()
def rechercher_web(requete: str) -> str:
    """Recherche Web ; chaque résultat est renvoyé avec son URL."""
    return _run(tools.TOOL_WEB, requete=requete)


@server.tool()
def calculer_budget(nuits: int, personnes: int, prix_nuit_tnd: float,
                    activites_tnd_par_personne: list[float] | None = None,
                    repas_tnd_par_personne_par_jour: float = 40.0, transport_tnd_total: float = 0.0) -> str:
    """Calcule exactement le budget d'un séjour en dinars tunisiens."""
    return _run(tools.TOOL_BUDGET, nuits=nuits, personnes=personnes, prix_nuit_tnd=prix_nuit_tnd,
                activites_tnd_par_personne=activites_tnd_par_personne or [],
                repas_tnd_par_personne_par_jour=repas_tnd_par_personne_par_jour,
                transport_tnd_total=transport_tnd_total)


@server.resource("schema://catalogue")
def schema() -> str:
    """Schéma des tables SQL."""
    return SCHEMA_DESCRIPTION


def preload() -> None:
    """Charge le modèle d'embedding avant d'ouvrir stdio.

    Sous Windows, importer les bibliothèques natives (torch, numpy) pendant que le
    serveur lit stdin bloque l'appel ; on les charge donc au démarrage.
    """
    try:
        from src.retriever import retrieve

        retrieve("préchargement", k=1)
    except Exception as exc:  # index absent : l'outil renverra une erreur explicite
        print(f"Préchargement du retriever impossible : {exc}", file=sys.stderr)


if __name__ == "__main__":
    preload()
    server.run()
