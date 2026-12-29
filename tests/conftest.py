"""Fixtures : faux LLM scripté, base SQL temporaire, retrieval et Web simulés."""

import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database.build_db import build_database
from src import web_search


class FakeLLM:
    """Rejoue une liste de réponses et mémorise les messages reçus."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def bind_tools(self, tools, **kwargs):
        return self

    def bind(self, **kwargs):
        return self

    def invoke(self, messages):
        self.calls.append(list(messages))
        if not self.replies:
            raise AssertionError("Appel LLM inattendu")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, str):
            reply = AIMessage(content=reply)
        reply.usage_metadata = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
        return reply


def tool_call(name, call_id="c1", **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}])


@pytest.fixture
def db_path(tmp_path):
    return str(build_database(tmp_path / "test.db"))


@pytest.fixture
def fake_sources(monkeypatch):
    """Retrieval et recherche Web déterministes (aucun réseau ni modèle)."""
    from src import retriever

    def retrieve(question, k=5, **_):
        score = 0.05 if "introuvable" in question else 0.71
        return [{"chunk_id": "x", "source": "Wikivoyage_Sousse.pdf", "page": 3, "score": score,
                 "text": "Le ribat est un monastère fortifié."}]

    monkeypatch.setattr(retriever, "retrieve", retrieve)
    monkeypatch.setattr(web_search, "search_web", lambda q: [
        {"title": "Météo Hammamet", "url": "https://example.org/meteo", "snippet": "18 °C, ensoleillé."}])
