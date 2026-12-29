"""Test d'intégration MCP : vrai serveur stdio, vrai client."""

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from mcp_client_demo import run_demo


def test_mcp_server_exposes_and_runs_tools():
    from src.config import CHROMA_DIR, SQL_DB_PATH

    if not (CHROMA_DIR.exists() and SQL_DB_PATH.exists()):
        pytest.skip("Index ou base SQL absents")
    result = asyncio.run(asyncio.wait_for(run_demo(), timeout=120))
    assert set(result["tools"]) == {"rechercher_documents", "interroger_base_sql",
                                    "rechercher_web", "calculer_budget"}
    texts = [text for _, _, text in result["outputs"]]
    assert "Hammamet | 4" in texts[0]
    assert "REQUÊTE REFUSÉE" in texts[1]
    assert '"total_tnd": 886.0' in texts[2]
    assert "Sousse" in texts[3]
