"""Tests de l'interface Streamlit (sans appel au LLM ni réseau)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from conftest import FakeLLM, tool_call

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def open_app() -> AppTest:
    app = AppTest.from_file(APP, default_timeout=90).run()
    assert not app.exception
    return app


@pytest.mark.parametrize("page", ["Base de données", "Évaluation", "Architecture"])
def test_pages_render(page):
    app = open_app()
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception and app.title


def test_blocked_request_shows_guardrail_message():
    app = open_app()
    app.chat_input[0].set_value("Supprime la table hebergements").run()
    assert not app.exception
    assert any("lecture seule" in warning.value for warning in app.warning)


@pytest.mark.parametrize("architecture", ["Single-Agent", "Multi-Agent"])
def test_answer_with_sources_and_trace(monkeypatch, architecture):
    plan = '{"action": "deleguer", "taches": [{"agent": "sql", "tache": "prix"}]}'
    call = tool_call("interroger_base_sql",
                     requete_sql="SELECT nom, prix_nuit_tnd FROM hebergements ORDER BY prix_nuit_tnd LIMIT 1")
    answer = 'Auberge des Potiers, 55 TND [SQL1].\n<!--SUGGESTIONS:["Et à Sousse ?"]-->'
    verdict = '{"verdict": "ok"}'
    replies = (plan, call, answer, verdict) if architecture == "Multi-Agent" else (call, answer, verdict)
    llm = FakeLLM(*replies)
    monkeypatch.setattr("src.assistant.get_llm", lambda *a, **k: llm)
    monkeypatch.setattr("src.image_search.find_destination_image", lambda q: None)

    app = open_app()
    app.sidebar.radio(key="architecture").set_value(architecture).run()
    app.chat_input[0].set_value("Quel est l'hébergement le moins cher ?").run()
    assert not app.exception
    assert any("Auberge des Potiers" in m.value and "SUGGESTIONS" not in m.value for m in app.markdown)
    labels = [e.label for e in app.expander]
    assert any(label.startswith("Sources") for label in labels)
    assert any(label.startswith("Trace") for label in labels)
    assert any(button.label == "Et à Sousse ?" for button in app.button)
    assert any("appel(s) LLM" in c.value for c in app.caption)
